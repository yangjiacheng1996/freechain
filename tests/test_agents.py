"""M1 slice-4a contract tests for ``create_agent`` and the ReAct loop.

These pin the Q6 acceptance scenario offline: user input -> model returns
``tool_calls`` -> tool executes -> ``ToolMessage`` backfill -> model final
answer, all on a freegraph compiled graph with a fake model.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Annotated, Any, TypedDict

import anyio
import pytest
from freegraph.contracts import Command
from freegraph.graph import END

from freechain.agents import AgentMiddleware, AgentState, Runtime, create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import (
    AIMessage,
    HumanMessage,
    Message,
    SystemMessage,
    ToolMessage,
    add_messages,
)
from freechain.tools import (
    InjectedContext,
    InjectedState,
    InjectedToolCallId,
    ToolRuntime,
    tool,
)


@tool
def multiply(a: int, b: int) -> int:
    """Multiply two integers."""
    return a * b


@tool
def boom() -> str:
    """Always fails."""
    raise ValueError("tool exploded")


def _tool_calling_model(*final: str) -> FakeChatModel:
    """A fake model that requests ``multiply(6, 7)`` once, then returns finals."""
    return FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "call_1", "name": "multiply", "args": {"a": 6, "b": 7}}],
            ),
            *[AIMessage(content=text) for text in final],
        ]
    )


def test_full_react_loop() -> None:
    model = _tool_calling_model("The result is 42.")
    agent = create_agent(model, [multiply])
    result = agent.invoke({"messages": [HumanMessage("What is 6 * 7?")]})

    messages = result["messages"]
    assert isinstance(messages[0], HumanMessage)
    assert isinstance(messages[1], AIMessage) and messages[1].tool_calls
    assert isinstance(messages[2], ToolMessage)
    assert messages[2].content == "42"
    assert messages[2].tool_call_id == "call_1"
    assert messages[2].status == "success"
    assert isinstance(messages[3], AIMessage)
    assert messages[3].content == "The result is 42."
    assert not messages[3].tool_calls


def test_system_prompt_is_prepended_to_model_calls() -> None:
    model = _tool_calling_model("done")
    agent = create_agent(model, [multiply], system_prompt="You are helpful.")
    agent.invoke({"messages": [HumanMessage("go")]})

    # every model call receives the system message first
    for call in model.calls:
        first = call["messages"][0]
        assert isinstance(first, SystemMessage)
        assert first.content == "You are helpful."


def test_system_message_instance_accepted() -> None:
    model = _tool_calling_model("done")
    agent = create_agent(model, [multiply], system_prompt=SystemMessage("custom"))
    agent.invoke({"messages": [HumanMessage("go")]})
    assert isinstance(model.calls[0]["messages"][0], SystemMessage)
    assert model.calls[0]["messages"][0].content == "custom"


def test_no_system_prompt_means_no_system_message() -> None:
    model = _tool_calling_model("done")
    agent = create_agent(model, [multiply])
    agent.invoke({"messages": [HumanMessage("go")]})
    assert all(not isinstance(call["messages"][0], SystemMessage) for call in model.calls)


def test_tools_are_bound_to_the_model() -> None:
    model = _tool_calling_model("done")
    agent = create_agent(model, [multiply])
    agent.invoke({"messages": [HumanMessage("go")]})
    kwargs = model.calls[0]["kwargs"]
    assert "tools" in kwargs
    assert kwargs["tools"][0]["function"]["name"] == "multiply"


def test_model_only_agent_without_tools() -> None:
    model = FakeChatModel([AIMessage(content="just answering")])
    agent = create_agent(model)
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    messages = result["messages"]
    assert len(messages) == 2
    assert isinstance(messages[1], AIMessage)
    assert messages[1].content == "just answering"
    # no tools bound -> no 'tools' kwarg forwarded
    assert "tools" not in model.calls[0]["kwargs"]


def test_empty_tools_list_is_model_only() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    agent = create_agent(model, [])
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert len(result["messages"]) == 2


def test_string_model_is_rejected() -> None:
    with pytest.raises(TypeError, match="BaseChatModel"):
        create_agent("openai:gpt-4o")  # type: ignore[arg-type]


def test_tool_error_becomes_error_toolmessage_and_loop_continues() -> None:
    model = FakeChatModel(
        [
            AIMessage(content="", tool_calls=[{"id": "c1", "name": "boom", "args": {}}]),
            AIMessage(content="recovered"),
        ]
    )
    agent = create_agent(model, [boom])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    messages = result["messages"]
    tool_msg = next(m for m in messages if isinstance(m, ToolMessage))
    assert tool_msg.status == "error"
    assert "tool exploded" in tool_msg.content
    # the loop continued to a final answer
    assert messages[-1].content == "recovered"


def test_multiple_tool_calls_in_one_message() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "c1", "name": "multiply", "args": {"a": 2, "b": 3}},
                    {"id": "c2", "name": "multiply", "args": {"a": 4, "b": 5}},
                ],
            ),
            AIMessage(content="both done"),
        ]
    )
    agent = create_agent(model, [multiply])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_msgs = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [m.content for m in tool_msgs] == ["6", "20"]
    assert [m.tool_call_id for m in tool_msgs] == ["c1", "c2"]


def test_explicit_default_state_schema_works() -> None:
    model = _tool_calling_model("done")
    agent = create_agent(model, [multiply], state_schema=AgentState)
    result = agent.invoke({"messages": [HumanMessage("go")]})
    assert isinstance(result["messages"][-1], AIMessage)


def test_custom_state_schema_with_messages_reducer() -> None:
    class CustomState(TypedDict):
        messages: Annotated[list[Message], add_messages]

    model = _tool_calling_model("done")
    agent = create_agent(model, [multiply], state_schema=CustomState)
    result = agent.invoke({"messages": [HumanMessage("go")]})
    assert isinstance(result["messages"][-1], AIMessage)


def test_create_agent_returns_compiled_graph() -> None:
    model = FakeChatModel([AIMessage(content="x")])
    agent = create_agent(model)
    # compiled freegraph graphs expose invoke / stream
    assert hasattr(agent, "invoke")
    assert hasattr(agent, "stream")


def test_agent_is_streamable() -> None:
    model = FakeChatModel([AIMessage(content="streamed answer")])
    agent = create_agent(model)
    chunks = list(agent.stream({"messages": [HumanMessage("hi")]}))
    # freegraph emits stream events for the graph execution
    assert chunks


# ---------------------------------------------------------------------------
# P0 hardening: return_direct, Command.goto, strict, async tools, injection
# ---------------------------------------------------------------------------


def test_return_direct_tool_stops_loop() -> None:
    @tool(return_direct=True)
    def final_tool() -> str:
        """Return final answer."""
        return "FINAL"

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "final_tool", "args": {}}],
            ),
            AIMessage(content="SHOULD NOT RUN"),
        ]
    )
    agent = create_agent(model, [final_tool])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    assert len(model.calls) == 1
    assert result["messages"][-1].content == "FINAL"
    assert not any(
        isinstance(m, AIMessage) and m.content == "SHOULD NOT RUN" for m in result["messages"]
    )


def test_tool_command_goto_routes_directly() -> None:
    @tool
    def jumper() -> Command[Any]:
        """Jump to END."""
        return Command(
            goto=END,
            update={"messages": [ToolMessage(content="bye", tool_call_id="c1")]},
        )

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "jumper", "args": {}}],
            ),
            AIMessage(content="SHOULD NOT RUN"),
        ]
    )
    agent = create_agent(model, [jumper])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    assert len(model.calls) == 1
    assert result["messages"][-1].content == "bye"


def test_strict_tool_errors_propagates() -> None:
    @tool
    def boom() -> str:
        """Boom."""
        raise ValueError("bad tool")

    model = FakeChatModel(
        [AIMessage(content="", tool_calls=[{"id": "c1", "name": "boom", "args": {}}])]
    )
    agent = create_agent(model, [boom], strict_tool_errors=True)
    with pytest.raises(ValueError, match="bad tool"):
        agent.invoke({"messages": [HumanMessage("go")]})


def test_async_tool_runs_through_async_agent() -> None:
    @tool
    async def double(x: int) -> int:
        """Double."""
        return x * 2

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "double", "args": {"x": 5}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, [double])

    async def run() -> dict[str, Any]:
        return await agent.ainvoke({"messages": [HumanMessage("go")]})

    result = anyio.run(run)
    tool_msg = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_msg.content == "10"
    assert result["messages"][-1].content == "done"


def test_async_agent_with_sync_middleware_hooks() -> None:
    events: list[str] = []

    class SyncRecorder(AgentMiddleware):
        def before_model(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
            events.append("before_model")
            return None

    @tool
    async def adouble(x: int) -> int:
        """Double."""
        return x * 2

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "adouble", "args": {"x": 2}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, [adouble], middleware=[SyncRecorder()])

    async def run() -> dict[str, Any]:
        return await agent.ainvoke({"messages": [HumanMessage("go")]})

    result = anyio.run(run)
    assert len(events) == 2
    assert result["messages"][-1].content == "done"


def test_agent_injects_context_and_tool_runtime() -> None:
    @tool
    def info(
        x: int,
        runtime: ToolRuntime,
        tool_call_id: Annotated[str, InjectedToolCallId],
        state: Annotated[Any, InjectedState],
        context: Annotated[Any, InjectedContext],
    ) -> str:
        """Collect injected values."""
        return json.dumps(
            {
                "x": x,
                "tid": tool_call_id,
                "ctx": context,
                "rt_ctx": runtime.context,
                "nmsg": len(state["messages"]),
            }
        )

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "call9", "name": "info", "args": {"x": 7}}],
            ),
            AIMessage(content="ok"),
        ]
    )
    agent = create_agent(model, [info])
    result = agent.invoke(
        {"messages": [HumanMessage("go")]},
        context={"user": "alice"},
    )
    tool_msg = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert isinstance(tool_msg.content, str)
    payload = json.loads(tool_msg.content)
    assert payload["x"] == 7
    assert payload["tid"] == "call9"
    assert payload["ctx"] == {"user": "alice"}
    assert payload["rt_ctx"] == {"user": "alice"}
    assert payload["nmsg"] == 2


# ---------------------------------------------------------------------------
# P2 hardening: async execution path (ainvoke / astream)
# ---------------------------------------------------------------------------


def test_async_agent_astream_emits_events() -> None:
    @tool
    async def double(x: int) -> int:
        """Double."""
        return x * 2

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "double", "args": {"x": 5}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, [double])

    async def run() -> list[Any]:
        return [event async for event in agent.astream({"messages": [HumanMessage("go")]})]

    events = anyio.run(run)
    assert events
    assert any(isinstance(e, dict) for e in events)


def test_agent_input_normalizes_message_like_dicts() -> None:
    """Q42: role/content dicts at the agent entry normalize to messages."""
    model = FakeChatModel([AIMessage(content="ok")])
    agent = create_agent(model)
    result = agent.invoke({"messages": [{"role": "user", "content": "hi"}]})
    assert result["messages"][0].content == "hi"
    assert result["messages"][-1].content == "ok"


def test_agent_input_normalizes_tuples_and_passes_objects() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    agent = create_agent(model)
    result = agent.invoke({"messages": [("user", "hi")]})
    assert result["messages"][-1].content == "ok"
    model2 = FakeChatModel([AIMessage(content="ok2")])
    agent2 = create_agent(model2)
    result2 = agent2.invoke({"messages": [HumanMessage("hi")]})
    assert result2["messages"][-1].content == "ok2"


def test_agent_astream_normalizes_dict_input() -> None:
    import anyio

    model = FakeChatModel([AIMessage(content="ok")])
    agent = create_agent(model)

    async def run() -> list[Any]:
        chunks: list[Any] = []
        async for chunk in agent.astream(
            {"messages": [{"role": "user", "content": "hi"}]}, stream_mode="values"
        ):
            chunks.append(chunk)
        return chunks

    chunks = anyio.run(run)
    assert chunks
    assert chunks[-1]["payload"]["messages"][-1].content == "ok"
