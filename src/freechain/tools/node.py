"""The tool protocol node (AGENTS.md Q53-Q56).

freechain follows the freegraph ``harness/demo/target.py`` shape: one
**tool node** dispatches an ``AIMessage``'s ``tool_calls`` by name, invokes the
matching :class:`~freechain.tools.base.Tool`, and appends ``ToolMessage``
results.  The node owns argument validation (via the tool schema), error
handling (Q55), unknown-tool reporting (Q56), ``wrap_tool_call`` middleware
wrapping (Q78), and injected runtime values (Q52).

Return-value handling (Q54):

* ``str`` / JSON-serializable object / multimodal list -> ``ToolMessage``;
* an already-built ``ToolMessage`` -> passed through (``tool_call_id`` re-bound
  to the dispatching call);
* a freegraph ``Command`` -> its ``update`` is applied and its ``goto`` is
  propagated as the node's routing command;
* a tool with ``return_direct=True`` causes the node to route to
  ``stop_target`` (END / after_agent) after the tool call(s) finish.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from freegraph.contracts import Command, GraphInterrupt, ParentCommand, RunConfig, Runtime

from freechain.messages import AIMessage, BaseMessage, ToolMessage

from .base import Tool, ToolCallRequest, ToolException, ToolMiddlewareError, serialize_tool_output
from .injection import ToolRuntime

__all__ = [
    "build_tools_by_name",
    "last_ai_and_pending_tool_calls",
    "make_atool_node",
    "make_tool_node",
]

SyncToolHandler = Callable[[ToolCallRequest], ToolMessage | Command[Any]]
SyncToolWrapFactory = Callable[[SyncToolHandler], SyncToolHandler]
AsyncToolHandler = Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]]
AsyncToolWrapFactory = Callable[[AsyncToolHandler], AsyncToolHandler]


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


def _tool_call_dict(raw_tool_call: Any) -> dict[str, Any]:
    if isinstance(raw_tool_call, Mapping):
        return dict(raw_tool_call)
    return {
        "id": getattr(raw_tool_call, "id", None),
        "name": getattr(raw_tool_call, "name", None),
        "args": getattr(raw_tool_call, "args", {}),
    }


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


def _make_tool_runtime(
    state: Mapping[str, Any], runtime: Runtime | None, tool_call_id: str
) -> ToolRuntime:
    inv_runtime = runtime if runtime is not None else Runtime()
    execution_info = getattr(inv_runtime, "execution_info", None)
    thread_id = getattr(execution_info, "thread_id", None) if execution_info is not None else None
    context = getattr(inv_runtime, "context", None)
    config = RunConfig(thread_id=thread_id, context=context)
    return ToolRuntime(
        state=state,
        context=context,
        config=config,
        store=getattr(inv_runtime, "store", None),
        stream_writer=getattr(inv_runtime, "stream_writer", None),
        tool_call_id=tool_call_id,
        execution_info=execution_info,
        previous=getattr(inv_runtime, "previous", None),
    )


def _finalize_output(tool_call_id: str, output: Any) -> ToolMessage | Command[Any]:
    if isinstance(output, Command):
        return output
    if isinstance(output, ToolMessage):
        output.tool_call_id = tool_call_id  # re-bind to the dispatching call
        return output
    return ToolMessage(content=serialize_tool_output(output), tool_call_id=tool_call_id)


def _command_items(update: Any) -> list[tuple[str, Any]]:
    if isinstance(update, Mapping):
        return list(update.items())
    if isinstance(update, Sequence) and not isinstance(update, (str, bytes)):
        items: list[tuple[str, Any]] = []
        for entry in update:
            if isinstance(entry, tuple) and len(entry) == 2:
                key, value = entry
                if isinstance(key, str):
                    items.append((key, value))
        return items
    return []


def _command_goto(command: Command[Any]) -> Any:
    goto = command.goto
    if goto is None:
        return None
    if isinstance(goto, str):
        return goto or None
    if isinstance(goto, Sequence) and not isinstance(goto, (str, bytes)) and len(goto) == 0:
        return None
    return goto


def _command_parts(
    command: Command[Any],
) -> tuple[list[BaseMessage], dict[str, Any], Any | None]:
    messages: list[BaseMessage] = []
    extra: dict[str, Any] = {}
    for key, value in _command_items(command.update):
        if (
            key == "messages"
            and isinstance(value, Sequence)
            and not isinstance(value, (str, bytes))
        ):
            messages.extend(item for item in value if isinstance(item, BaseMessage))
        else:
            extra[key] = value
    return messages, extra, _command_goto(command)


def _accumulate_result(
    result: ToolMessage | Command[Any],
    messages: list[BaseMessage],
    extra: dict[str, Any],
) -> Any | None:
    if isinstance(result, Command):
        cmd_messages, cmd_extra, goto = _command_parts(result)
        messages.extend(cmd_messages)
        extra.update(cmd_extra)
        return goto
    if not isinstance(result, ToolMessage):
        raise TypeError(
            f"tool handler must return ToolMessage or Command, got {type(result).__name__}"
        )
    messages.append(result)
    return None


def last_ai_and_pending_tool_calls(messages: Any) -> tuple[Any | None, list[Any]]:
    """Return the last ``AIMessage`` and its tool calls not yet answered.

    A tool call is *pending* while no :class:`ToolMessage` with its id appears
    after the last AI message.  Middleware (e.g. ``ToolCallLimitMiddleware``)
    may inject artificial error ``ToolMessage``s for blocked calls before the
    tools node runs, so the node and the model-to-tools route must dispatch
    only the still-pending calls.
    """
    if not messages:
        return None, []
    ai_index: int | None = None
    for index in range(len(messages) - 1, -1, -1):
        if isinstance(messages[index], AIMessage):
            ai_index = index
            break
    if ai_index is None:
        return None, []
    ai_message = messages[ai_index]
    tool_calls = list(ai_message.tool_calls or [])
    if not tool_calls:
        return ai_message, []
    answered: set[Any] = set()
    for message in messages[ai_index + 1 :]:
        if isinstance(message, ToolMessage):
            answered.add(getattr(message, "tool_call_id", None))
    pending = [call for call in tool_calls if _field(call, "id") not in answered]
    return ai_message, pending


def _last_tool_calls(messages: Any) -> list[Any]:
    """Return the pending tool calls of the last ``AIMessage``."""
    _, pending = last_ai_and_pending_tool_calls(messages)
    return pending


def _finish_command(
    result_messages: list[BaseMessage],
    extra: dict[str, Any],
    *,
    goto: Any,
) -> Command[Any] | dict[str, Any]:
    update: dict[str, Any] = {"messages": result_messages}
    update.update(extra)
    has_update = bool(result_messages) or bool(extra)
    if goto is not None:
        if has_update:
            return Command(goto=goto, update=update)
        return Command(goto=goto)
    return update


def _build_sync_base_handler(
    tools_by_name: Mapping[str, Tool],
    holder: dict[str, Any],
) -> SyncToolHandler:
    def handler(request: ToolCallRequest) -> ToolMessage | Command[Any]:
        tool_call = request.tool_call
        name = _field(tool_call, "name")
        tool_call_id = _field(tool_call, "id")
        args = _field(tool_call, "args", {})
        if not isinstance(tool_call_id, str) or not tool_call_id:
            raise ValueError(f"tool call is missing a valid 'id': {tool_call!r}")
        tool = tools_by_name.get(name) if isinstance(name, str) else None
        if tool is None:
            return _unknown_tool_message(tool_call, tools_by_name, tool_call_id)
        tool_runtime = _make_tool_runtime(request.state, request.runtime, tool_call_id)
        output = tool.invoke(args if isinstance(args, dict) else {}, runtime=tool_runtime)
        holder["executed"] = True
        if tool.return_direct:
            holder["return_direct"] = True
        return _finalize_output(tool_call_id, output)

    return handler


def _build_async_base_handler(
    tools_by_name: Mapping[str, Tool],
    holder: dict[str, Any],
) -> AsyncToolHandler:
    async def handler(request: ToolCallRequest) -> ToolMessage | Command[Any]:
        tool_call = request.tool_call
        name = _field(tool_call, "name")
        tool_call_id = _field(tool_call, "id")
        args = _field(tool_call, "args", {})
        if not isinstance(tool_call_id, str) or not tool_call_id:
            raise ValueError(f"tool call is missing a valid 'id': {tool_call!r}")
        tool = tools_by_name.get(name) if isinstance(name, str) else None
        if tool is None:
            return _unknown_tool_message(tool_call, tools_by_name, tool_call_id)
        tool_runtime = _make_tool_runtime(request.state, request.runtime, tool_call_id)
        output = await tool.ainvoke(args if isinstance(args, dict) else {}, runtime=tool_runtime)
        holder["executed"] = True
        if tool.return_direct:
            holder["return_direct"] = True
        return _finalize_output(tool_call_id, output)

    return handler


def make_tool_node(
    tools: Sequence[Tool],
    *,
    strict: bool = False,
    stop_target: str = "__end__",
    loop_target: str | None = None,
    self_target: str | None = None,
    wrap_tool_call: SyncToolWrapFactory | None = None,
) -> Callable[..., Any]:
    """Build a synchronous tool node from a list of tools.

    The returned node reads ``state["messages"][-1].tool_calls``, dispatches
    each call, and returns a state update (or a freegraph ``Command`` when a
    tool returned ``goto`` or triggered ``return_direct``).  With
    ``strict=True`` tool errors propagate instead of becoming error
    ``ToolMessage``s (Q55).  ``wrap_tool_call`` is a middleware wrapper factory
    applied around each individual tool call (first registered = outermost).
    """
    tools_by_name = build_tools_by_name(tools)

    def tool_node(state: Mapping[str, Any], runtime: Runtime | None = None) -> Any:
        result_messages: list[BaseMessage] = []
        extra: dict[str, Any] = {}
        explicit_goto: Any | None = None
        return_direct_triggered = False
        inv_runtime = runtime if runtime is not None else Runtime()

        pending_calls = _last_tool_calls(state["messages"])
        calls = pending_calls[:1] if self_target is not None else pending_calls
        for raw_tool_call in calls:
            tool_call = _tool_call_dict(raw_tool_call)
            tool_call_id = tool_call.get("id")
            if not isinstance(tool_call_id, str) or not tool_call_id:
                raise ValueError(f"tool call is missing a valid 'id': {tool_call!r}")
            holder: dict[str, Any] = {}
            request = ToolCallRequest(tool_call=tool_call, state=state, runtime=inv_runtime)
            base_handler = _build_sync_base_handler(tools_by_name, holder)
            handler = wrap_tool_call(base_handler) if wrap_tool_call is not None else base_handler
            try:
                result = handler(request)
            except (GraphInterrupt, ParentCommand, ToolMiddlewareError):
                raise
            except Exception as exc:  # noqa: BLE001 - reported to the model
                if strict:
                    raise
                result_messages.append(_error_message(tool_call_id, exc))
                continue
            if holder.get("return_direct"):
                return_direct_triggered = True
            goto = _accumulate_result(result, result_messages, extra)
            if goto is not None:
                explicit_goto = goto

        final_goto = explicit_goto
        if final_goto is None and return_direct_triggered:
            final_goto = stop_target
        if final_goto is None and self_target is not None and len(pending_calls) > 1:
            final_goto = self_target
        if final_goto is None and loop_target is not None:
            final_goto = loop_target
        return _finish_command(result_messages, extra, goto=final_goto)

    return tool_node


def make_atool_node(
    tools: Sequence[Tool],
    *,
    strict: bool = False,
    stop_target: str = "__end__",
    loop_target: str | None = None,
    self_target: str | None = None,
    wrap_tool_call: AsyncToolWrapFactory | None = None,
) -> Callable[..., Awaitable[Any]]:
    """Build an asynchronous tool node from a list of tools.

    Mirrors :func:`make_tool_node` but awaits coroutine tools via ``ainvoke``.
    """
    tools_by_name = build_tools_by_name(tools)

    async def atool_node(state: Mapping[str, Any], runtime: Runtime | None = None) -> Any:
        result_messages: list[BaseMessage] = []
        extra: dict[str, Any] = {}
        explicit_goto: Any | None = None
        return_direct_triggered = False
        inv_runtime = runtime if runtime is not None else Runtime()

        pending_calls = _last_tool_calls(state["messages"])
        calls = pending_calls[:1] if self_target is not None else pending_calls
        for raw_tool_call in calls:
            tool_call = _tool_call_dict(raw_tool_call)
            tool_call_id = tool_call.get("id")
            if not isinstance(tool_call_id, str) or not tool_call_id:
                raise ValueError(f"tool call is missing a valid 'id': {tool_call!r}")
            holder: dict[str, Any] = {}
            request = ToolCallRequest(tool_call=tool_call, state=state, runtime=inv_runtime)
            base_handler = _build_async_base_handler(tools_by_name, holder)
            handler = wrap_tool_call(base_handler) if wrap_tool_call is not None else base_handler
            try:
                result = await handler(request)
            except (GraphInterrupt, ParentCommand, ToolMiddlewareError):
                raise
            except Exception as exc:  # noqa: BLE001 - reported to the model
                if strict:
                    raise
                result_messages.append(_error_message(tool_call_id, exc))
                continue
            if holder.get("return_direct"):
                return_direct_triggered = True
            goto = _accumulate_result(result, result_messages, extra)
            if goto is not None:
                explicit_goto = goto

        final_goto = explicit_goto
        if final_goto is None and return_direct_triggered:
            final_goto = stop_target
        if final_goto is None and self_target is not None and len(pending_calls) > 1:
            final_goto = self_target
        if final_goto is None and loop_target is not None:
            final_goto = loop_target
        return _finish_command(result_messages, extra, goto=final_goto)

    return atool_node
