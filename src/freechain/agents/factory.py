"""``create_agent`` — the freechain agent factory (AGENTS.md Q74-Q76).

``create_agent`` assembles a ReAct agent on top of a freegraph ``StateGraph``
and returns the compiled graph.  The default topology is::

    START -> model -> (tool_calls?) -> tools -> model -> ... -> END

The ``model`` node calls the chat model and appends the ``AIMessage``; the
``tools`` node is the freechain tool-protocol node (dispatch / validate /
backfill ``ToolMessage``).  A conditional edge routes to ``tools`` when the
latest ``AIMessage`` carries ``tool_calls`` and to ``END`` otherwise.

This M1 slice provides the core loop plus the Q75 passthrough parameters that
map directly onto ``StateGraph.compile`` (checkpointer / store / interrupts /
debug / name / cache / transformers).  Middleware (Q77) and the mandatory Goal
plugin (Q71-Q73) are layered on in the following slices.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from freegraph.contracts import Checkpointer, CompiledGraph, Store
from freegraph.graph import END, START, StateGraph

from freechain.chat_models import BaseChatModel
from freechain.messages import SystemMessage
from freechain.tools import Tool
from freechain.tools.node import make_tool_node

from .state import AgentState

__all__ = ["create_agent"]

#: Node name of the model step in the default topology.
MODEL_NODE = "model"
#: Node name of the tool-protocol step in the default topology.
TOOLS_NODE = "tools"


def create_agent(
    model: BaseChatModel,
    tools: Sequence[Tool] | None = None,
    *,
    system_prompt: str | SystemMessage | None = None,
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
        model: the chat model that drives the loop.  A freechain
            :class:`~freechain.chat_models.BaseChatModel` instance; string
            model identifiers require ``init_chat_model`` (M2).
        tools: tools available to the agent.  ``None`` / empty yields a
            model-only agent (no tool-calling loop).
        system_prompt: ``str`` or :class:`SystemMessage` prepended to the
            message list on every model call (not stored in state).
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

    def model_node(state: dict[str, Any]) -> dict[str, Any]:
        messages: list[Any] = list(state["messages"])
        if system_message is not None:
            messages = [system_message, *messages]
        response = active_model.invoke(messages)
        return {"messages": [response]}

    builder.add_node(MODEL_NODE, model_node)

    if tool_list:
        builder.add_node(TOOLS_NODE, make_tool_node(tool_list))

        def route_after_model(state: dict[str, Any]) -> str:
            last = state["messages"][-1]
            if getattr(last, "tool_calls", None):
                return TOOLS_NODE
            return END

        builder.add_edge(START, MODEL_NODE)
        builder.add_conditional_edges(MODEL_NODE, route_after_model, [TOOLS_NODE, END])
        builder.add_edge(TOOLS_NODE, MODEL_NODE)
    else:
        builder.add_edge(START, MODEL_NODE)
        builder.add_edge(MODEL_NODE, END)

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
