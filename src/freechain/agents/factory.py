"""``create_agent`` — the freechain agent factory (AGENTS.md Q74-Q77).

``create_agent`` assembles a ReAct agent on top of a freegraph ``StateGraph``
and returns the compiled graph.  The default topology is::

    START -> model -> (tool_calls?) -> tools -> model -> ... -> END

With middleware present, the node-track hooks become explicit graph steps::

    START -> before_agent -> before_model -> model -> after_model
              -> (tool_calls? -> tools -> before_model | after_agent) -> END

The ``model`` node calls the chat model and appends the ``AIMessage``; the
``tools`` node is the freechain tool-protocol node.  ``wrap_model_call``
middleware wraps the model invocation (first registered = outermost).

This M1 slice provides the core loop, the middleware dual-track (node track +
``wrap_model_call``), and the Q75 passthrough parameters that map onto
``StateGraph.compile``.  The mandatory Goal plugin (Q71-Q73) and
``wrap_tool_call`` wiring land in the next slices.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from freegraph.contracts import Checkpointer, CompiledGraph, Store
from freegraph.graph import END, START, StateGraph

from freechain.chat_models import BaseChatModel
from freechain.messages import AIMessage, BaseMessage, SystemMessage
from freechain.tools import Tool
from freechain.tools.node import make_tool_node

from .goal import DefaultGoalReviewer, GoalReviewer, make_goal_node
from .middleware import AgentMiddleware, ModelRequest, Runtime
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


def _merge_updates(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    """Combine two state updates: concatenate lists, otherwise last-write-wins.

    The result is a single update dict; freegraph then applies each key's
    reducer (e.g. ``add_messages``) when merging into the state.
    """
    merged = dict(base)
    for key, value in extra.items():
        if key in merged and isinstance(merged[key], list) and isinstance(value, list):
            merged[key] = [*merged[key], *value]
        else:
            merged[key] = value
    return merged


def _apply_lifecycle(
    middleware: Sequence[AgentMiddleware],
    hook_name: str,
    state: dict[str, Any],
    runtime: Runtime,
    *,
    reverse: bool,
) -> dict[str, Any]:
    """Run one lifecycle hook across middleware, merging their updates.

    ``before_*`` hooks run in registration order; ``after_*`` in reverse
    registration order (Q79).
    """
    update: dict[str, Any] = {}
    items = reversed(middleware) if reverse else middleware
    for mw in items:
        hook = getattr(mw, hook_name)
        result = hook(state, runtime)
        if result:
            update = _merge_updates(update, result)
    return update


def _wrap_one(
    mw: AgentMiddleware,
    handler: Callable[[ModelRequest], AIMessage],
) -> Callable[[ModelRequest], AIMessage]:
    def wrapped(request: ModelRequest) -> AIMessage:
        return mw.wrap_model_call(request, handler)

    return wrapped


def _build_model_handler(
    middleware: Sequence[AgentMiddleware],
    base_handler: Callable[[ModelRequest], AIMessage],
) -> Callable[[ModelRequest], AIMessage]:
    """Nest ``wrap_model_call`` middleware; first registered = outermost."""
    handler = base_handler
    for mw in reversed(middleware):
        handler = _wrap_one(mw, handler)
    return handler


def create_agent(
    model: BaseChatModel,
    tools: Sequence[Tool] | None = None,
    *,
    system_prompt: str | SystemMessage | None = None,
    middleware: Sequence[AgentMiddleware] = (),
    goal_reviewer: GoalReviewer | None = None,
    objective: str | None = None,
    max_rounds: int = 8,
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
        model: the chat model driving the loop (a freechain
            :class:`~freechain.chat_models.BaseChatModel`; string identifiers
            require ``init_chat_model``, planned for M2).
        tools: tools available to the agent.  ``None`` / empty yields a
            model-only agent (no tool-calling loop).
        system_prompt: ``str`` or :class:`SystemMessage` prepended to the
            message list on every model call (not stored in state).
        middleware: middleware instances (Q77).  Node-track lifecycle hooks
            become graph steps; ``wrap_model_call`` wraps model calls.
        goal_reviewer: the Goal plugin reviewer (Q71-Q73).  Defaults to the
            conservative :class:`~freechain.agents.goal.DefaultGoalReviewer`.
        objective: the goal objective; defaults to the first user message.
        max_rounds: guardrail bounding continuation rounds in one run (Q71).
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
        The compiled freegraph graph, ready to ``invoke`` / ``stream``.
    """
    if not isinstance(model, BaseChatModel):
        raise TypeError(
            "create_agent 'model' must be a freechain BaseChatModel instance; "
            "string model identifiers need init_chat_model (planned for M2)"
        )

    tool_list = list(tools) if tools else []
    middleware_list = list(middleware)
    active_model = model.bind_tools(tool_list) if tool_list else model

    system_message: SystemMessage | None
    if system_prompt is None:
        system_message = None
    elif isinstance(system_prompt, SystemMessage):
        system_message = system_prompt
    else:
        system_message = SystemMessage(system_prompt)

    schema = state_schema if state_schema is not None else AgentState
    builder = StateGraph(schema, context_schema)

    runtime = Runtime()

    def base_model_handler(request: ModelRequest) -> AIMessage:
        return active_model.invoke(request.messages)

    model_handler = _build_model_handler(middleware_list, base_model_handler)

    def model_node(state: dict[str, Any]) -> dict[str, Any]:
        messages: list[BaseMessage] = list(state["messages"])
        if system_message is not None:
            messages = [system_message, *messages]
        request = ModelRequest(messages=messages, state=state, runtime=runtime)
        response = model_handler(request)
        return {"messages": [response]}

    builder.add_node(MODEL_NODE, model_node)

    has_tools = bool(tool_list)
    has_middleware = bool(middleware_list)

    if has_tools:
        builder.add_node(TOOLS_NODE, make_tool_node(tool_list))

    # The Goal plugin is mandatory (Q71): it reviews at the idle boundary (when
    # the model tries to finish) and routes via Command — continue loops back,
    # done/blocked/paused/wait finish.
    builder.add_node(
        GOAL_NODE,
        make_goal_node(
            goal_reviewer if goal_reviewer is not None else DefaultGoalReviewer(),
            objective=objective,
            max_rounds=max_rounds,
            loop_target=BEFORE_MODEL_NODE if has_middleware else MODEL_NODE,
            finish_target=AFTER_AGENT_NODE if has_middleware else END,
        ),
    )

    if has_middleware:
        builder.add_node(
            BEFORE_AGENT_NODE,
            lambda state: _apply_lifecycle(
                middleware_list, "before_agent", state, runtime, reverse=False
            ),
        )
        builder.add_node(
            BEFORE_MODEL_NODE,
            lambda state: _apply_lifecycle(
                middleware_list, "before_model", state, runtime, reverse=False
            ),
        )
        builder.add_node(
            AFTER_MODEL_NODE,
            lambda state: _apply_lifecycle(
                middleware_list, "after_model", state, runtime, reverse=True
            ),
        )
        builder.add_node(
            AFTER_AGENT_NODE,
            lambda state: _apply_lifecycle(
                middleware_list, "after_agent", state, runtime, reverse=True
            ),
        )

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
            builder.add_edge(TOOLS_NODE, BEFORE_MODEL_NODE)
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
            builder.add_edge(TOOLS_NODE, MODEL_NODE)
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
