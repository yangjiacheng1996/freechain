"""Contract tests for ToolSearchMiddleware (M3 P5 tool search / lazy loading)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest

from freechain.agents import ModelRequest, create_agent
from freechain.agents.middleware import (
    BM25ToolRetriever,
    SearchHit,
    ToolSearchMiddleware,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.tools import Tool, ToolException, ToolRuntime, tool


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


@tool
def weather(city: str) -> str:
    """Get the current weather forecast for a city."""
    return f"sunny in {city}"


@tool
def send_email(to: str, subject: str) -> str:
    """Send an email message to a recipient."""
    return f"sent to {to}"


def _names(model: FakeChatModel, index: int) -> list[str]:
    tools = model.calls[index]["kwargs"].get("tools", [])
    return [schema["function"]["name"] for schema in tools]


def test_tool_search_lazy_loading_flow() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "s1", "name": "tool_search", "args": {"query": "weather forecast"}}
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "weather", "args": {"city": "Paris"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(
        model,
        [add, weather, send_email],
        middleware=[ToolSearchMiddleware(max_results=1)],
    )
    result = agent.invoke({"messages": [HumanMessage("what is the weather?")]})
    assert _names(model, 0) == ["tool_search"]
    assert set(_names(model, 1)) == {"weather", "tool_search"}
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages[0].name == "tool_search"
    assert "weather" in str(tool_messages[0].content)
    assert "Get the current weather" in str(tool_messages[0].content)
    assert tool_messages[1].content == "sunny in Paris"
    assert result["tool_search_loaded"] == ["weather"]
    assert result["messages"][-1].content == "done"


def test_tool_search_searchable_and_always_loaded_options() -> None:
    model = FakeChatModel([AIMessage(content="done")])
    agent = create_agent(
        model,
        [add, weather, send_email],
        middleware=[
            ToolSearchMiddleware(
                searchable_tools=["weather", "send_email"],
                always_loaded=["add"],
            )
        ],
    )
    agent.invoke({"messages": [HumanMessage("hi")]})
    assert set(_names(model, 0)) == {"add", "tool_search"}

    model2 = FakeChatModel([AIMessage(content="done")])
    agent2 = create_agent(
        model2,
        [add, weather],
        middleware=[ToolSearchMiddleware(searchable_tools=["weather"])],
    )
    agent2.invoke({"messages": [HumanMessage("hi")]})
    assert set(_names(model2, 0)) == {"add", "tool_search"}

    with pytest.raises(ValueError, match="searchable_tools not found"):
        create_agent(
            FakeChatModel([AIMessage(content="x")]),
            [add],
            middleware=[ToolSearchMiddleware(searchable_tools=["missing"])],
        )
    with pytest.raises(ValueError, match="always_loaded tools not found"):
        create_agent(
            FakeChatModel([AIMessage(content="x")]),
            [add],
            middleware=[ToolSearchMiddleware(always_loaded=["missing"])],
        )
    with pytest.raises(ValueError, match="both searchable and always_loaded"):
        create_agent(
            FakeChatModel([AIMessage(content="x")]),
            [add],
            middleware=[ToolSearchMiddleware(searchable_tools=["add"], always_loaded=["add"])],
        )


def test_tool_search_multiple_searches_accumulate_and_dedupe() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "s1", "name": "tool_search", "args": {"query": "weather"}}],
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "s2", "name": "tool_search", "args": {"query": "email"}}],
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "s3", "name": "tool_search", "args": {"query": "weather"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(
        model,
        [add, weather, send_email],
        middleware=[ToolSearchMiddleware(max_results=1)],
    )
    result = agent.invoke({"messages": [HumanMessage("find tools")]})
    assert result["tool_search_loaded"] == ["weather", "send_email"]
    assert set(_names(model, 1)) == {"weather", "tool_search"}
    assert set(_names(model, 2)) == {"weather", "send_email", "tool_search"}
    assert set(_names(model, 3)) == {"weather", "send_email", "tool_search"}


def test_tool_search_no_matches_and_catalog_empty() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "s1", "name": "tool_search", "args": {"query": "zzzqqq"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, [add, weather], middleware=[ToolSearchMiddleware()])
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert "No matching tools found" in str(tool_message.content)
    assert result["tool_search_loaded"] == []

    mw = ToolSearchMiddleware()
    with pytest.raises(ToolException, match="no searchable tools"):
        mw.tools[0].invoke({"query": "x"}, runtime=ToolRuntime(tool_call_id="c1"))


def test_bm25_retriever_ranking_and_validation() -> None:
    retriever = BM25ToolRetriever(k=2)
    hits = retriever.retrieve("weather forecast city", [add, weather, send_email], ToolRuntime())
    assert [hit.tool.name for hit in hits] == ["weather"]
    assert hits[0].score is not None and hits[0].score > 0

    exact = retriever.retrieve("add", [add, weather, send_email], ToolRuntime())
    assert exact[0].tool.name == "add"

    assert retriever.retrieve("nothing matches", [add], ToolRuntime()) == []
    assert BM25ToolRetriever(k=5).retrieve("anything", [], ToolRuntime()) == []
    with pytest.raises(ValueError):
        BM25ToolRetriever(k=0)


def test_tool_search_custom_retriever_and_validation() -> None:
    seen: list[str] = []

    class CustomRetriever:
        def retrieve(
            self, query: str, tools: Sequence[Tool], runtime: ToolRuntime
        ) -> list[SearchHit]:
            del runtime
            seen.append(query)
            return [SearchHit(tools[-1], 1.0)]

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "s1", "name": "tool_search", "args": {"query": "custom"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(
        model,
        [add, weather],
        middleware=[ToolSearchMiddleware(CustomRetriever(), max_results=1)],
    )
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert seen == ["custom"]
    assert result["tool_search_loaded"] == ["weather"]

    with pytest.raises(TypeError):
        ToolSearchMiddleware(object())  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ToolSearchMiddleware(max_results=0)


def test_tool_search_custom_tool_name_and_wrap_request() -> None:
    model = FakeChatModel([AIMessage(content="done")])
    agent = create_agent(
        model,
        [add, weather],
        middleware=[ToolSearchMiddleware(search_tool_name="find_tools")],
    )
    agent.invoke({"messages": [HumanMessage("hi")]})
    assert _names(model, 0) == ["find_tools"]
    assert model.calls[0]["kwargs"]["tools"][0]["function"]["description"].startswith(
        "Search the tool catalog"
    )


def test_tool_search_empty_middleware_direct_request() -> None:
    mw = ToolSearchMiddleware()
    request = ModelRequest(messages=[HumanMessage("hi")], state={}, tools=[add])
    captured: list[ModelRequest] = []

    def handler(req: ModelRequest) -> AIMessage:
        captured.append(req)
        return AIMessage(content="ok")

    mw.wrap_model_call(request, handler)
    assert captured[0].tools == [add]


def test_tool_search_custom_state_schema_and_node_cost() -> None:
    from typing import TypedDict

    class CustomState(TypedDict):
        messages: Any
        note: str

    model = FakeChatModel([AIMessage(content="done")])
    baseline = {n.id for n in create_agent(model).get_graph().nodes}
    agent = create_agent(
        model,
        [add],
        middleware=[ToolSearchMiddleware()],
        state_schema=CustomState,
    )
    nodes = {n.id for n in agent.get_graph().nodes}
    assert nodes - baseline == {"tools"}
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert result["messages"][-1].content == "done"


def test_tool_search_preserves_always_loaded_after_loading() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "s1", "name": "tool_search", "args": {"query": "weather"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(
        model,
        [add, weather],
        middleware=[ToolSearchMiddleware(always_loaded=["add"], max_results=1)],
    )
    agent.invoke({"messages": [HumanMessage("hi")]})
    assert _names(model, 0) == ["add", "tool_search"]
    assert set(_names(model, 1)) == {"add", "weather", "tool_search"}
