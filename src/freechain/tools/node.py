"""The tool protocol node (AGENTS.md Q53).

freechain follows the freegraph ``harness/demo/target.py`` shape: one
**tool node** dispatches an ``AIMessage``'s ``tool_calls`` by name, invokes the
matching :class:`~freechain.tools.base.Tool`, and appends ``ToolMessage``
results.  The node owns argument validation (via the tool schema), error
handling (Q55), and unknown-tool reporting (Q56); it does **not** compile one
node per tool.

Return-value handling (Q54) in this slice:

* ``str`` / JSON-serializable object / multimodal list -> ``ToolMessage``;
* an already-built ``ToolMessage`` -> passed through (``tool_call_id`` re-bound
  to the dispatching call);
* a freegraph ``Command`` -> its dict ``update`` is merged into the state
  update; ``goto`` routing is applied by the agent loop (M1 slice 4);
* ``return_direct`` is carried on the :class:`Tool` for the agent loop to read.

Injected arguments (Q52) and streaming chunk aggregation are follow-ups.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from freegraph.contracts import Command

from freechain.messages import ToolMessage

from .base import Tool, ToolException, serialize_tool_output

__all__ = ["build_tools_by_name", "make_tool_node", "make_atool_node"]


def build_tools_by_name(tools: Sequence[Tool]) -> dict[str, Tool]:
    """Index tools by name, rejecting duplicate names at assembly time (Q56)."""
    by_name: dict[str, Tool] = {}
    for tool in tools:
        if tool.name in by_name:
            raise ValueError(f"duplicate tool name '{tool.name}'; tools must have unique names")
        by_name[tool.name] = tool
    return by_name


def _error_content(exc: BaseException) -> str:
    """Model-readable error text for a failed tool call (Q55)."""
    if isinstance(exc, ToolException):
        return str(exc)
    return f"{type(exc).__name__}: {exc}"


def _unknown_tool_content(name: Any, available: Sequence[str]) -> str:
    names = ", ".join(available) if available else "(none)"
    return f"Error: tool '{name}' not found. Available tools: {names}"


def _field(tool_call: Any, key: str, default: Any = None) -> Any:
    if isinstance(tool_call, Mapping):
        return tool_call.get(key, default)
    return getattr(tool_call, key, default)


def _resolve(
    tool_call: Any, tools_by_name: Mapping[str, Tool]
) -> tuple[Tool | None, str, dict[str, Any]]:
    """Validate one tool call and look up its tool.

    Returns ``(tool_or_None, tool_call_id, args)``.  Raises ``ValueError`` if
    the call lacks a valid ``id``.  A ``None`` tool means "unknown tool name".
    """
    name = _field(tool_call, "name")
    tool_call_id = _field(tool_call, "id")
    args = _field(tool_call, "args", {})
    if not isinstance(tool_call_id, str) or not tool_call_id:
        raise ValueError(f"tool call is missing a valid 'id': {tool_call!r}")
    tool = tools_by_name.get(name) if isinstance(name, str) else None
    return tool, tool_call_id, (args if isinstance(args, dict) else {})


def _unknown_tool_message(
    tool_call: Any, tools_by_name: Mapping[str, Tool], tool_call_id: str
) -> ToolMessage:
    return ToolMessage(
        content=_unknown_tool_content(_field(tool_call, "name"), sorted(tools_by_name)),
        tool_call_id=tool_call_id,
        status="error",
    )


def _error_message(tool_call_id: str, exc: BaseException) -> ToolMessage:
    return ToolMessage(content=_error_content(exc), tool_call_id=tool_call_id, status="error")


def _finalize(tool_call_id: str, output: Any) -> tuple[list[ToolMessage], dict[str, Any]]:
    """Convert raw tool output into ``(messages, extra state update)``."""
    if isinstance(output, Command):
        return _command_to_update(output)
    if isinstance(output, ToolMessage):
        output.tool_call_id = tool_call_id  # re-bind to the dispatching call
        return [output], {}
    return (
        [ToolMessage(content=serialize_tool_output(output), tool_call_id=tool_call_id)],
        {},
    )


def _command_to_update(command: Command[Any]) -> tuple[list[ToolMessage], dict[str, Any]]:
    """Merge a tool-returned ``Command``'s dict update into a state update.

    ``goto`` routing is intentionally not applied here; the agent loop (M1
    slice 4) consumes it.
    """
    update = command.update
    if not isinstance(update, Mapping):
        return [], {}
    messages: list[ToolMessage] = []
    extra: dict[str, Any] = {}
    for key, value in update.items():
        if (
            key == "messages"
            and isinstance(value, Sequence)
            and not isinstance(value, (str, bytes))
        ):
            messages.extend(item for item in value if isinstance(item, ToolMessage))
        else:
            extra[key] = value
    return messages, extra


def _last_tool_calls(messages: Any) -> list[Any]:
    """Extract ``tool_calls`` from the last message; tolerate empty histories."""
    if not messages:
        return []
    tool_calls = getattr(messages[-1], "tool_calls", None)
    return list(tool_calls) if tool_calls else []


def _finish(result_messages: list[ToolMessage], extra: dict[str, Any]) -> dict[str, Any]:
    update: dict[str, Any] = {"messages": result_messages}
    update.update(extra)
    return update


def make_tool_node(
    tools: Sequence[Tool],
    *,
    strict: bool = False,
) -> Callable[[Mapping[str, Any]], dict[str, Any]]:
    """Build a synchronous tool node from a list of tools.

    The returned node reads ``state["messages"][-1].tool_calls``, dispatches
    each call, and returns a state update.  With ``strict=True`` tool errors
    propagate instead of becoming error ``ToolMessage``s (Q55).
    """
    tools_by_name = build_tools_by_name(tools)

    def tool_node(state: Mapping[str, Any]) -> dict[str, Any]:
        result_messages: list[ToolMessage] = []
        extra: dict[str, Any] = {}
        for tool_call in _last_tool_calls(state["messages"]):
            tool, tool_call_id, args = _resolve(tool_call, tools_by_name)
            if tool is None:
                result_messages.append(
                    _unknown_tool_message(tool_call, tools_by_name, tool_call_id)
                )
                continue
            try:
                output = tool.invoke(args)
            except Exception as exc:  # noqa: BLE001 - reported to the model
                if strict:
                    raise
                result_messages.append(_error_message(tool_call_id, exc))
                continue
            messages, upd = _finalize(tool_call_id, output)
            result_messages.extend(messages)
            extra.update(upd)
        return _finish(result_messages, extra)

    return tool_node


def make_atool_node(
    tools: Sequence[Tool],
    *,
    strict: bool = False,
) -> Callable[[Mapping[str, Any]], Awaitable[dict[str, Any]]]:
    """Build an asynchronous tool node from a list of tools.

    Mirrors :func:`make_tool_node` but awaits coroutine tools via ``ainvoke``.
    """
    tools_by_name = build_tools_by_name(tools)

    async def atool_node(state: Mapping[str, Any]) -> dict[str, Any]:
        result_messages: list[ToolMessage] = []
        extra: dict[str, Any] = {}
        for tool_call in _last_tool_calls(state["messages"]):
            tool, tool_call_id, args = _resolve(tool_call, tools_by_name)
            if tool is None:
                result_messages.append(
                    _unknown_tool_message(tool_call, tools_by_name, tool_call_id)
                )
                continue
            try:
                output = await tool.ainvoke(args)
            except Exception as exc:  # noqa: BLE001 - reported to the model
                if strict:
                    raise
                result_messages.append(_error_message(tool_call_id, exc))
                continue
            messages, upd = _finalize(tool_call_id, output)
            result_messages.extend(messages)
            extra.update(upd)
        return _finish(result_messages, extra)

    return atool_node
