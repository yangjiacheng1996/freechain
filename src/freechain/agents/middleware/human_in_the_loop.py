"""Human-in-the-loop approval middleware (AGENTS.md Q36 / Q83, M3 P2).

Gated tool calls pause inside :meth:`wrap_tool_call` via freegraph's
``interrupt(payload)`` primitive.  The run requires a checkpointer and resumes
with ``Command(resume=decision)``.  Decisions are mapped to the current tool
call (the tool node pauses at most one gated call at a time) and support
``approve`` / ``edit`` / ``reject`` (plus ``respond`` as a rejection message).

Payload shape::

    {
      "type": "tool_approval",
      "tool_call_id": "...",
      "name": "delete_file",
      "args": {"path": "report.md"},
      "allowed_decisions": ["approve", "edit", "reject"],
      "description": "Tool execution requires approval: delete_file",
    }

A decision is either a bare string (``"approve"``) or a mapping with ``type``
(or ``decision``); ``edit`` carries ``args`` (or ``edited_action.args``) and
``reject`` may carry ``message`` / ``reason``.  LangChain-style
``{"decisions": [decision]}`` is accepted for a single pending call.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, Literal, TypedDict, cast

from freegraph.contracts import Command
from freegraph.graph import interrupt

from freechain.messages import ToolMessage
from freechain.tools.base import ToolCallRequest, ToolMiddlewareError

from .base import AgentMiddleware

__all__ = [
    "DecisionType",
    "HumanInTheLoopMiddleware",
    "InterruptOnConfig",
]

DecisionType = Literal["approve", "edit", "reject", "respond"]
_DEFAULT_DECISIONS: tuple[DecisionType, ...] = ("approve", "edit", "reject")
_ALL_DECISIONS: tuple[DecisionType, ...] = ("approve", "edit", "reject", "respond")


class InterruptOnConfig(TypedDict, total=False):
    """Per-tool approval policy."""

    allowed_decisions: Sequence[DecisionType]
    description: str | Callable[[ToolCallRequest], str]
    when: Callable[[ToolCallRequest], bool]


class HumanInTheLoopMiddleware(AgentMiddleware):
    """Require human approval before configured tools execute."""

    requires_checkpointer = True
    per_call_tools = True

    def __init__(
        self,
        interrupt_on: Mapping[str, bool | InterruptOnConfig],
        *,
        description_prefix: str = "Tool execution requires approval",
        edit_notice: str | None = (
            "Note: a human reviewer replaced this tool call's arguments before it ran."
        ),
    ) -> None:
        self.interrupt_on: dict[str, bool | InterruptOnConfig] = dict(interrupt_on)
        self.description_prefix = description_prefix
        self.edit_notice = edit_notice
        self._validate_config()

    def _validate_config(self) -> None:
        for tool_name, raw_config in self.interrupt_on.items():
            if not isinstance(tool_name, str) or not tool_name:
                raise ValueError("interrupt_on keys must be non-empty tool names")
            if isinstance(raw_config, bool):
                continue
            if not isinstance(raw_config, Mapping):
                raise TypeError(
                    f"interrupt_on[{tool_name!r}] must be a bool or config mapping, "
                    f"got {type(raw_config).__name__}"
                )
            allowed = raw_config.get("allowed_decisions")
            if allowed is not None:
                if isinstance(allowed, str) or not isinstance(allowed, Sequence):
                    raise TypeError("allowed_decisions must be a sequence of decision names")
                for decision in allowed:
                    if decision not in _ALL_DECISIONS:
                        raise ValueError(
                            f"unsupported decision {decision!r} for tool {tool_name!r}; "
                            f"expected one of {_ALL_DECISIONS}"
                        )
            description = raw_config.get("description")
            if (
                description is not None
                and not isinstance(description, str)
                and not callable(description)
            ):
                raise TypeError("interrupt_on description must be a string or callable")
            when = raw_config.get("when")
            if when is not None and not callable(when):
                raise TypeError("interrupt_on 'when' must be callable")

    def _config_for(self, request: ToolCallRequest) -> InterruptOnConfig | None:
        name = request.tool_call.get("name")
        if not isinstance(name, str) or name not in self.interrupt_on:
            return None
        raw = self.interrupt_on[name]
        if raw is False:
            return None
        if raw is True:
            config: InterruptOnConfig = {
                "allowed_decisions": list(_DEFAULT_DECISIONS),
            }
        else:
            config = cast(InterruptOnConfig, dict(raw))
            if "allowed_decisions" not in config:
                config["allowed_decisions"] = list(_DEFAULT_DECISIONS)
        when = config.get("when")
        if when is not None and not when(request):
            return None
        return config

    def _allowed_decisions(self, config: InterruptOnConfig) -> list[DecisionType]:
        raw = config.get("allowed_decisions", _DEFAULT_DECISIONS)
        return [item for item in raw if item in _ALL_DECISIONS]

    def _description(self, request: ToolCallRequest, config: InterruptOnConfig) -> str:
        description = config.get("description")
        if callable(description):
            return description(request)
        if isinstance(description, str):
            return description
        return f"{self.description_prefix}: {request.tool_call.get('name')}"

    def _payload(self, request: ToolCallRequest, config: InterruptOnConfig) -> dict[str, Any]:
        tool_call = request.tool_call
        args = tool_call.get("args")
        return {
            "type": "tool_approval",
            "tool_call_id": tool_call.get("id"),
            "name": tool_call.get("name"),
            "args": dict(args) if isinstance(args, Mapping) else {},
            "allowed_decisions": self._allowed_decisions(config),
            "description": self._description(request, config),
        }

    @staticmethod
    def _normalize_decision(raw: Any) -> dict[str, Any]:
        if isinstance(raw, str):
            return {"type": raw}
        if not isinstance(raw, Mapping):
            raise ValueError(
                f"human decision must be a decision string or mapping; got {type(raw).__name__}"
            )
        decision = dict(raw)
        if "decisions" in decision and "type" not in decision:
            decisions = decision["decisions"]
            if isinstance(decisions, str) or not isinstance(decisions, Sequence):
                raise ToolMiddlewareError("resume 'decisions' must be a sequence of decisions")
            if len(decisions) != 1:
                raise ToolMiddlewareError(
                    "freechain HITL pauses per tool call; resume with exactly one decision"
                )
            return HumanInTheLoopMiddleware._normalize_decision(decisions[0])
        if "type" not in decision and "decision" in decision:
            decision["type"] = decision["decision"]
        return decision

    def _apply_decision(
        self, raw: Any, request: ToolCallRequest, config: InterruptOnConfig
    ) -> tuple[str, dict[str, Any] | None, str]:
        decision = self._normalize_decision(raw)
        decision_type = decision.get("type")
        allowed = self._allowed_decisions(config)
        tool_name = request.tool_call.get("name")
        if decision_type not in allowed:
            raise ToolMiddlewareError(
                f"human decision {decision_type!r} is not allowed for tool {tool_name!r}; "
                f"allowed decisions: {allowed}"
            )
        if decision_type == "approve":
            return "approve", None, ""
        if decision_type == "edit":
            edited_action = decision.get("edited_action")
            if isinstance(edited_action, Mapping):
                if edited_action.get("name") not in (None, tool_name):
                    raise ToolMiddlewareError("edit decision cannot change the tool name")
                args = edited_action.get("args")
            else:
                args = decision.get("args")
            if args is None and isinstance(decision.get("tool_call"), Mapping):
                args = decision["tool_call"].get("args")
            if not isinstance(args, Mapping):
                raise ToolMiddlewareError("edit decision requires an 'args' mapping")
            return "edit", dict(args), ""
        message = decision.get("message") or decision.get("reason")
        text = str(message) if message is not None else "Tool call rejected by human reviewer."
        return "reject", None, text

    def _annotate_edited(
        self, result: ToolMessage | Command[Any], *, edited: bool
    ) -> ToolMessage | Command[Any]:
        if not edited or self.edit_notice is None or not isinstance(result, ToolMessage):
            return result
        if not isinstance(result.content, str):
            return result
        return result.model_copy(update={"content": f"{self.edit_notice}\n\n{result.content}"})

    def _rejection_message(self, request: ToolCallRequest, message: str) -> ToolMessage:
        tool_call = request.tool_call
        tool_call_id = tool_call.get("id")
        name = tool_call.get("name")
        return ToolMessage(
            content=message,
            tool_call_id=tool_call_id if isinstance(tool_call_id, str) else "",
            name=name if isinstance(name, str) else None,
            status="error",
        )

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        config = self._config_for(request)
        if config is None:
            return handler(request)
        raw_decision = interrupt(self._payload(request, config))
        decision_type, new_args, message = self._apply_decision(raw_decision, request, config)
        if decision_type == "reject":
            return self._rejection_message(request, message)
        edited = decision_type == "edit" and new_args is not None
        if edited:
            request.tool_call = {**request.tool_call, "args": new_args or {}}
        result = handler(request)
        return self._annotate_edited(result, edited=edited)

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
    ) -> ToolMessage | Command[Any]:
        config = self._config_for(request)
        if config is None:
            return await handler(request)
        raw_decision = interrupt(self._payload(request, config))
        decision_type, new_args, message = self._apply_decision(raw_decision, request, config)
        if decision_type == "reject":
            return self._rejection_message(request, message)
        edited = decision_type == "edit" and new_args is not None
        if edited:
            request.tool_call = {**request.tool_call, "args": new_args or {}}
        result = await handler(request)
        return self._annotate_edited(result, edited=edited)


def format_tool_approval_payload(payload: Mapping[str, Any]) -> str:
    """Human-readable one-line rendering of a HITL interrupt payload."""
    return (
        f"Approve tool call {payload.get('name')}({json.dumps(payload.get('args', {}))})? "
        f"Allowed: {payload.get('allowed_decisions')}"
    )
