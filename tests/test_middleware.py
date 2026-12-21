"""M1 slice-4b contract tests for agent middleware (AGENTS.md Q77-Q79).

Covers the dual-track model: node-track lifecycle hooks (``before_agent`` /
``before_model`` / ``after_model`` / ``after_agent``) run as graph steps in the
right order, and the wrapper track (``wrap_model_call``) nests outside-in with
the first-registered middleware outermost.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Annotated, Any, TypedDict

from freechain.agents import AgentMiddleware, ModelRequest, Runtime, create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, Message, add_messages
from freechain.tools import tool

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
