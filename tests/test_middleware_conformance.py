"""Conformance tests for M3 built-in middleware (sync/async parity).

Every built-in middleware must behave equivalently in a synchronous agent and
in an asynchronous agent (the async graph is forced by using an async tool).
These tests are the reusable conformance suite for middleware components.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import anyio
import pytest

from freechain.agents import AgentMiddleware, DefaultGoalReviewer, create_agent
from freechain.agents.middleware import (
    ClearToolUsesEdit,
    ContextEditingMiddleware,
    ModelCallLimitMiddleware,
    ModelFallbackMiddleware,
    ModelRetryMiddleware,
    SummarizationMiddleware,
    ToolCallLimitMiddleware,
    ToolRetryMiddleware,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.tools import Tool, tool


@tool
async def async_tool() -> str:
    """Forces an async agent graph."""
    return "async-ok"


@tool
def sync_add(a: int, b: int) -> int:
    """Sync add."""
    return a + b


@tool
async def async_add(a: int, b: int) -> int:
    """Async add."""
    return a + b


def _invoke(
    model: FakeChatModel,
    middleware: Sequence[AgentMiddleware],
    messages: Sequence[Any],
    *,
    async_mode: bool,
    tools: Sequence[Tool] | None = None,
) -> dict[str, Any]:
    if async_mode:
        tool_list: list[Tool] = [async_tool]
        if tools:
            tool_list.extend(tools)
        agent = create_agent(
            model,
            tool_list,
            middleware=middleware,
            goal_reviewer=DefaultGoalReviewer(),
        )

        async def run() -> dict[str, Any]:
            return await agent.ainvoke({"messages": list(messages)})

        return anyio.run(run)
    agent = create_agent(
        model,
        tools or (),
        middleware=middleware,
        goal_reviewer=DefaultGoalReviewer(),
    )
    return agent.invoke({"messages": list(messages)})


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_model_retry(async_mode: bool) -> None:
    model = FakeChatModel([ValueError("transient"), AIMessage(content="ok")])
    result = _invoke(
        model,
        [ModelRetryMiddleware(initial_delay=0)],
        [HumanMessage("hi")],
        async_mode=async_mode,
    )
    assert result["messages"][-1].content == "ok"
    assert len(model.calls) == 2


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_tool_retry(async_mode: bool) -> None:
    count = {"n": 0}

    if async_mode:

        @tool
        async def flaky(x: int) -> int:
            """Flaky async tool."""
            count["n"] += 1
            if count["n"] < 2:
                raise ValueError("transient")
            return x + 1

    else:

        @tool
        def flaky(x: int) -> int:
            """Flaky sync tool."""
            count["n"] += 1
            if count["n"] < 2:
                raise ValueError("transient")
            return x + 1

    model = FakeChatModel(
        [
            AIMessage(content="", tool_calls=[{"id": "c1", "name": "flaky", "args": {"x": 1}}]),
            AIMessage(content="done"),
        ]
    )
    result = _invoke(
        model,
        [ToolRetryMiddleware(initial_delay=0)],
        [HumanMessage("go")],
        async_mode=async_mode,
        tools=[flaky],
    )
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert count["n"] == 2
    assert tool_message.content == "2"
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_model_fallback(async_mode: bool) -> None:
    primary = FakeChatModel([RuntimeError("down")])
    fallback = FakeChatModel([AIMessage(content="fallback")])
    result = _invoke(
        primary,
        [ModelFallbackMiddleware(fallback)],
        [HumanMessage("hi")],
        async_mode=async_mode,
    )
    assert result["messages"][-1].content == "fallback"
    assert len(fallback.calls) == 1


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_model_call_limit(async_mode: bool) -> None:
    add_tool: Tool = async_add if async_mode else sync_add
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "c1",
                        "name": "async_add" if async_mode else "sync_add",
                        "args": {"a": 1, "b": 2},
                    }
                ],
            ),
            AIMessage(content="never"),
        ]
    )
    result = _invoke(
        model,
        [ModelCallLimitMiddleware(run_limit=1)],
        [HumanMessage("go")],
        async_mode=async_mode,
        tools=[add_tool],
    )
    assert len(model.calls) == 1
    assert "Model call limits exceeded" in result["messages"][-1].content


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_tool_call_limit_continue(async_mode: bool) -> None:
    add_tool: Tool = async_add if async_mode else sync_add
    name = "async_add" if async_mode else "sync_add"
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "c1", "name": name, "args": {"a": 1, "b": 2}},
                    {"id": "c2", "name": name, "args": {"a": 3, "b": 4}},
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    result = _invoke(
        model,
        [ToolCallLimitMiddleware(run_limit=1, exit_behavior="continue")],
        [HumanMessage("go")],
        async_mode=async_mode,
        tools=[add_tool],
    )
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [m.status for m in tool_messages] == ["error", "success"]
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_summarization(async_mode: bool) -> None:
    summary_model = FakeChatModel([AIMessage(content="SUMMARY 1"), AIMessage(content="SUMMARY 2")])
    model = FakeChatModel([AIMessage(content="done")])
    result = _invoke(
        model,
        [
            SummarizationMiddleware(
                summary_model,
                trigger=("messages", 3),
                keep=("messages", 1),
            )
        ],
        [
            HumanMessage("u1"),
            AIMessage(content="a1"),
            HumanMessage("u2"),
            AIMessage(content="a2"),
        ],
        async_mode=async_mode,
    )
    assert result["messages"][0].content.startswith("Here is a summary of the conversation")
    assert "SUMMARY 1" in result["messages"][0].content
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_context_editing(async_mode: bool) -> None:
    model = FakeChatModel([AIMessage(content="done")])
    history = [
        HumanMessage("go"),
        AIMessage(content="", tool_calls=[{"id": "c1", "name": "old_tool", "args": {"x": 1}}]),
        ToolMessage(content="Z" * 400, tool_call_id="c1", name="old_tool"),
    ]
    _invoke(
        model,
        [ContextEditingMiddleware(edits=[ClearToolUsesEdit(trigger=10, keep=0)])],
        history,
        async_mode=async_mode,
    )
    sent_tool = next(m for m in model.calls[0]["messages"] if isinstance(m, ToolMessage))
    assert sent_tool.content == "[cleared]"
