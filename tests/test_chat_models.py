"""M1 slice-3 contract tests for the freechain chat-model contract.

These pin the behavior mandated by AGENTS.md Q11 / Q58 / Q59 (minimal
``invoke`` / ``ainvoke`` / ``stream`` / ``astream`` / ``bind_tools`` contract)
and the Q95 fake-model fixture, all offline (no network, no real provider).
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Sequence
from typing import Any

import anyio
import pytest

from freechain.chat_models import BaseChatModel, BoundChatModel, FakeChatModel
from freechain.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
)
from freechain.tools import Tool, tool


def test_fake_model_invoke_returns_responses_in_order() -> None:
    model = FakeChatModel([AIMessage(content="first"), AIMessage(content="second")])
    assert model.invoke([HumanMessage("a")]).content == "first"
    assert model.invoke([HumanMessage("b")]).content == "second"


def test_fake_model_records_calls() -> None:
    model = FakeChatModel([AIMessage(content="x")])
    model.invoke([SystemMessage("s"), HumanMessage("hi")])
    call = model.calls[0]
    assert len(call["messages"]) == 2
    assert call["stream"] is False
    assert call["kwargs"] == {}


def test_fake_model_exhaustion_raises() -> None:
    model = FakeChatModel([AIMessage(content="only")])
    model.invoke([HumanMessage("a")])
    with pytest.raises(RuntimeError):
        model.invoke([HumanMessage("b")])


def test_fake_model_exception_response_raises() -> None:
    model = FakeChatModel([ValueError("boom")])
    with pytest.raises(ValueError):
        model.invoke([HumanMessage("a")])


def test_fake_model_stream_yields_chunks() -> None:
    model = FakeChatModel([AIMessage(content="hello")])
    chunks = list(model.stream([HumanMessage("a")]))
    assert len(chunks) == 1
    assert isinstance(chunks[0], AIMessageChunk)
    assert chunks[0].content == "hello"
    assert chunks[0].type == "AIMessageChunk"


def test_fake_model_stream_preserves_tool_calls() -> None:
    model = FakeChatModel(
        [AIMessage(content="", tool_calls=[{"id": "c1", "name": "t", "args": {"x": 1}}])]
    )
    chunk = list(model.stream([HumanMessage("a")]))[0]
    assert chunk.tool_calls == [{"id": "c1", "name": "t", "args": {"x": 1}, "type": "tool_call"}]


def test_ainvoke_runs_generation_off_loop() -> None:
    model = FakeChatModel([AIMessage(content="async")])

    async def run() -> AIMessage:
        return await model.ainvoke([HumanMessage("a")])

    assert anyio.run(run).content == "async"


def test_astream_yields_chunks() -> None:
    model = FakeChatModel([AIMessage(content="streamed")])

    async def run() -> list[AIMessageChunk]:
        return [chunk async for chunk in model.astream([HumanMessage("a")])]

    chunks = anyio.run(run)
    assert len(chunks) == 1
    assert chunks[0].content == "streamed"


def test_model_name_and_capabilities() -> None:
    model = FakeChatModel([], model_name="my-model", capabilities=frozenset({"tools"}))
    assert model.model_name == "my-model"
    assert model.capabilities == frozenset({"tools"})


def test_base_chat_model_is_abstract() -> None:
    with pytest.raises(TypeError):
        BaseChatModel()  # type: ignore[abstract]


def test_model_without_stream_support_raises() -> None:
    class MinimalModel(BaseChatModel):
        def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
            return AIMessage(content="x")

    model = MinimalModel()
    assert model.invoke([HumanMessage("a")]).content == "x"
    with pytest.raises(NotImplementedError):
        model.stream([HumanMessage("a")])


# ---------------------------------------------------------------------------
# bind_tools (Q58)
# ---------------------------------------------------------------------------


def _add_tool() -> Tool:
    @tool
    def add(a: int, b: int) -> int:
        """Add two integers."""
        return a + b

    return add


def test_bind_tools_returns_bound_model() -> None:
    model = FakeChatModel([AIMessage(content="x")])
    bound = model.bind_tools([_add_tool()])
    assert isinstance(bound, BoundChatModel)
    assert [t.name for t in bound.tools] == ["add"]
    assert bound.bound is model
    assert bound.model_name == model.model_name


def test_bound_model_forwards_tool_schemas_on_invoke() -> None:
    inner = FakeChatModel([AIMessage(content="x")])
    bound = inner.bind_tools([_add_tool()])
    bound.invoke([HumanMessage("1+1")])
    kwargs = inner.calls[-1]["kwargs"]
    assert "tools" in kwargs
    schemas = kwargs["tools"]
    assert len(schemas) == 1
    assert schemas[0]["function"]["name"] == "add"


def test_bound_model_forwards_tools_on_ainvoke_and_stream() -> None:
    inner = FakeChatModel([AIMessage(content="x"), AIMessage(content="y")])
    bound = inner.bind_tools([_add_tool()])

    async def run_ainvoke() -> AIMessage:
        return await bound.ainvoke([HumanMessage("a")])

    anyio.run(run_ainvoke)
    assert "tools" in inner.calls[-1]["kwargs"]

    list(bound.stream([HumanMessage("a")]))
    assert "tools" in inner.calls[-1]["kwargs"]


def test_bound_model_is_invokable_and_returns_message() -> None:
    bound = FakeChatModel([AIMessage(content="done")]).bind_tools([_add_tool()])
    result = bound.invoke([HumanMessage("1+1")])
    assert isinstance(result, AIMessage)
    assert result.content == "done"


# ---------------------------------------------------------------------------
# import hygiene
# ---------------------------------------------------------------------------


def test_importing_chat_models_does_not_load_forbidden_modules() -> None:
    code = (
        "import sys, freechain.chat_models\n"
        "bad = {name.split('.')[0] for name in sys.modules}\n"
        "forbidden = {'langchain', 'langgraph', 'langsmith', 'deepagents'}\n"
        "print(','.join(sorted(name for name in bad if name in forbidden)))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
    )
    assert result.stdout.strip() == "", result.stdout


# ---------------------------------------------------------------------------
# P2 hardening: multi-chunk streaming via FakeChatModel
# ---------------------------------------------------------------------------


def test_fake_chat_model_streams_multiple_chunks() -> None:
    chunks = [AIMessageChunk(content="a"), AIMessageChunk(content="b")]
    model = FakeChatModel([chunks])
    out = list(model.stream([HumanMessage("go")]))
    assert [chunk.content for chunk in out] == ["a", "b"]
    assert model.calls[0]["stream"] is True


def test_fake_chat_model_invoke_aggregates_chunk_sequence() -> None:
    chunks = [AIMessageChunk(content="a"), AIMessageChunk(content="b")]
    model = FakeChatModel([chunks])
    msg = model.invoke([HumanMessage("go")])
    assert isinstance(msg, AIMessage)
    assert msg.content == "ab"
    assert model.calls[0]["stream"] is False


# ---------------------------------------------------------------------------
# batch / abatch (Q58)
# ---------------------------------------------------------------------------


def test_batch_returns_results_in_order() -> None:
    model = FakeChatModel(
        [AIMessage(content="one"), AIMessage(content="two"), AIMessage(content="three")]
    )
    results = model.batch([[HumanMessage("a")], [HumanMessage("b")], [HumanMessage("c")]])
    contents = [m.content for m in results if isinstance(m, AIMessage)]
    assert contents == ["one", "two", "three"]
    assert len(model.calls) == 3


def test_batch_forwards_kwargs_to_model_calls() -> None:
    model = FakeChatModel([AIMessage(content="ok"), AIMessage(content="ok")])
    model.batch([[HumanMessage("a")], [HumanMessage("b")]], temperature=0.5)
    assert all(call["kwargs"] == {"temperature": 0.5} for call in model.calls)


def test_batch_empty_returns_empty_list() -> None:
    model = FakeChatModel([])
    assert model.batch([]) == []


def test_batch_propagates_exceptions_by_default() -> None:
    model = FakeChatModel([ValueError("boom"), AIMessage(content="never")])
    with pytest.raises(ValueError):
        model.batch([[HumanMessage("a")], [HumanMessage("b")]])


def test_batch_collects_exceptions_when_requested() -> None:
    model = FakeChatModel([ValueError("boom"), AIMessage(content="fine")])
    results = model.batch([[HumanMessage("a")], [HumanMessage("b")]], return_exceptions=True)
    assert isinstance(results[0], ValueError)
    assert isinstance(results[1], AIMessage)


def test_abatch_returns_results_in_order() -> None:
    model = FakeChatModel(
        [AIMessage(content="one"), AIMessage(content="two"), AIMessage(content="three")]
    )

    async def run() -> list[AIMessage]:
        results = await model.abatch([[HumanMessage("a")], [HumanMessage("b")]])
        return [result for result in results if isinstance(result, AIMessage)]

    assert [m.content for m in anyio.run(run)] == ["one", "two"]
