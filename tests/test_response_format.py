"""M2 slice-4 contract tests: ``create_agent(response_format=...)`` (Q70/Q75).

Covers both structured-output strategies in the agent loop:

* ``tool_calling`` — the schema is exposed as an extra tool; a call to it is
  validated into ``structured_response`` and converted into a plain final
  message (Goal review still runs at the idle boundary);
* provider-native (``json_schema`` / ``json_object``) — ``response_format`` is
  sent on every model call and the final text is parsed into
  ``structured_response``.

Also pins the automatic ``structured_response`` state-field merge for custom
state schemas, the async agent path, and the clear errors (missing capability,
tool-name collision, missing structured call, invalid JSON).
"""

from __future__ import annotations

import json
from typing import Annotated, Any, TypedDict, get_type_hints

import anyio
import pytest
from pydantic import BaseModel

from freechain.agents import AgentState, create_agent
from freechain.chat_models import FakeChatModel, StructuredOutputError
from freechain.messages import (
    AIMessage,
    HumanMessage,
    Message,
    SystemMessage,
    ToolMessage,
    add_messages,
)
from freechain.tools import Tool, tool


class Person(BaseModel):
    """A person record."""

    name: str
    age: int


class Answer(TypedDict):
    answer: str


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


def test_agent_state_has_structured_response_key() -> None:
    assert "structured_response" in get_type_hints(AgentState)


def test_response_format_tool_calling_strategy() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "Person", "args": {"name": "Ada", "age": 36}}],
            )
        ],
        capabilities=frozenset({"tools"}),
    )
    agent = create_agent(model, response_format=Person)
    result = agent.invoke({"messages": [HumanMessage("who?")]})

    assert result["structured_response"] == Person(name="Ada", age=36)
    final = result["messages"][-1]
    assert isinstance(final, AIMessage)
    assert final.tool_calls == []
    assert json.loads(final.text) == {"name": "Ada", "age": 36}
    assert final.response_metadata["structured_output_tool"] == "Person"


def test_response_format_native_json_schema_strategy() -> None:
    model = FakeChatModel(
        [AIMessage(content='{"name": "Bob", "age": 40}')],
        capabilities=frozenset({"structured_output:json_schema"}),
    )
    agent = create_agent(model, response_format=Person)
    result = agent.invoke({"messages": [HumanMessage("who?")]})

    assert result["structured_response"] == Person(name="Bob", age=40)
    sent = model.calls[0]["kwargs"]["response_format"]
    assert sent["type"] == "json_schema"
    assert sent["json_schema"]["name"] == "Person"


def test_response_format_native_prepends_schema_instruction() -> None:
    model = FakeChatModel(
        [AIMessage(content='{"name": "Bob", "age": 40}')],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    agent = create_agent(model, response_format=Person)
    agent.invoke({"messages": [HumanMessage("who?")]})
    sent = model.calls[0]["messages"]
    assert isinstance(sent[0], SystemMessage)
    assert "valid JSON object" in sent[0].text


def test_response_format_native_with_tool_loop() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "c1", "name": "add", "args": {"a": 2, "b": 3}}]
            ),
            AIMessage(content='{"name": "Sum5", "age": 5}'),
        ],
        capabilities=frozenset({"tools", "structured_output:json_object"}),
    )
    agent = create_agent(model, [add], response_format=Person)
    result = agent.invoke({"messages": [HumanMessage("2+3")]})

    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages and tool_messages[0].content == "5"
    assert result["structured_response"] == Person(name="Sum5", age=5)
    # native strategy: response_format sent on every model call
    assert all("response_format" in call["kwargs"] for call in model.calls)


def test_response_format_tool_calling_with_user_tools() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "c1", "name": "add", "args": {"a": 2, "b": 3}}]
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "c2", "name": "Person", "args": {"name": "Sum5", "age": 5}}],
            ),
        ],
        capabilities=frozenset({"tools"}),
    )
    agent = create_agent(model, [add], response_format=Person)
    result = agent.invoke({"messages": [HumanMessage("2+3")]})

    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages and tool_messages[0].content == "5"
    assert result["structured_response"] == Person(name="Sum5", age=5)
    last = result["messages"][-1]
    assert isinstance(last, AIMessage)
    assert last.tool_calls == []
    bound_names = [t["function"]["name"] for t in model.calls[0]["kwargs"]["tools"]]
    assert bound_names == ["add", "Person"]


def test_response_format_typeddict_schema() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "Answer", "args": {"answer": "42"}}],
            )
        ],
        capabilities=frozenset({"tools"}),
    )
    agent = create_agent(model, response_format=Answer)
    result = agent.invoke({"messages": [HumanMessage("q")]})
    assert result["structured_response"] == {"answer": "42"}


def test_response_format_async_agent() -> None:
    @tool
    async def adouble(x: int) -> int:
        """Double."""
        return x * 2

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "adouble", "args": {"x": 4}}],
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "c2", "name": "Person", "args": {"name": "Eight", "age": 8}}],
            ),
        ],
        capabilities=frozenset({"tools"}),
    )
    agent = create_agent(model, [adouble], response_format=Person)

    async def run() -> dict[str, Any]:
        return await agent.ainvoke({"messages": [HumanMessage("double 4")]})

    result = anyio.run(run)
    assert result["structured_response"] == Person(name="Eight", age=8)


def test_response_format_merges_structured_response_into_custom_state_schema() -> None:
    class CustomState(TypedDict):
        messages: Annotated[list[Message], add_messages]

    model = FakeChatModel(
        [AIMessage(content='{"name": "Z", "age": 1}')],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    agent = create_agent(model, response_format=Person, state_schema=CustomState)
    result = agent.invoke({"messages": [HumanMessage("who?")]})
    assert result["structured_response"] == Person(name="Z", age=1)


def test_response_format_none_leaves_behaviour_unchanged() -> None:
    model = FakeChatModel([AIMessage(content="plain")])
    agent = create_agent(model)
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert result["messages"][-1].content == "plain"
    assert "structured_response" not in result


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


def test_response_format_without_capability_raises() -> None:
    with pytest.raises(ValueError, match="does not declare structured output capability"):
        create_agent(FakeChatModel([]), response_format=Person)


def test_response_format_schema_tool_name_collision_raises() -> None:
    def colliding_impl() -> str:
        """Colliding tool."""
        return "x"

    colliding = Tool(colliding_impl, name="Person")
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "Person", "args": {"name": "A", "age": 1}}],
            )
        ],
        capabilities=frozenset({"tools"}),
    )
    with pytest.raises(ValueError, match="collides with an agent tool"):
        create_agent(model, [colliding], response_format=Person)


def test_response_format_tool_calling_missing_call_raises() -> None:
    model = FakeChatModel(
        [AIMessage(content="plain answer")],
        capabilities=frozenset({"tools"}),
    )
    agent = create_agent(model, response_format=Person)
    with pytest.raises(StructuredOutputError, match="did not call the structured output tool"):
        agent.invoke({"messages": [HumanMessage("who?")]})


def test_response_format_native_invalid_json_raises() -> None:
    model = FakeChatModel(
        [AIMessage(content="not json")],
        capabilities=frozenset({"structured_output:json_schema"}),
    )
    agent = create_agent(model, response_format=Person)
    with pytest.raises(StructuredOutputError):
        agent.invoke({"messages": [HumanMessage("who?")]})
