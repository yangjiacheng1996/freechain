"""``create_agent`` — the freechain agent factory (AGENTS.md Q71-Q79).

``create_agent`` assembles a ReAct agent on top of a freegraph ``StateGraph``
and returns the compiled graph.  The default topology is::

    START -> model -> (tool_calls?) -> tools -> model -> ... -> END

With middleware present, the node-track hooks become explicit graph steps::

    START -> before_agent -> before_model -> model -> after_model
              -> (tool_calls? -> tools -> before_model | after_agent) -> END

The mandatory Goal node reviews at the idle boundary.

Middleware extras: node-track hooks, ``wrap_model_call`` / ``wrap_tool_call``,
``dynamic_prompt``, injected/filtered tools, and merged ``state_schema`` fields
are all wired here.  When any tool or middleware hook is asynchronous the
factory builds async graph nodes; use ``ainvoke`` / ``astream`` for that agent.
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, TypedDict, get_type_hints

from freegraph.contracts import Checkpointer, CompiledGraph, Runtime, Store
from freegraph.graph import END, START, StateGraph

from freechain.chat_models import BaseChatModel
from freechain.chat_models.errors import StructuredOutputError
from freechain.chat_models.profile import StructuredOutputMethod, select_structured_output_method
from freechain.chat_models.structured import (
    build_schema_tool,
    native_format_instruction,
    parse_structured_json_text,
    resolve_schema,
    validate_structured_data,
)
from freechain.messages import AIMessage, BaseMessage, SystemMessage
from freechain.tools import Tool
from freechain.tools.node import (
    AsyncToolHandler,
    AsyncToolWrapFactory,
    SyncToolHandler,
    SyncToolWrapFactory,
    build_tools_by_name,
    make_atool_node,
    make_tool_node,
)

from .goal import GoalReviewer, ModelGoalReviewer, make_goal_node
from .middleware import AgentMiddleware, ModelRequest
from .state import AgentState

__all__ = ["create_agent"]

#: Node names in the default / middleware topologies.
MODEL_NODE = "model"
TOOLS_NODE = "tools"
GOAL_NODE = "goal"
BEFORE_AGENT_NODE = "before_agent"
BEFORE_MODEL_NODE = "before_model"
AFTER_MODEL_NODE = "after_model"
AFTER_AGENT_NODE = "after_agent"

_ASYNC_HOOK_NAMES = (
    "abefore_agent",
    "abefore_model",
    "aafter_model",
    "aafter_agent",
    "awrap_model_call",
    "awrap_tool_call",
    "adynamic_prompt",
)


def _merge_updates(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    """Combine two state updates: concatenate lists, otherwise last-write-wins."""
    merged = dict(base)
    for key, value in extra.items():
        if key in merged and isinstance(merged[key], list) and isinstance(value, list):
            merged[key] = [*merged[key], *value]
        else:
            merged[key] = value
    return merged


def _schema_annotations(schema: type) -> dict[str, Any]:
    try:
        return dict(get_type_hints(schema, include_extras=True))
    except Exception:  # pragma: no cover - defensive: unresolvable forward refs
        return dict(getattr(schema, "__annotations__", {}))


def _merge_state_schemas(base: type, middleware: Sequence[AgentMiddleware]) -> type:
    """Merge middleware ``state_schema`` fields into the agent state schema."""
    extras = [
        schema for mw in middleware if (schema := getattr(mw, "state_schema", None)) is not None
    ]
    if not extras:
        return base
    fields: dict[str, Any] = dict(_schema_annotations(base))
    for schema in extras:
        for key, annotation in _schema_annotations(schema).items():
            if key in fields and fields[key] != annotation:
                raise ValueError(
                    f"conflicting state_schema field '{key}' between the agent state "
                    f"schema and middleware schema {schema.__name__!r}"
                )
            fields[key] = annotation
    name = f"{getattr(base, '__name__', 'AgentState')}WithMiddleware"
    return TypedDict(name, fields)  # type: ignore[operator, no-any-return]


def _ensure_state_field(schema: type, name: str) -> type:
    """Add a standard state field (``Any``) when a custom schema lacks it."""
    fields = _schema_annotations(schema)
    if name in fields:
        return schema
    fields[name] = Any
    suffix = name.title().replace("_", "")
    merged_name = f"{getattr(schema, '__name__', 'AgentState')}With{suffix}"
    return TypedDict(merged_name, fields)  # type: ignore[operator, no-any-return]


class _ResponseFormatSupport:
    """Agent-side structured-output handling for ``create_agent(response_format=...)``.

    ``tool_calling``: the schema is exposed as an extra tool; when the model
    calls it the node parses + validates the arguments, stores
    ``structured_response`` and replaces the message with a plain final
    ``AIMessage`` so the idle-boundary Goal review still runs.

    Provider-native (``json_schema`` / ``json_object``): the ``response_format``
    payload is sent on every model call; the final text reply (no tool calls)
    is parsed and validated into ``structured_response``.
    """

    def __init__(self, schema: Any, method: StructuredOutputMethod) -> None:
        self.resolved = resolve_schema(schema)
        self.method = method
        self.tool: Tool | None = None
        self.response_format: dict[str, Any] | None = None
        self.instruction: SystemMessage | None = None
        if method == "tool_calling":
            self.tool = build_schema_tool(self.resolved)
        else:
            self.instruction = native_format_instruction(self.resolved)
            if method == "json_schema":
                self.response_format = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": self.resolved.name,
                        "schema": self.resolved.json_schema,
                        "strict": True,
                    },
                }
            else:
                self.response_format = {"type": "json_object"}

    def node_update(self, response: AIMessage) -> dict[str, Any]:
        if self.tool is not None:
            name = self.tool.name
            call = next((tc for tc in response.tool_calls if tc.get("name") == name), None)
            if call is None:
                if not response.tool_calls:
                    raise StructuredOutputError(
                        f"model did not call the structured output tool {name!r}",
                        raw_output=response,
                        schema=self.resolved.json_schema,
                    )
                return {"messages": [response]}
            args = call.get("args")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError as exc:
                    raise StructuredOutputError(
                        f"structured output tool arguments are not valid JSON: {exc}",
                        raw_output=args,
                        schema=self.resolved.json_schema,
                        validation_error=exc,
                    ) from exc
            parsed = validate_structured_data(self.resolved, args)
            final = AIMessage(
                content=json.dumps(args, ensure_ascii=False, default=str),
                id=response.id,
                additional_kwargs=dict(response.additional_kwargs),
                response_metadata={
                    **response.response_metadata,
                    "structured_output_tool": name,
                },
            )
            return {"messages": [final], "structured_response": parsed}
        if response.tool_calls:
            return {"messages": [response]}
        parsed = parse_structured_json_text(self.resolved, response.text)
        return {"messages": [response], "structured_response": parsed}


def _apply_lifecycle(
    middleware: Sequence[AgentMiddleware],
    hook_name: str,
    state: Mapping[str, Any],
    runtime: Runtime,
    *,
    reverse: bool,
) -> dict[str, Any]:
    update: dict[str, Any] = {}
    items = reversed(middleware) if reverse else middleware
    for mw in items:
        result = getattr(mw, hook_name)(state, runtime)
        if result:
            update = _merge_updates(update, result)
    return update


async def _apply_lifecycle_async(
    middleware: Sequence[AgentMiddleware],
    hook_name: str,
    state: Mapping[str, Any],
    runtime: Runtime,
    *,
    reverse: bool,
) -> dict[str, Any]:
    update: dict[str, Any] = {}
    items = reversed(middleware) if reverse else middleware
    for mw in items:
        result = await getattr(mw, "a" + hook_name)(state, runtime)
        if result:
            update = _merge_updates(update, result)
    return update


def _collect_dynamic_prompts(
    middleware: Sequence[AgentMiddleware],
    state: Mapping[str, Any],
    runtime: Runtime,
) -> list[SystemMessage]:
    prompts: list[SystemMessage] = []
    for mw in middleware:
        prompt = mw.dynamic_prompt(state, runtime)
        if prompt is not None:
            prompts.append(prompt if isinstance(prompt, SystemMessage) else SystemMessage(prompt))
    return prompts


async def _collect_dynamic_prompts_async(
    middleware: Sequence[AgentMiddleware],
    state: Mapping[str, Any],
    runtime: Runtime,
) -> list[SystemMessage]:
    prompts: list[SystemMessage] = []
    for mw in middleware:
        prompt = await mw.adynamic_prompt(state, runtime)
        if prompt is not None:
            prompts.append(prompt if isinstance(prompt, SystemMessage) else SystemMessage(prompt))
    return prompts


def _wrap_model_one(
    mw: AgentMiddleware,
    handler: Callable[[ModelRequest], AIMessage],
) -> Callable[[ModelRequest], AIMessage]:
    def wrapped(request: ModelRequest) -> AIMessage:
        return mw.wrap_model_call(request, handler)

    return wrapped


def _wrap_model_one_async(
    mw: AgentMiddleware,
    handler: Callable[[ModelRequest], Awaitable[AIMessage]],
) -> Callable[[ModelRequest], Awaitable[AIMessage]]:
    async def wrapped(request: ModelRequest) -> AIMessage:
        return await mw.awrap_model_call(request, handler)

    return wrapped


def _build_model_handler(
    middleware: Sequence[AgentMiddleware],
    base_handler: Callable[[ModelRequest], AIMessage],
) -> Callable[[ModelRequest], AIMessage]:
    handler = base_handler
    for mw in reversed(middleware):
        handler = _wrap_model_one(mw, handler)
    return handler


def _build_model_handler_async(
    middleware: Sequence[AgentMiddleware],
    base_handler: Callable[[ModelRequest], Awaitable[AIMessage]],
) -> Callable[[ModelRequest], Awaitable[AIMessage]]:
    handler = base_handler
    for mw in reversed(middleware):
        handler = _wrap_model_one_async(mw, handler)
    return handler


def _wrap_tool_one(
    mw: AgentMiddleware,
    handler: SyncToolHandler,
) -> SyncToolHandler:
    def wrapped(request: Any) -> Any:
        return mw.wrap_tool_call(request, handler)

    return wrapped


def _wrap_tool_one_async(
    mw: AgentMiddleware,
    handler: AsyncToolHandler,
) -> AsyncToolHandler:
    async def wrapped(request: Any) -> Any:
        return await mw.awrap_tool_call(request, handler)

    return wrapped


def _build_tool_wrap_sync(
    middleware: Sequence[AgentMiddleware],
) -> SyncToolWrapFactory | None:
    if not middleware:
        return None

    def factory(handler: SyncToolHandler) -> SyncToolHandler:
        wrapped = handler
        for mw in reversed(middleware):
            wrapped = _wrap_tool_one(mw, wrapped)
        return wrapped

    return factory


def _build_tool_wrap_async(
    middleware: Sequence[AgentMiddleware],
) -> AsyncToolWrapFactory | None:
    if not middleware:
        return None

    def factory(handler: AsyncToolHandler) -> AsyncToolHandler:
        wrapped = handler
        for mw in reversed(middleware):
            wrapped = _wrap_tool_one_async(mw, wrapped)
        return wrapped

    return factory


def _middleware_overrides_async(mw: AgentMiddleware) -> bool:
    cls = type(mw)
    return any(
        getattr(cls, name) is not getattr(AgentMiddleware, name) for name in _ASYNC_HOOK_NAMES
    )


def _tool_is_async(tool: Tool) -> bool:
    return inspect.iscoroutinefunction(tool.func)


def _validate_async_middleware(middleware: Sequence[AgentMiddleware]) -> None:
    for mw in middleware:
        cls = type(mw)
        if (
            cls.wrap_model_call is not AgentMiddleware.wrap_model_call
            and cls.awrap_model_call is AgentMiddleware.awrap_model_call
        ):
            raise ValueError(
                f"middleware {cls.__name__} overrides sync wrap_model_call but not "
                "awrap_model_call; implement awrap_model_call to use it in an async agent"
            )
        if (
            cls.wrap_tool_call is not AgentMiddleware.wrap_tool_call
            and cls.awrap_tool_call is AgentMiddleware.awrap_tool_call
        ):
            raise ValueError(
                f"middleware {cls.__name__} overrides sync wrap_tool_call but not "
                "awrap_tool_call; implement awrap_tool_call to use it in an async agent"
            )


def _make_hook_nodes(
    middleware: Sequence[AgentMiddleware], *, async_mode: bool
) -> dict[str, Callable[..., Any]]:
    hooks: dict[str, tuple[str, bool]] = {
        BEFORE_AGENT_NODE: ("before_agent", False),
        BEFORE_MODEL_NODE: ("before_model", False),
        AFTER_MODEL_NODE: ("after_model", True),
        AFTER_AGENT_NODE: ("after_agent", True),
    }
    nodes: dict[str, Callable[..., Any]] = {}
    if async_mode:

        def make_async(node_hook: str, rev: bool) -> Callable[..., Any]:
            async def node(state: dict[str, Any], runtime: Runtime | None = None) -> Any:
                rt = runtime if runtime is not None else Runtime()
                return await _apply_lifecycle_async(middleware, node_hook, state, rt, reverse=rev)

            return node

        for node_name, (hook_name, rev) in hooks.items():
            nodes[node_name] = make_async(hook_name, rev)
    else:

        def make_sync(node_hook: str, rev: bool) -> Callable[..., Any]:
            def node(state: dict[str, Any], runtime: Runtime | None = None) -> Any:
                rt = runtime if runtime is not None else Runtime()
                return _apply_lifecycle(middleware, node_hook, state, rt, reverse=rev)

            return node

        for node_name, (hook_name, rev) in hooks.items():
            nodes[node_name] = make_sync(hook_name, rev)
    return nodes


def create_agent(
    model: BaseChatModel,
    tools: Sequence[Tool] | None = None,
    *,
    system_prompt: str | SystemMessage | None = None,
    middleware: Sequence[AgentMiddleware] = (),
    response_format: Any | None = None,
    goal_reviewer: GoalReviewer | None = None,
    objective: str | None = None,
    max_rounds: int = 8,
    strict_tool_errors: bool = False,
    state_schema: type | None = None,
    context_schema: type | None = None,
    checkpointer: Checkpointer | None = None,
    store: Store | None = None,
    interrupt_before: list[str] | None = None,
    interrupt_after: list[str] | None = None,
    debug: bool = False,
    name: str | None = None,
    cache: Any = None,
    transformers: Sequence[Callable[..., Any]] | None = None,
) -> CompiledGraph:
    """Create a ReAct agent graph and return its compiled form.

    Args:
        model: the chat model driving the loop (freechain ``BaseChatModel``).
        tools: tools for the agent; ``None`` / empty yields a model-only agent.
        system_prompt: ``str`` or :class:`SystemMessage` prepended to model input.
        middleware: middleware instances (Q77-Q79).
        response_format: structured-output schema (Pydantic ``BaseModel``
            subclass, ``TypedDict`` or JSON-schema dict).  The strategy is
            auto-selected from the model profile (provider-native
            ``json_schema`` / ``json_object`` or ``tool_calling``); the parsed
            value is stored under the ``structured_response`` state key (Q70 /
            Q75).
        goal_reviewer: Goal plugin reviewer (Q71-Q73).  Defaults to a
            model-based :class:`~freechain.agents.goal.ModelGoalReviewer`
            driving ``model`` (one extra review call per idle boundary); pass
            :class:`~freechain.agents.goal.DefaultGoalReviewer` (or any custom
            judge) to override.
        objective: goal objective; defaults to the first user message.
        max_rounds: guardrail bounding continuation rounds (Q71).
        strict_tool_errors: when ``True``, tool errors propagate instead of
            becoming error ``ToolMessage``s (Q55).
        state_schema: state schema override; defaults to :class:`AgentState`.
        context_schema: runtime context schema (Q33), forwarded to the graph.
        checkpointer: freegraph checkpointer for persistence / memory.
        store: freegraph store for cross-thread persistence.
        interrupt_before: node names to interrupt before (HITL).
        interrupt_after: node names to interrupt after (HITL).
        debug: verbose graph-execution logging.
        name: graph name.
        cache: graph cache policy (simplified passthrough).
        transformers: state transformers (simplified passthrough).

    Returns:
        The compiled freegraph graph.  If any tool or middleware hook is
        asynchronous the graph uses async nodes; invoke it with ``ainvoke`` /
        ``astream``.
    """
    if not isinstance(model, BaseChatModel):
        raise TypeError(
            "create_agent 'model' must be a freechain BaseChatModel instance; "
            "string model identifiers need init_chat_model"
        )

    middleware_list = list(middleware)

    tool_list = list(tools) if tools else []
    for mw in middleware_list:
        tool_list.extend(getattr(mw, "tools", ()) or ())
    for mw in middleware_list:
        tool_list = list(mw.filter_tools(tool_list))
    for tool in tool_list:
        if not isinstance(tool, Tool):
            raise TypeError(
                f"agent tools must be freechain Tool instances, got {type(tool).__name__}"
            )

    format_support: _ResponseFormatSupport | None = None
    if response_format is not None:
        method = select_structured_output_method(model.model_profile, None)
        format_support = _ResponseFormatSupport(response_format, method)
        if format_support.tool is not None:
            schema_tool_name = format_support.tool.name
            if any(tool.name == schema_tool_name for tool in tool_list):
                raise ValueError(
                    f"response_format schema tool name {schema_tool_name!r} collides "
                    "with an agent tool of the same name"
                )
            tool_list.append(format_support.tool)

    if tool_list:
        build_tools_by_name(tool_list)

    active_model = model.bind_tools(tool_list) if tool_list else model

    system_message: SystemMessage | None
    if system_prompt is None:
        system_message = None
    elif isinstance(system_prompt, SystemMessage):
        system_message = system_prompt
    else:
        system_message = SystemMessage(system_prompt)

    schema = _merge_state_schemas(
        state_schema if state_schema is not None else AgentState,
        middleware_list,
    )
    if format_support is not None:
        schema = _ensure_state_field(schema, "structured_response")
    builder = StateGraph(schema, context_schema)

    has_tools = bool(tool_list)
    has_middleware = bool(middleware_list)
    async_mode = any(_tool_is_async(tool) for tool in tool_list) or any(
        _middleware_overrides_async(mw) for mw in middleware_list
    )
    if async_mode:
        _validate_async_middleware(middleware_list)

    finish_target = AFTER_AGENT_NODE if has_middleware else END
    loop_target = BEFORE_MODEL_NODE if has_middleware else MODEL_NODE

    model_call_kwargs: dict[str, Any] = {}
    if format_support is not None and format_support.response_format is not None:
        model_call_kwargs["response_format"] = format_support.response_format

    if async_mode:

        async def base_model_handler_async(request: ModelRequest) -> AIMessage:
            return await active_model.ainvoke(request.messages, **model_call_kwargs)

        async_model_handler = _build_model_handler_async(middleware_list, base_model_handler_async)

        async def async_model_node(
            state: dict[str, Any], runtime: Runtime | None = None
        ) -> dict[str, Any]:
            rt = runtime if runtime is not None else Runtime()
            messages: list[BaseMessage] = list(state["messages"])
            prompts: list[SystemMessage] = []
            if system_message is not None:
                prompts.append(system_message)
            prompts.extend(await _collect_dynamic_prompts_async(middleware_list, state, rt))
            if format_support is not None and format_support.instruction is not None:
                prompts.append(format_support.instruction)
            if prompts:
                messages = [*prompts, *messages]
            request = ModelRequest(messages=messages, state=state, runtime=rt)
            response = await async_model_handler(request)
            if format_support is not None:
                return format_support.node_update(response)
            return {"messages": [response]}

        builder.add_node(MODEL_NODE, async_model_node)
    else:

        def base_model_handler(request: ModelRequest) -> AIMessage:
            return active_model.invoke(request.messages, **model_call_kwargs)

        model_handler = _build_model_handler(middleware_list, base_model_handler)

        def sync_model_node(
            state: dict[str, Any], runtime: Runtime | None = None
        ) -> dict[str, Any]:
            rt = runtime if runtime is not None else Runtime()
            messages = list(state["messages"])
            prompts: list[SystemMessage] = []
            if system_message is not None:
                prompts.append(system_message)
            prompts.extend(_collect_dynamic_prompts(middleware_list, state, rt))
            if format_support is not None and format_support.instruction is not None:
                prompts.append(format_support.instruction)
            if prompts:
                messages = [*prompts, *messages]
            request = ModelRequest(messages=messages, state=state, runtime=rt)
            response = model_handler(request)
            if format_support is not None:
                return format_support.node_update(response)
            return {"messages": [response]}

        builder.add_node(MODEL_NODE, sync_model_node)

    if has_tools:
        if async_mode:
            builder.add_node(
                TOOLS_NODE,
                make_atool_node(
                    tool_list,
                    strict=strict_tool_errors,
                    stop_target=finish_target,
                    loop_target=loop_target,
                    wrap_tool_call=_build_tool_wrap_async(middleware_list),
                ),
            )
        else:
            builder.add_node(
                TOOLS_NODE,
                make_tool_node(
                    tool_list,
                    strict=strict_tool_errors,
                    stop_target=finish_target,
                    loop_target=loop_target,
                    wrap_tool_call=_build_tool_wrap_sync(middleware_list),
                ),
            )

    builder.add_node(
        GOAL_NODE,
        make_goal_node(
            goal_reviewer if goal_reviewer is not None else ModelGoalReviewer(model),
            objective=objective,
            max_rounds=max_rounds,
            loop_target=BEFORE_MODEL_NODE if has_middleware else MODEL_NODE,
            finish_target=finish_target,
        ),
    )

    if has_middleware:
        hook_nodes = _make_hook_nodes(middleware_list, async_mode=async_mode)
        for node_name, node_fn in hook_nodes.items():
            builder.add_node(node_name, node_fn)

    if has_middleware:
        builder.add_edge(START, BEFORE_AGENT_NODE)
        builder.add_edge(BEFORE_AGENT_NODE, BEFORE_MODEL_NODE)
        builder.add_edge(BEFORE_MODEL_NODE, MODEL_NODE)
        builder.add_edge(MODEL_NODE, AFTER_MODEL_NODE)
        builder.add_edge(AFTER_AGENT_NODE, END)
        if has_tools:
            builder.add_conditional_edges(
                AFTER_MODEL_NODE,
                _make_route(TOOLS_NODE, GOAL_NODE),
                [TOOLS_NODE, GOAL_NODE],
            )
        else:
            builder.add_edge(AFTER_MODEL_NODE, GOAL_NODE)
    else:
        builder.add_edge(START, MODEL_NODE)
        if has_tools:
            builder.add_conditional_edges(
                MODEL_NODE,
                _make_route(TOOLS_NODE, GOAL_NODE),
                [TOOLS_NODE, GOAL_NODE],
            )
        else:
            builder.add_edge(MODEL_NODE, GOAL_NODE)

    return builder.compile(
        checkpointer=checkpointer,
        cache=cache,
        store=store,
        interrupt_before=interrupt_before,
        interrupt_after=interrupt_after,
        debug=debug,
        name=name,
        transformers=transformers,
    )


def _make_route(tools_node: str, terminal: str) -> Callable[[dict[str, Any]], str]:
    """Build the conditional-edge router: ``tools`` if tool_calls else terminal."""

    def route(state: dict[str, Any]) -> str:
        last = state["messages"][-1]
        if getattr(last, "tool_calls", None):
            return tools_node
        return terminal

    return route
