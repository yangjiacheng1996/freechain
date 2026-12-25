"""Tool permission policy middleware (risk tiers + approval modes + session memory).

Decides before each tool call whether it may run automatically, must be
rejected, or must be escalated to a human through the generic
:mod:`~freechain.agents.middleware.interaction` protocol
(``kind="tool_approval"``).  Independent of the frozen
:class:`~freechain.agents.middleware.HumanInTheLoopMiddleware`.

Risk tiers (``read`` / ``write`` / ``high``) are configured per tool name or
``fnmatch`` glob; unconfigured tools use ``default_risk`` (``"high"``,
fail-closed: they require approval).  Modes:

* ``strict`` — ``read`` runs directly; ``write`` / ``high`` always interrupt
  for human approval (unless a remembered session choice answers first);
* ``smart`` — ``write`` / ``high`` first consult ``decision_callback`` or
  ``decision_model`` (``APPROVE`` / ``REJECT`` + reason); ``ask``, parse
  failures and errors fail closed to human approval;
* ``loose`` — everything runs without interruption.

Remembered choices (``approve_session`` / ``reject_session``) are stored in
the agent state field ``tool_permission_memory`` (``{tool_name: "allow" |
"deny"}``) — persisted by the checkpointer and scoped to the thread; there is
no cross-thread leakage.  ``reset_session_memory`` builds the state update
clearing it.  Decisions are emitted as ``tool_permission.decision`` custom
stream events when a stream writer is available.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from fnmatch import fnmatchcase
from typing import Any, Literal, TypedDict

from freegraph.contracts import Command

from freechain.chat_models import BaseChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.tools import Tool
from freechain.tools.base import ToolCallRequest

from .base import AgentMiddleware, Runtime
from .interaction import answer_values, make_interaction_request, request_interaction

__all__ = [
    "DecisionCallback",
    "PermissionMode",
    "RiskLevel",
    "ToolPermissionPolicyMiddleware",
    "ToolPermissionState",
]

RiskLevel = Literal["read", "write", "high"]
PermissionMode = Literal["strict", "smart", "loose"]

_MEMORY_FIELD = "tool_permission_memory"
_DECISION_EVENT = "tool_permission.decision"

_RISK_LEVELS: tuple[str, ...] = ("read", "write", "high")
_MODES: tuple[str, ...] = ("strict", "smart", "loose")

_APPROVE = "approve"
_APPROVE_SESSION = "approve_session"
_REJECT = "reject"
_REJECT_SESSION = "reject_session"
_ALLOW = "allow"
_DENY = "deny"

DecisionCallback = Callable[[ToolCallRequest, RiskLevel], str | None]


class ToolPermissionState(TypedDict, total=False):
    """State fields owned by :class:`ToolPermissionPolicyMiddleware`."""

    tool_permission_memory: dict[str, str]


def _flatten_update(update: Any) -> dict[str, Any]:
    if isinstance(update, Mapping):
        return dict(update)
    if isinstance(update, Sequence) and not isinstance(update, (str, bytes)):
        items: dict[str, Any] = {}
        for entry in update:
            if isinstance(entry, tuple) and len(entry) == 2 and isinstance(entry[0], str):
                items[entry[0]] = entry[1]
        return items
    return {}


class ToolPermissionPolicyMiddleware(AgentMiddleware):
    """Risk-tiered tool approval policy with strict / smart / loose modes."""

    requires_checkpointer = True
    per_call_tools = True
    state_schema = ToolPermissionState

    def __init__(
        self,
        *,
        mode: PermissionMode = "strict",
        risk_levels: Mapping[str, RiskLevel] | None = None,
        default_risk: RiskLevel = "high",
        decision_model: BaseChatModel | None = None,
        decision_callback: DecisionCallback | None = None,
        remember_choices: bool = True,
    ) -> None:
        if mode not in _MODES:
            raise ValueError(f"mode must be one of {list(_MODES)}; got {mode!r}")
        if default_risk not in _RISK_LEVELS:
            raise ValueError(
                f"default_risk must be one of {list(_RISK_LEVELS)}; got {default_risk!r}"
            )
        if mode == "smart" and decision_model is None and decision_callback is None:
            raise ValueError("smart mode requires decision_model or decision_callback")
        self.mode: PermissionMode = mode
        self.default_risk: RiskLevel = default_risk
        self.decision_model = decision_model
        self.decision_callback = decision_callback
        self.remember_choices = bool(remember_choices)
        self._exact: dict[str, RiskLevel] = {}
        self._patterns: list[tuple[str, RiskLevel]] = []
        for name, level in (risk_levels or {}).items():
            if not isinstance(name, str) or not name:
                raise ValueError("risk_levels keys must be non-empty tool names or glob patterns")
            if level not in _RISK_LEVELS:
                raise ValueError(
                    f"risk_levels[{name!r}] must be one of {list(_RISK_LEVELS)}; got {level!r}"
                )
            if any(ch in name for ch in "*?["):
                self._patterns.append((name, level))
            else:
                self._exact[name] = level

    # -- risk / gating -------------------------------------------------------

    def risk_for(self, tool_name: str) -> RiskLevel:
        """Resolve the risk tier for a tool (exact name, then glob, then default)."""
        if tool_name in self._exact:
            return self._exact[tool_name]
        for pattern, level in self._patterns:
            if fnmatchcase(tool_name, pattern):
                return level
        return self.default_risk

    def gated_tool_names(self, tools: Sequence[Tool]) -> list[str]:
        """Tool names this policy would gate (write/high under non-loose modes)."""
        if self.mode == "loose":
            return []
        names: list[str] = []
        for tool in tools:
            name = getattr(tool, "name", None)
            if isinstance(name, str) and self._risk_gated(self.risk_for(name)):
                names.append(name)
        return names

    @staticmethod
    def _risk_gated(risk: RiskLevel) -> bool:
        return risk in ("write", "high")

    # -- state helpers -------------------------------------------------------

    @staticmethod
    def _memory_from_state(state: Mapping[str, Any] | None) -> dict[str, str]:
        raw = (state or {}).get(_MEMORY_FIELD)
        if not isinstance(raw, Mapping):
            return {}
        return {str(key): str(value) for key, value in raw.items() if value in (_ALLOW, _DENY)}

    def reset_session_memory(
        self, state: Mapping[str, Any] | None = None, *, tool: str | None = None
    ) -> dict[str, Any]:
        """Build a state update that clears remembered session choices.

        Use with ``agent.update_state(config, update)``.  Without ``tool`` the
        whole memory map is cleared (``state`` not needed); with ``tool`` only
        that tool's entry is removed (pass the current state, e.g.
        ``agent.get_state(config).values``).
        """
        if tool is None:
            return {_MEMORY_FIELD: {}}
        memory = self._memory_from_state(state)
        memory.pop(tool, None)
        return {_MEMORY_FIELD: memory}

    # -- decision helpers ----------------------------------------------------

    @staticmethod
    def _tool_name(request: ToolCallRequest) -> str:
        name = request.tool_call.get("name")
        return name if isinstance(name, str) else ""

    @staticmethod
    def _parse_decision(raw: Any, source: str) -> tuple[str | None, str, str]:
        if not isinstance(raw, str) or not raw.strip():
            return None, f"{source} decision unavailable; escalating to human", source
        text = raw.strip()
        head, _, rest = text.partition(" ")
        word = head.rstrip(":,.!").upper()
        reason = rest.strip() or f"{source} decision"
        if word == "APPROVE":
            return "approve", reason, source
        if word == "REJECT":
            return "reject", reason, source
        return None, f"{source} decision unrecognized; escalating to human", source

    def _decision_prompt(self, request: ToolCallRequest, risk: RiskLevel) -> str:
        name = self._tool_name(request)
        args = request.tool_call.get("args")
        rendered = json.dumps(args if isinstance(args, Mapping) else {}, default=str)
        return (
            "You are a tool-call permission reviewer. Decide whether this tool call "
            "may run without human approval.\n"
            f"Tool: {name}\nRisk level: {risk}\nArguments: {rendered}\n\n"
            "Reply with APPROVE or REJECT followed by a one-line reason."
        )

    def _smart_decide(
        self, request: ToolCallRequest, risk: RiskLevel
    ) -> tuple[str | None, str, str]:
        if self.decision_callback is not None:
            try:
                raw = self.decision_callback(request, risk)
            except Exception as exc:  # fail-closed: escalate to human
                return None, f"decision callback failed ({type(exc).__name__})", "callback"
            return self._parse_decision(raw, "callback")
        if self.decision_model is None:  # pragma: no cover - validated in __init__
            return None, "no decision model configured", "model"
        try:
            response = self.decision_model.invoke(
                [HumanMessage(content=self._decision_prompt(request, risk))]
            )
        except Exception as exc:  # fail-closed: escalate to human
            return None, f"decision model failed ({type(exc).__name__})", "model"
        text = response.text if isinstance(response, AIMessage) else str(response.content)
        return self._parse_decision(text, "model")

    async def _asmart_decide(
        self, request: ToolCallRequest, risk: RiskLevel
    ) -> tuple[str | None, str, str]:
        if self.decision_callback is not None:
            try:
                raw = self.decision_callback(request, risk)
            except Exception as exc:  # fail-closed: escalate to human
                return None, f"decision callback failed ({type(exc).__name__})", "callback"
            return self._parse_decision(raw, "callback")
        if self.decision_model is None:  # pragma: no cover - validated in __init__
            return None, "no decision model configured", "model"
        try:
            response = await self.decision_model.ainvoke(
                [HumanMessage(content=self._decision_prompt(request, risk))]
            )
        except Exception as exc:  # fail-closed: escalate to human
            return None, f"decision model failed ({type(exc).__name__})", "model"
        text = response.text if isinstance(response, AIMessage) else str(response.content)
        return self._parse_decision(text, "model")

    def _decide(self, request: ToolCallRequest, risk: RiskLevel) -> tuple[str, str, str]:
        """Non-model decision: allow/deny/ask, or 'smart' when a model decision is due."""
        if self.mode == "loose" or risk == "read":
            reason = "auto-allowed (read)" if risk == "read" else "auto-allowed (loose mode)"
            return "allow", reason, "auto"
        memory = self._memory_from_state(request.state)
        remembered = memory.get(self._tool_name(request))
        if remembered == _ALLOW:
            return "allow", "remembered allow for this session", "memory"
        if remembered == _DENY:
            return "deny", "remembered deny for this session", "memory"
        if self.mode == "strict":
            return "ask", f"strict mode requires approval for {risk} tools", "strict"
        return "smart", "", ""

    # -- interaction / events -------------------------------------------------

    def _approval_request(
        self, request: ToolCallRequest, risk: RiskLevel, reason: str
    ) -> dict[str, Any]:
        tool_name = self._tool_name(request)
        tool_call = request.tool_call
        tool_call_id = tool_call.get("id")
        tool_call_id_str = tool_call_id if isinstance(tool_call_id, str) else ""
        options: list[dict[str, str]] = [{"value": _APPROVE, "label": "Approve once"}]
        if self.remember_choices:
            options.append(
                {"value": _APPROVE_SESSION, "label": "Always allow this tool in this session"}
            )
        options.append({"value": _REJECT, "label": "Reject"})
        if self.remember_choices:
            options.append(
                {"value": _REJECT_SESSION, "label": "Always reject this tool in this session"}
            )
        args = tool_call.get("args")
        metadata: dict[str, Any] = {
            "tool_name": tool_name,
            "tool_call_id": tool_call_id_str,
            "args": dict(args) if isinstance(args, Mapping) else {},
            "risk": risk,
            "mode": self.mode,
            "reason": reason,
        }
        return make_interaction_request(
            kind="tool_approval",
            questions=[
                {
                    "id": "decision",
                    "label": f"Allow tool call {tool_name}?",
                    "type": "single_select",
                    "options": options,
                    "allow_custom": False,
                    "required": True,
                }
            ],
            title=f"Approve tool call: {tool_name}",
            description=reason or f"Tool call {tool_name} requires human approval.",
            metadata=metadata,
            interaction_id=f"perm-{tool_call_id_str}" if tool_call_id_str else None,
        )

    def _record_human_decision(
        self, request: ToolCallRequest, interaction: Mapping[str, Any], response: Mapping[str, Any]
    ) -> tuple[bool, dict[str, str] | None, str, str]:
        """Return (approved, memory_update, note, choice)."""
        tool_name = self._tool_name(request)
        if response.get("cancelled"):
            return False, None, "Tool call approval was cancelled by the user.", "cancelled"
        answers = answer_values(interaction, response)
        choice = str(answers.get("decision", ""))
        memory = self._memory_from_state(request.state)
        if choice in (_APPROVE, _APPROVE_SESSION):
            new_memory = None
            if choice == _APPROVE_SESSION and self.remember_choices:
                new_memory = {**memory, tool_name: _ALLOW}
            return True, new_memory, "", choice
        new_memory = None
        if choice == _REJECT_SESSION and self.remember_choices:
            new_memory = {**memory, tool_name: _DENY}
        return False, new_memory, "Tool call rejected by the user.", choice

    @staticmethod
    def _emit(
        runtime: Runtime | None,
        *,
        tool: str,
        risk: RiskLevel,
        decision: str,
        source: str,
        reason: str,
    ) -> None:
        writer = getattr(runtime, "stream_writer", None)
        if not callable(writer):
            return
        event = {
            "type": _DECISION_EVENT,
            "tool": tool,
            "risk": risk,
            "decision": decision,
            "source": source,
            "reason": reason,
        }
        try:
            writer(event)
        except Exception:  # pragma: no cover - observability must not break runs
            pass

    @staticmethod
    def _rejection_message(request: ToolCallRequest, message: str) -> ToolMessage:
        tool_call = request.tool_call
        tool_call_id = tool_call.get("id")
        name = tool_call.get("name")
        return ToolMessage(
            content=message,
            tool_call_id=tool_call_id if isinstance(tool_call_id, str) else "",
            name=name if isinstance(name, str) else None,
            status="error",
        )

    @staticmethod
    def _with_memory(
        result: ToolMessage | Command[Any], memory: dict[str, str] | None
    ) -> ToolMessage | Command[Any]:
        if memory is None:
            return result
        if isinstance(result, Command):
            merged = _flatten_update(result.update)
            merged[_MEMORY_FIELD] = memory
            return Command(
                goto=result.goto, update=merged, resume=result.resume, graph=result.graph
            )
        return Command(update={"messages": [result], _MEMORY_FIELD: memory})

    # -- wrapper track --------------------------------------------------------

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        runtime = request.runtime
        tool_name = self._tool_name(request)
        risk = self.risk_for(tool_name)
        action, reason, source = self._decide(request, risk)
        if action == "smart":
            decision, reason, source = self._smart_decide(request, risk)
            if decision == "approve":
                action = "allow"
            elif decision == "reject":
                action = "deny"
            else:
                action = "ask"
        if action == "allow":
            if source in ("memory", "model", "callback"):
                self._emit(
                    runtime,
                    tool=tool_name,
                    risk=risk,
                    decision="allow",
                    source=source,
                    reason=reason,
                )
            return handler(request)
        if action == "deny":
            self._emit(
                runtime, tool=tool_name, risk=risk, decision="deny", source=source, reason=reason
            )
            return self._rejection_message(
                request, f"Tool call rejected by permission policy: {reason}"
            )
        interaction = self._approval_request(request, risk, reason)
        response = request_interaction(interaction)
        approved, new_memory, note, choice = self._record_human_decision(
            request, interaction, response
        )
        self._emit(
            runtime,
            tool=tool_name,
            risk=risk,
            decision="allow" if approved else "deny",
            source="human",
            reason=choice,
        )
        if approved:
            result = handler(request)
            return self._with_memory(result, new_memory)
        rejection = self._rejection_message(request, note or "Tool call rejected by the user.")
        return self._with_memory(rejection, new_memory)

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
    ) -> ToolMessage | Command[Any]:
        runtime = request.runtime
        tool_name = self._tool_name(request)
        risk = self.risk_for(tool_name)
        action, reason, source = self._decide(request, risk)
        if action == "smart":
            decision, reason, source = await self._asmart_decide(request, risk)
            if decision == "approve":
                action = "allow"
            elif decision == "reject":
                action = "deny"
            else:
                action = "ask"
        if action == "allow":
            if source in ("memory", "model", "callback"):
                self._emit(
                    runtime,
                    tool=tool_name,
                    risk=risk,
                    decision="allow",
                    source=source,
                    reason=reason,
                )
            return await handler(request)
        if action == "deny":
            self._emit(
                runtime, tool=tool_name, risk=risk, decision="deny", source=source, reason=reason
            )
            return self._rejection_message(
                request, f"Tool call rejected by permission policy: {reason}"
            )
        interaction = self._approval_request(request, risk, reason)
        response = request_interaction(interaction)
        approved, new_memory, note, choice = self._record_human_decision(
            request, interaction, response
        )
        self._emit(
            runtime,
            tool=tool_name,
            risk=risk,
            decision="allow" if approved else "deny",
            source="human",
            reason=choice,
        )
        if approved:
            result = await handler(request)
            return self._with_memory(result, new_memory)
        rejection = self._rejection_message(request, note or "Tool call rejected by the user.")
        return self._with_memory(rejection, new_memory)
