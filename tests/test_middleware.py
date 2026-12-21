"""M1 slice-4b contract tests for agent middleware (AGENTS.md Q77-Q79).

Covers the dual-track model: node-track lifecycle hooks (``before_agent`` /
``before_model`` / ``after_model`` / ``after_agent``) run as graph steps in the
right order, and the wrapper track (``wrap_model_call``) nests outside-in with
the first-registered middleware outermost.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Annotated, Any, TypedDict

import anyio
import pytest
from freegraph.contracts import Command

from freechain.agents import AgentMiddleware, ModelRequest, Runtime, create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import (
    AIMessage,
    HumanMessage,
    Message,
    SystemMessage,
    ToolMessage,
    add_messages,
)
from freechain.tools import Tool, ToolCallRequest, tool

StateUpdate = dict[str, Any] | None


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


def _model_only(*contents: str) -> FakeChatModel:
    return FakeChatModel([AIMessage(content=c) for c in contents])


def test_node_track_hooks_fire_in_order() -> None:
    events: list[str] = []

    class Recorder(AgentMiddleware):
        def before_agent(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("before_agent")
            return None

        def before_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("before_model")
            return None

        def after_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("after_model")
            return None

        def after_agent(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("after_agent")
            return None

    agent = create_agent(_model_only("done"), middleware=[Recorder()])
    agent.invoke({"messages": [HumanMessage("hi")]})
    assert events == ["before_agent", "before_model", "after_model", "after_agent"]


def test_wrap_model_call_wraps_the_model_call() -> None:
    events: list[str] = []

    class Wrapper(AgentMiddleware):
        def wrap_model_call(
            self,
            request: ModelRequest,
            handler: Callable[[ModelRequest], AIMessage],
        ) -> AIMessage:
            events.append("wrap_in")
            response = handler(request)
            events.append("wrap_out")
            return response

    agent = create_agent(_model_only("done"), middleware=[Wrapper()])
    agent.invoke({"messages": [HumanMessage("hi")]})
    assert events == ["wrap_in", "wrap_out"]


def test_multiple_middleware_ordering() -> None:
    events: list[str] = []

    class A(AgentMiddleware):
        def before_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("A.before_model")
            return None

        def after_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("A.after_model")
            return None

        def wrap_model_call(
            self,
            request: ModelRequest,
            handler: Callable[[ModelRequest], AIMessage],
        ) -> AIMessage:
            events.append("A.wrap_in")
            response = handler(request)
            events.append("A.wrap_out")
            return response

    class B(AgentMiddleware):
        def before_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("B.before_model")
            return None

        def after_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("B.after_model")
            return None

        def wrap_model_call(
            self,
            request: ModelRequest,
            handler: Callable[[ModelRequest], AIMessage],
        ) -> AIMessage:
            events.append("B.wrap_in")
            response = handler(request)
            events.append("B.wrap_out")
            return response

    agent = create_agent(_model_only("done"), middleware=[A(), B()])
    agent.invoke({"messages": [HumanMessage("hi")]})
    assert events == [
        "A.before_model",  # before_* run in registration order
        "B.before_model",
        "A.wrap_in",  # first registered = outermost
        "B.wrap_in",
        "B.wrap_out",
        "A.wrap_out",
        "B.after_model",  # after_* run in reverse registration order
        "A.after_model",
    ]


def test_empty_middleware_matches_no_middleware() -> None:
    model = _model_only("plain")
    agent = create_agent(model, middleware=[])
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert result["messages"][-1].content == "plain"
    assert "tools" not in model.calls[0]["kwargs"]


def test_wrap_model_call_can_modify_response() -> None:
    class Upper(AgentMiddleware):
        def wrap_model_call(
            self,
            request: ModelRequest,
            handler: Callable[[ModelRequest], AIMessage],
        ) -> AIMessage:
            response = handler(request)
            content = response.content
            assert isinstance(content, str)
            return AIMessage(content=content.upper())

    agent = create_agent(_model_only("hello"), middleware=[Upper()])
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert result["messages"][-1].content == "HELLO"


def test_wrap_model_call_can_retry() -> None:
    class Retry(AgentMiddleware):
        def wrap_model_call(
            self,
            request: ModelRequest,
            handler: Callable[[ModelRequest], AIMessage],
        ) -> AIMessage:
            try:
                return handler(request)
            except ValueError:
                return handler(request)  # retry once

    model = FakeChatModel([ValueError("transient"), AIMessage(content="recovered")])
    agent = create_agent(model, middleware=[Retry()])
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert result["messages"][-1].content == "recovered"
    assert len(model.calls) == 2


def test_before_model_state_update_is_applied() -> None:
    class Injector(AgentMiddleware):
        def before_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            return {"messages": [HumanMessage("injected")]}

    agent = create_agent(_model_only("resp"), middleware=[Injector()])
    result = agent.invoke({"messages": [HumanMessage("orig")]})
    contents = [m.content for m in result["messages"]]
    assert "injected" in contents
    assert contents[-1] == "resp"


def test_middleware_state_update_custom_schema() -> None:
    class TestState(TypedDict):
        messages: Annotated[list[Message], add_messages]
        note: str

    class NoteTaker(AgentMiddleware):
        def after_agent(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            return {"note": "finished"}

    agent = create_agent(_model_only("done"), middleware=[NoteTaker()], state_schema=TestState)
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert result["note"] == "finished"


def test_middleware_works_with_tool_loop() -> None:
    events: list[str] = []

    class Recorder(AgentMiddleware):
        def before_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("before_model")
            return None

        def after_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("after_model")
            return None

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}],
            ),
            AIMessage(content="sum is 3"),
        ]
    )
    agent = create_agent(model, [add], middleware=[Recorder()])
    result = agent.invoke({"messages": [HumanMessage("1+2")]})
    assert events == ["before_model", "after_model", "before_model", "after_model"]
    tool_msgs = [m for m in result["messages"] if m.type == "tool"]
    assert tool_msgs[0].content == "3"
    assert result["messages"][-1].content == "sum is 3"


# ---------------------------------------------------------------------------
# P0 hardening: wrap_tool_call, tools/state_schema/dynamic_prompt, async hooks
# ---------------------------------------------------------------------------


def test_wrap_tool_call_modifies_args() -> None:
    seen: list[str] = []

    class ArgMW(AgentMiddleware):
        def wrap_tool_call(
            self,
            request: ToolCallRequest,
            handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
        ) -> ToolMessage | Command[Any]:
            seen.append(str(request.tool_call["name"]))
            request.tool_call = {**request.tool_call, "args": {"a": 10, "b": 20}}
            return handler(request)

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}],
            ),
            AIMessage(content="sum 30"),
        ]
    )
    agent = create_agent(model, [add], middleware=[ArgMW()])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_msg = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_msg.content == "30"
    assert seen == ["add"]


def test_wrap_tool_call_nests_first_registered_outermost() -> None:
    events: list[str] = []

    class A(AgentMiddleware):
        def wrap_tool_call(
            self,
            request: ToolCallRequest,
            handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
        ) -> ToolMessage | Command[Any]:
            events.append("A.in")
            result = handler(request)
            events.append("A.out")
            return result

    class B(AgentMiddleware):
        def wrap_tool_call(
            self,
            request: ToolCallRequest,
            handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
        ) -> ToolMessage | Command[Any]:
            events.append("B.in")
            result = handler(request)
            events.append("B.out")
            return result

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, [add], middleware=[A(), B()])
    agent.invoke({"messages": [HumanMessage("go")]})
    assert events == ["A.in", "B.in", "B.out", "A.out"]


def test_wrap_tool_call_can_short_circuit() -> None:
    class ShortCircuit(AgentMiddleware):
        def wrap_tool_call(
            self,
            request: ToolCallRequest,
            handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
        ) -> ToolMessage | Command[Any]:
            return ToolMessage(content="cached", tool_call_id=str(request.tool_call["id"]))

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, [add], middleware=[ShortCircuit()])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_msg = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_msg.content == "cached"


def test_middleware_injects_and_filters_tools() -> None:
    @tool
    def injected_tool() -> str:
        """Injected tool."""
        return "inj"

    @tool
    def dropped_tool() -> str:
        """Dropped tool."""
        return "drop"

    class CapsMW(AgentMiddleware):
        tools: tuple[Tool, ...] = (injected_tool,)

        def filter_tools(self, tools: Sequence[Tool]) -> Sequence[Tool]:
            return [t for t in tools if t.name != "dropped_tool"]

    model = FakeChatModel([AIMessage(content="done")])
    agent = create_agent(model, [dropped_tool], middleware=[CapsMW()])
    agent.invoke({"messages": [HumanMessage("go")]})
    bound = model.calls[0]["kwargs"]["tools"]
    assert [t["function"]["name"] for t in bound] == ["injected_tool"]


def test_middleware_state_schema_fields_merged() -> None:
    class NoteSchema(TypedDict):
        note: str

    class NoteMW(AgentMiddleware):
        state_schema = NoteSchema

        def after_agent(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            return {"note": "ok"}

    agent = create_agent(_model_only("done"), middleware=[NoteMW()])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    assert result["note"] == "ok"


def test_middleware_state_schema_conflict_raises() -> None:
    class BaseSchema(TypedDict):
        messages: Annotated[list[Message], add_messages]
        conflicting: int

    class ConflictSchema(TypedDict):
        conflicting: str

    class ConflictMW(AgentMiddleware):
        state_schema = ConflictSchema

    with pytest.raises(ValueError):
        create_agent(
            _model_only("x"),
            middleware=[ConflictMW()],
            state_schema=BaseSchema,
        )


def test_dynamic_prompt_prepended_after_static_prompt() -> None:
    class DynMW(AgentMiddleware):
        def dynamic_prompt(
            self, state: Mapping[str, Any], runtime: Runtime
        ) -> str | SystemMessage | None:
            return "DYN"

    model = FakeChatModel([AIMessage(content="x")])
    agent = create_agent(model, system_prompt="STATIC", middleware=[DynMW()])
    agent.invoke({"messages": [HumanMessage("hi")]})
    messages = model.calls[0]["messages"]
    assert [m.content for m in messages[:3]] == ["STATIC", "DYN", "hi"]


def test_middleware_receives_runtime_context() -> None:
    seen: list[Any] = []

    class CtxMW(AgentMiddleware):
        def before_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            seen.append(runtime.context)
            return None

    agent = create_agent(_model_only("ok"), middleware=[CtxMW()])
    agent.invoke({"messages": [HumanMessage("go")]}, context={"session": 1})
    assert seen == [{"session": 1}]


def test_async_middleware_hooks_used_in_async_agent() -> None:
    events: list[str] = []

    class AsyncMW(AgentMiddleware):
        async def abefore_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("abefore")
            return None

        async def aafter_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            events.append("aafter")
            return None

        async def awrap_model_call(
            self,
            request: ModelRequest,
            handler: Callable[[ModelRequest], Awaitable[AIMessage]],
        ) -> AIMessage:
            events.append("awrap_in")
            response = await handler(request)
            events.append("awrap_out")
            return response

    agent = create_agent(_model_only("hi"), middleware=[AsyncMW()])

    async def run() -> dict[str, Any]:
        return await agent.ainvoke({"messages": [HumanMessage("go")]})

    result = anyio.run(run)
    assert events == ["abefore", "awrap_in", "awrap_out", "aafter"]
    assert result["messages"][-1].content == "hi"


def test_async_wrap_tool_call_used_in_async_agent() -> None:
    events: list[str] = []

    @tool
    async def adouble(x: int) -> int:
        """Double."""
        return x * 2

    class AsyncToolMW(AgentMiddleware):
        async def awrap_tool_call(
            self,
            request: ToolCallRequest,
            handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
        ) -> ToolMessage | Command[Any]:
            events.append("awrap_tool")
            return await handler(request)

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "adouble", "args": {"x": 5}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, [adouble], middleware=[AsyncToolMW()])

    async def run() -> dict[str, Any]:
        return await agent.ainvoke({"messages": [HumanMessage("go")]})

    result = anyio.run(run)
    assert events == ["awrap_tool"]
    tool_msg = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_msg.content == "10"


def test_sync_wrap_requires_async_counterpart_for_async_agent() -> None:
    @tool
    async def adouble(x: int) -> int:
        """Double."""
        return x * 2

    class SyncWrapMW(AgentMiddleware):
        def wrap_tool_call(
            self,
            request: ToolCallRequest,
            handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
        ) -> ToolMessage | Command[Any]:
            return handler(request)

    with pytest.raises(ValueError):
        create_agent(_model_only("x"), [adouble], middleware=[SyncWrapMW()])


def test_middleware_exception_propagates() -> None:
    class BoomMW(AgentMiddleware):
        def before_model(self, state: Mapping[str, Any], runtime: Runtime) -> StateUpdate:
            raise RuntimeError("boom")

    agent = create_agent(_model_only("x"), middleware=[BoomMW()])
    with pytest.raises(RuntimeError, match="boom"):
        agent.invoke({"messages": [HumanMessage("go")]})
