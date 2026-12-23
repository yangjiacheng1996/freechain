"""Contract tests for M3 P1 built-in middleware.

Covers retry, fallback, model/tool call limits, summarization and context
editing: happy paths, failure handling, async variants, state persistence and
graph-node cost of the freechain dual-track middleware engine.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, TypedDict

import anyio
import pytest
from freegraph.persistence import MemorySaver

from freechain.agents import (
    AgentMiddleware,
    AgentState,
    DefaultGoalReviewer,
    ModelRequest,
    Runtime,
    create_agent,
)
from freechain.agents.middleware import (
    ClearToolUsesEdit,
    ContextEditingMiddleware,
    ModelCallLimitExceededError,
    ModelCallLimitMiddleware,
    ModelFallbackMiddleware,
    ModelRetryMiddleware,
    SummarizationMiddleware,
    ToolCallLimitExceededError,
    ToolCallLimitMiddleware,
    ToolRetryMiddleware,
    calculate_delay,
    count_tokens_approximately,
)
from freechain.chat_models import FakeChatModel
from freechain.chat_models.errors import ModelAuthenticationError, ModelTimeoutError
from freechain.chat_models.profile import ModelProfile
from freechain.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    ToolMessage,
)
from freechain.tools import Tool, tool


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


@tool
def sub(a: int, b: int) -> int:
    """Subtract two integers."""
    return a - b


def _agent(
    model: FakeChatModel,
    tools: Sequence[Tool] = (),
    middleware: Sequence[AgentMiddleware] = (),
    **kwargs: Any,
) -> Any:
    return create_agent(
        model,
        tools,
        middleware=middleware,
        goal_reviewer=DefaultGoalReviewer(),
        **kwargs,
    )


def _run_async(coro: Any) -> Any:
    async def runner() -> Any:
        return await coro

    return anyio.run(runner)


# ---------------------------------------------------------------------------
# ModelRetryMiddleware / ToolRetryMiddleware
# ---------------------------------------------------------------------------


def test_model_retry_succeeds_after_transient_failure() -> None:
    model = FakeChatModel([ModelTimeoutError("slow"), AIMessage(content="ok")])
    agent = _agent(model, middleware=[ModelRetryMiddleware(initial_delay=0)])
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert result["messages"][-1].content == "ok"
    assert len(model.calls) == 2


def test_model_retry_default_skips_non_transient_model_error() -> None:
    model = FakeChatModel([ModelAuthenticationError("bad key"), AIMessage(content="never")])
    agent = _agent(model, middleware=[ModelRetryMiddleware(initial_delay=0)])
    with pytest.raises(ModelAuthenticationError):
        agent.invoke({"messages": [HumanMessage("hi")]})
    assert len(model.calls) == 1


def test_model_retry_custom_retry_on_tuple_and_callable() -> None:
    model = FakeChatModel([KeyError("k"), AIMessage(content="ok")])
    agent = _agent(model, middleware=[ModelRetryMiddleware(retry_on=(KeyError,))])
    assert agent.invoke({"messages": [HumanMessage("hi")]})["messages"][-1].content == "ok"

    seen: list[str] = []

    def predicate(exc: Exception) -> bool:
        seen.append(type(exc).__name__)
        return isinstance(exc, ValueError)

    model2 = FakeChatModel([ValueError("v"), AIMessage(content="ok2")])
    agent2 = _agent(
        model2,
        middleware=[ModelRetryMiddleware(retry_on=predicate, initial_delay=0)],
    )
    assert agent2.invoke({"messages": [HumanMessage("hi")]})["messages"][-1].content == "ok2"
    assert seen == ["ValueError"]


def test_model_retry_exhausted_continue_and_callable_on_failure() -> None:
    model = FakeChatModel([ValueError("one"), ValueError("two")])
    agent = _agent(
        model,
        middleware=[ModelRetryMiddleware(max_retries=1, initial_delay=0)],
    )
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert result["messages"][-1].content == (
        "Model call failed after 2 attempts with ValueError: two"
    )

    model2 = FakeChatModel([ValueError("one")])
    agent2 = _agent(
        model2,
        middleware=[
            ModelRetryMiddleware(
                max_retries=0,
                on_failure=lambda exc: f"custom:{exc}",
                initial_delay=0,
            )
        ],
    )
    result2 = agent2.invoke({"messages": [HumanMessage("hi")]})
    assert result2["messages"][-1].content == "custom:one"


def test_model_retry_error_mode_and_validation() -> None:
    model = FakeChatModel([ValueError("boom"), ValueError("boom2")])
    agent = _agent(
        model,
        middleware=[ModelRetryMiddleware(max_retries=1, on_failure="error", initial_delay=0)],
    )
    with pytest.raises(ValueError, match="boom2"):
        agent.invoke({"messages": [HumanMessage("hi")]})

    with pytest.raises(ValueError):
        ModelRetryMiddleware(max_retries=-1)
    with pytest.raises(ValueError):
        ModelRetryMiddleware(initial_delay=-0.1)
    with pytest.raises(ValueError):
        ModelRetryMiddleware(backoff_factor=-1.0)


def test_calculate_delay_backoff_and_jitter() -> None:
    assert (
        calculate_delay(0, backoff_factor=2.0, initial_delay=1.0, max_delay=60.0, jitter=False)
        == 1.0
    )
    assert (
        calculate_delay(2, backoff_factor=2.0, initial_delay=1.0, max_delay=60.0, jitter=False)
        == 4.0
    )
    assert (
        calculate_delay(10, backoff_factor=2.0, initial_delay=1.0, max_delay=5.0, jitter=False)
        == 5.0
    )
    assert (
        calculate_delay(1, backoff_factor=0.0, initial_delay=3.0, max_delay=5.0, jitter=False)
        == 3.0
    )
    jittered = calculate_delay(
        0, backoff_factor=2.0, initial_delay=4.0, max_delay=60.0, jitter=True
    )
    assert 3.0 <= jittered <= 5.0


def test_tool_retry_retries_then_succeeds() -> None:
    count = {"n": 0}

    @tool
    def flaky(x: int) -> int:
        """Flaky tool."""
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
    agent = _agent(model, [flaky], middleware=[ToolRetryMiddleware(initial_delay=0)])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert count["n"] == 2
    assert tool_messages[0].content == "2"


def test_tool_retry_exhausted_returns_error_tool_message() -> None:
    @tool
    def always_fails(x: int) -> int:
        """Always fails."""
        raise ValueError(f"bad {x}")

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "always_fails", "args": {"x": 7}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _agent(
        model,
        [always_fails],
        middleware=[ToolRetryMiddleware(max_retries=1, initial_delay=0)],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.status == "error"
    assert tool_message.content == (
        "Tool 'always_fails' failed after 2 attempts with ValueError: bad 7. Please try again."
    )


def test_tool_retry_tool_filter_and_error_mode() -> None:
    calls = {"add": 0, "sub": 0}

    @tool
    def failing_add(a: int, b: int) -> int:
        """Failing add."""
        calls["add"] += 1
        raise ValueError("add failed")

    @tool
    def failing_sub(a: int, b: int) -> int:
        """Failing sub."""
        calls["sub"] += 1
        raise ValueError("sub failed")

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "c1", "name": "failing_add", "args": {"a": 1, "b": 2}},
                    {"id": "c2", "name": "failing_sub", "args": {"a": 3, "b": 1}},
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _agent(
        model,
        [failing_add, failing_sub],
        middleware=[
            ToolRetryMiddleware(
                max_retries=1,
                tools=["failing_add"],
                on_failure="error",
                initial_delay=0,
            )
        ],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert calls == {"add": 2, "sub": 1}
    assert all(m.status == "error" for m in tool_messages)

    with pytest.raises(TypeError):
        ToolRetryMiddleware(tools=[object()])  # type: ignore[list-item]


def test_async_model_and_tool_retry() -> None:
    tool_calls = {"n": 0}

    @tool
    async def async_flaky(x: int) -> int:
        """Async flaky tool."""
        tool_calls["n"] += 1
        if tool_calls["n"] < 2:
            raise ValueError("tool transient")
        return x * 2

    model = FakeChatModel(
        [
            ModelTimeoutError("model transient"),
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "async_flaky", "args": {"x": 4}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _agent(
        model,
        [async_flaky],
        middleware=[
            ModelRetryMiddleware(initial_delay=0),
            ToolRetryMiddleware(initial_delay=0),
        ],
    )

    async def run() -> dict[str, Any]:
        result: dict[str, Any] = await agent.ainvoke({"messages": [HumanMessage("go")]})
        return result

    result = anyio.run(run)
    assert tool_calls["n"] == 2
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "8"
    assert result["messages"][-1].content == "done"


# ---------------------------------------------------------------------------
# ModelFallbackMiddleware
# ---------------------------------------------------------------------------


def test_model_fallback_uses_fallback_and_binds_tools() -> None:
    primary = FakeChatModel([RuntimeError("down")])
    fallback = FakeChatModel([AIMessage(content="fallback answer")])
    agent = _agent(primary, [add], middleware=[ModelFallbackMiddleware(fallback)])
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert result["messages"][-1].content == "fallback answer"
    assert len(primary.calls) == 1
    assert len(fallback.calls) == 1
    assert [t["function"]["name"] for t in fallback.calls[0]["kwargs"]["tools"]] == ["add"]


def test_model_fallback_all_fail_raises_last_and_non_matching_propagates() -> None:
    primary = FakeChatModel([RuntimeError("primary")])
    second = FakeChatModel([ValueError("second")])
    agent = _agent(primary, middleware=[ModelFallbackMiddleware(second)])
    with pytest.raises(ValueError, match="second"):
        agent.invoke({"messages": [HumanMessage("hi")]})

    primary2 = FakeChatModel([ModelAuthenticationError("auth")])
    fallback2 = FakeChatModel([AIMessage(content="should not run")])
    agent2 = _agent(
        primary2,
        middleware=[ModelFallbackMiddleware(fallback2, fallback_on=(ModelTimeoutError,))],
    )
    with pytest.raises(ModelAuthenticationError):
        agent2.invoke({"messages": [HumanMessage("hi")]})
    assert len(fallback2.calls) == 0


def test_model_fallback_callable_predicate() -> None:
    primary = FakeChatModel([ValueError("retry me")])
    fallback = FakeChatModel([AIMessage(content="ok")])
    agent = _agent(
        primary,
        middleware=[
            ModelFallbackMiddleware(fallback, fallback_on=lambda exc: isinstance(exc, ValueError))
        ],
    )
    assert agent.invoke({"messages": [HumanMessage("hi")]})["messages"][-1].content == "ok"


def test_model_fallback_async_and_validation() -> None:
    @tool
    async def noop() -> str:
        """No-op async tool."""
        return "x"

    primary = FakeChatModel([RuntimeError("down")])
    fallback = FakeChatModel([AIMessage(content="async fallback")])
    agent = _agent(primary, [noop], middleware=[ModelFallbackMiddleware(fallback)])

    async def run() -> dict[str, Any]:
        result: dict[str, Any] = await agent.ainvoke({"messages": [HumanMessage("hi")]})
        return result

    assert anyio.run(run)["messages"][-1].content == "async fallback"
    with pytest.raises(TypeError):
        ModelFallbackMiddleware(object())  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        ModelFallbackMiddleware(fallback, fallback_on=42)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# ModelCallLimitMiddleware / ToolCallLimitMiddleware
# ---------------------------------------------------------------------------


def test_model_call_limit_run_limit_end() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}]
            ),
            AIMessage(content="should not be called"),
        ]
    )
    agent = _agent(model, [add], middleware=[ModelCallLimitMiddleware(run_limit=1)])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    assert len(model.calls) == 1
    assert result["messages"][-1].content == "Model call limits exceeded: run limit (1/1)"
    assert result.get("jump_to") is None


def test_model_call_limit_error_mode() -> None:
    model = FakeChatModel(
        [AIMessage(content="", tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}])]
    )
    agent = _agent(
        model,
        [add],
        middleware=[ModelCallLimitMiddleware(run_limit=1, exit_behavior="error")],
    )
    with pytest.raises(ModelCallLimitExceededError) as exc_info:
        agent.invoke({"messages": [HumanMessage("go")]})
    assert exc_info.value.thread_limit is None
    assert exc_info.value.run_limit == 1
    assert exc_info.value.thread_count == 1
    assert exc_info.value.run_count == 1

    with pytest.raises(ValueError):
        ModelCallLimitMiddleware(run_limit=0)
    with pytest.raises(ValueError):
        ModelCallLimitMiddleware(exit_behavior="continue")  # type: ignore[arg-type]


def test_model_call_limit_resets_run_count_between_invocations() -> None:
    model = FakeChatModel([AIMessage(content="one"), AIMessage(content="two")])
    agent = _agent(model, middleware=[ModelCallLimitMiddleware(run_limit=1)])
    first = agent.invoke({"messages": [HumanMessage("q1")]})
    second = agent.invoke({"messages": [HumanMessage("q2")]})
    assert first["messages"][-1].content == "one"
    assert second["messages"][-1].content == "two"


def test_model_call_limit_thread_limit_persists_with_checkpointer() -> None:
    model = FakeChatModel([AIMessage(content="one"), AIMessage(content="two")])
    saver = MemorySaver()
    agent = _agent(model, middleware=[ModelCallLimitMiddleware(thread_limit=1)], checkpointer=saver)
    cfg = {"configurable": {"thread_id": "t1"}}
    first = agent.invoke({"messages": [HumanMessage("q1")]}, config=cfg)
    assert first["messages"][-1].content == "one"
    second = agent.invoke({"messages": [HumanMessage("q2")]}, config=cfg)
    assert len(model.calls) == 1
    assert second["messages"][-1].content == ("Model call limits exceeded: thread limit (1/1)")
    # A fresh thread has its own count.
    third = agent.invoke(
        {"messages": [HumanMessage("q3")]},
        config={"configurable": {"thread_id": "t2"}},
    )
    assert third["messages"][-1].content == "two"


def test_jump_to_cleared_after_limit_run_for_next_turn() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}]
            ),
            AIMessage(content="second run answer"),
        ]
    )
    agent = _agent(
        model,
        [add],
        middleware=[ModelCallLimitMiddleware(run_limit=1)],
        checkpointer=MemorySaver(),
    )
    cfg = {"configurable": {"thread_id": "turn"}}
    first = agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    assert first["messages"][-1].content == "Model call limits exceeded: run limit (1/1)"
    second = agent.invoke({"messages": [HumanMessage("again")]}, config=cfg)
    assert second["messages"][-1].content == "second run answer"


def test_tool_call_limit_continue_executes_allowed_and_blocks_excess() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "c1", "name": "add", "args": {"a": 1, "b": 2}},
                    {"id": "c2", "name": "add", "args": {"a": 3, "b": 4}},
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _agent(
        model,
        [add],
        middleware=[ToolCallLimitMiddleware(run_limit=1, exit_behavior="continue")],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [(m.status, m.content) for m in tool_messages] == [
        ("error", "Tool call limit exceeded. Do not make additional tool calls."),
        ("success", "3"),
    ]
    assert result["messages"][-1].content == "done"


def test_tool_call_limit_all_blocked_loops_back_to_model() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}]
            ),
            AIMessage(
                content="", tool_calls=[{"id": "c2", "name": "add", "args": {"a": 2, "b": 2}}]
            ),
            AIMessage(content="final"),
        ]
    )
    agent = _agent(
        model,
        [add],
        middleware=[ToolCallLimitMiddleware(tool_name="add", run_limit=1)],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [m.status for m in tool_messages] == ["success", "error"]
    assert len(model.calls) == 3
    assert result["messages"][-1].content == "final"


def test_tool_call_limit_tool_name_filter_allows_other_tools() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "c1", "name": "add", "args": {"a": 1, "b": 2}},
                    {"id": "c2", "name": "add", "args": {"a": 3, "b": 4}},
                    {"id": "c3", "name": "sub", "args": {"a": 5, "b": 1}},
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _agent(
        model,
        [add, sub],
        middleware=[ToolCallLimitMiddleware(tool_name="add", run_limit=1)],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    contents = {m.content for m in tool_messages}
    assert "3" in contents
    assert "4" in contents  # sub(5, 1)
    assert any(m.status == "error" for m in tool_messages)


def test_tool_call_limit_end_answers_all_pending_calls() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "c1", "name": "add", "args": {"a": 1, "b": 2}},
                    {"id": "c2", "name": "add", "args": {"a": 3, "b": 4}},
                ],
            )
        ]
    )
    agent = _agent(
        model,
        [add],
        middleware=[ToolCallLimitMiddleware(run_limit=1, exit_behavior="end")],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 2
    assert all(m.status == "error" for m in tool_messages)
    assert len(model.calls) == 1
    assert "run limit exceeded" in result["messages"][-1].content
    assert result.get("jump_to") is None


def test_tool_call_limit_error_mode() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "c1", "name": "add", "args": {"a": 1, "b": 2}},
                    {"id": "c2", "name": "add", "args": {"a": 3, "b": 4}},
                ],
            )
        ]
    )
    agent = _agent(
        model,
        [add],
        middleware=[
            ToolCallLimitMiddleware(tool_name="add", thread_limit=1, exit_behavior="error")
        ],
    )
    with pytest.raises(ToolCallLimitExceededError) as exc_info:
        agent.invoke({"messages": [HumanMessage("go")]})
    assert exc_info.value.tool_name == "add"
    assert exc_info.value.thread_count == 2
    assert exc_info.value.run_count == 2

    with pytest.raises(ValueError):
        ToolCallLimitMiddleware(thread_limit=0)
    with pytest.raises(ValueError):
        ToolCallLimitMiddleware(exit_behavior="bad")  # type: ignore[arg-type]


def test_tool_call_limit_thread_persists_with_checkpointer() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}]
            ),
            AIMessage(content="first"),
            AIMessage(
                content="", tool_calls=[{"id": "c2", "name": "add", "args": {"a": 2, "b": 2}}]
            ),
            AIMessage(content="second"),
        ]
    )
    agent = _agent(
        model,
        [add],
        middleware=[ToolCallLimitMiddleware(thread_limit=1)],
        checkpointer=MemorySaver(),
    )
    cfg = {"configurable": {"thread_id": "tools"}}
    first = agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    assert first["messages"][-1].content == "first"
    second = agent.invoke({"messages": [HumanMessage("again")]}, config=cfg)
    tool_messages = [m for m in second["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages[-1].status == "error"
    assert second["messages"][-1].content == "second"


def test_async_call_limits() -> None:
    @tool
    async def aadd(a: int, b: int) -> int:
        """Async add."""
        return a + b

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "c1", "name": "aadd", "args": {"a": 1, "b": 2}},
                    {"id": "c2", "name": "aadd", "args": {"a": 3, "b": 4}},
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _agent(
        model,
        [aadd],
        middleware=[
            ModelCallLimitMiddleware(run_limit=3),
            ToolCallLimitMiddleware(run_limit=1, exit_behavior="continue"),
        ],
    )

    async def run() -> dict[str, Any]:
        result: dict[str, Any] = await agent.ainvoke({"messages": [HumanMessage("go")]})
        return result

    result = anyio.run(run)
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [m.status for m in tool_messages] == ["error", "success"]
    assert result["messages"][-1].content == "done"


# ---------------------------------------------------------------------------
# SummarizationMiddleware
# ---------------------------------------------------------------------------


def test_summarization_trigger_messages_and_preserve_recent() -> None:
    model = FakeChatModel([AIMessage(content="after summary")])
    summary_model = FakeChatModel([AIMessage(content="SUMMARY TEXT")])
    agent = _agent(
        model,
        middleware=[
            SummarizationMiddleware(
                summary_model,
                trigger=("messages", 3),
                keep=("messages", 2),
            )
        ],
    )
    result = agent.invoke(
        {
            "messages": [
                HumanMessage("u1"),
                AIMessage(content="a1"),
                HumanMessage("u2"),
                AIMessage(content="a2"),
                HumanMessage("u3"),
            ]
        }
    )
    contents = [m.content for m in result["messages"]]
    assert contents[0].startswith("Here is a summary of the conversation to date:")
    assert "SUMMARY TEXT" in contents[0]
    assert contents[1:4] == ["a2", "u3", "after summary"]
    assert len(summary_model.calls) == 1
    prompt_text = summary_model.calls[0]["messages"][-1].content
    assert "u1" in prompt_text and "a1" in prompt_text
    assert "u2" in prompt_text
    assert "a2" not in prompt_text


def test_summarization_trigger_tokens_fraction_and_none() -> None:
    messages = [
        HumanMessage("u1"),
        AIMessage(content="a1"),
        HumanMessage("u2"),
        AIMessage(content="a2"),
        HumanMessage("u3"),
    ]
    counter = lambda msgs: len(msgs) * 10  # noqa: E731
    summary_model = FakeChatModel([AIMessage(content="S1"), AIMessage(content="S2")])
    model = FakeChatModel([AIMessage(content="ok1"), AIMessage(content="ok2")])
    agent = _agent(
        model,
        middleware=[
            SummarizationMiddleware(
                summary_model,
                trigger=("tokens", 40),
                keep=("messages", 2),
                token_counter=counter,
            )
        ],
    )
    result = agent.invoke({"messages": messages})
    assert "S1" in result["messages"][0].content

    profiled = FakeChatModel(
        [AIMessage(content="ok")],
        profile=ModelProfile(context_window=100),
    )
    summary_model2 = FakeChatModel([AIMessage(content="S2")])
    agent2 = _agent(
        profiled,
        middleware=[
            SummarizationMiddleware(
                profiled,
                trigger=("fraction", 0.3),
                keep=("messages", 2),
                token_counter=counter,
                summarizer=summary_model2,
            )
        ],
    )
    result2 = agent2.invoke({"messages": messages})
    assert "S2" in result2["messages"][0].content

    no_trigger_model = FakeChatModel([AIMessage(content="plain")])
    agent3 = _agent(
        no_trigger_model,
        middleware=[
            SummarizationMiddleware(
                FakeChatModel([AIMessage(content="unused")]),
                trigger=None,
                keep=("messages", 2),
            )
        ],
    )
    result3 = agent3.invoke({"messages": messages})
    assert [m.content for m in result3["messages"]][0] == "u1"
    assert result3["messages"][-1].content == "plain"


def test_summarization_trigger_clauses_and_or() -> None:
    summary_model = FakeChatModel([AIMessage(content="SUMMARY")])
    model = FakeChatModel([AIMessage(content="ok")])
    messages = [HumanMessage("u1"), HumanMessage("u2"), HumanMessage("u3")]
    agent = _agent(
        model,
        middleware=[
            SummarizationMiddleware(
                summary_model,
                trigger=("messages", 100),
                keep=("messages", 1),
            )
        ],
    )
    assert agent.invoke({"messages": messages})["messages"][0].content == "u1"

    agent2 = _agent(
        FakeChatModel([AIMessage(content="ok2")]),
        middleware=[
            SummarizationMiddleware(
                summary_model,
                trigger=[("messages", 100), ("messages", 3)],
                keep=("messages", 1),
            )
        ],
    )
    result2 = agent2.invoke({"messages": messages})
    assert "SUMMARY" in result2["messages"][0].content

    agent3 = _agent(
        FakeChatModel([AIMessage(content="ok3")]),
        middleware=[
            SummarizationMiddleware(
                summary_model,
                trigger={"messages": 3, "tokens": 10_000},
                keep=("messages", 1),
            )
        ],
    )
    result3 = agent3.invoke({"messages": messages})
    assert result3["messages"][0].content == "u1"


def test_summarization_safe_cutoff_preserves_tool_pairs() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    summary_model = FakeChatModel([AIMessage(content="SUMMARY")])
    agent = _agent(
        model,
        middleware=[
            SummarizationMiddleware(
                summary_model,
                trigger=("messages", 2),
                keep=("messages", 1),
            )
        ],
    )
    result = agent.invoke(
        {
            "messages": [
                HumanMessage("u1"),
                HumanMessage("u2"),
                AIMessage(content="", tool_calls=[{"id": "c1", "name": "add", "args": {}}]),
                ToolMessage(content="tool-result", tool_call_id="c1", name="add"),
            ]
        }
    )
    kinds = [type(m).__name__ for m in result["messages"]]
    assert kinds == ["HumanMessage", "AIMessage", "ToolMessage", "AIMessage"]
    assert result["messages"][0].content.startswith("Here is a summary")
    assert result["messages"][2].content == "tool-result"


def test_summarization_callable_and_async_summarizer() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    agent = _agent(
        model,
        middleware=[
            SummarizationMiddleware(
                model,
                trigger=("messages", 3),
                keep=("messages", 1),
                summarizer=lambda msgs: f"custom {len(msgs)}",
            )
        ],
    )
    result = agent.invoke(
        {
            "messages": [
                HumanMessage("u1"),
                HumanMessage("u2"),
                HumanMessage("u3"),
            ]
        }
    )
    assert "custom 2" in result["messages"][0].content

    @tool
    async def async_tool() -> str:
        """Async tool."""
        return "x"

    summary_model = FakeChatModel(
        [
            AIMessage(content="ASYNC SUMMARY"),
            AIMessage(content="ASYNC SUMMARY 2"),
        ]
    )
    model2 = FakeChatModel(
        [
            AIMessage(content="", tool_calls=[{"id": "c1", "name": "async_tool", "args": {}}]),
            AIMessage(content="done"),
        ]
    )
    agent2 = _agent(
        model2,
        [async_tool],
        middleware=[
            SummarizationMiddleware(
                summary_model,
                trigger=("messages", 3),
                keep=("messages", 1),
            )
        ],
    )

    async def run() -> dict[str, Any]:
        result: dict[str, Any] = await agent2.ainvoke(
            {
                "messages": [
                    HumanMessage("u1"),
                    HumanMessage("u2"),
                    HumanMessage("u3"),
                    HumanMessage("u4"),
                ]
            }
        )
        return result

    result2 = anyio.run(run)
    assert "ASYNC SUMMARY" in result2["messages"][0].content


def test_summarization_trim_and_validation() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    summary_model = FakeChatModel([AIMessage(content="S")])
    mw = SummarizationMiddleware(
        model,
        trigger=("messages", 2),
        keep=("messages", 1),
        summarizer=summary_model,
        trim_tokens_to_summarize=10,
    )
    agent = _agent(model, middleware=[mw])
    result = agent.invoke(
        {"messages": [HumanMessage("x" * 100), HumanMessage("y" * 100), HumanMessage("z")]}
    )
    # The trimmed summary input is shorter than the full history.
    prompt_messages = summary_model.calls[0]["messages"]
    assert "x" * 100 not in prompt_messages[-1].content
    assert result["messages"][0].content.startswith("Here is a summary")

    with pytest.raises(ValueError):
        SummarizationMiddleware(model, trigger=("messages", 0))
    with pytest.raises(ValueError):
        SummarizationMiddleware(model, trigger=("fraction", 1.5))
    with pytest.raises(ValueError):
        SummarizationMiddleware(model, keep=("messages", 0))
    with pytest.raises(ValueError):
        SummarizationMiddleware(model, trim_tokens_to_summarize=0)
    with pytest.raises(TypeError):
        SummarizationMiddleware(model, trigger="bad")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        SummarizationMiddleware(object())  # type: ignore[arg-type]


def test_summarization_adds_one_before_model_node() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    baseline = _agent(model)
    agent = _agent(
        model,
        middleware=[
            SummarizationMiddleware(model, trigger=("messages", 10)),
        ],
    )
    base_nodes = {node.id for node in baseline.get_graph().nodes}
    nodes = {node.id for node in agent.get_graph().nodes}
    assert nodes - base_nodes == {"before_model"}


# ---------------------------------------------------------------------------
# ContextEditingMiddleware / ClearToolUsesEdit
# ---------------------------------------------------------------------------


def _tool_history() -> list[BaseMessage]:
    return [
        HumanMessage("go"),
        AIMessage(content="", tool_calls=[{"id": "c1", "name": "echo", "args": {"x": 1}}]),
        ToolMessage(content="A" * 200, tool_call_id="c1", name="echo"),
        AIMessage(content="", tool_calls=[{"id": "c2", "name": "echo", "args": {"x": 2}}]),
        ToolMessage(content="B" * 200, tool_call_id="c2", name="echo"),
        AIMessage(content="", tool_calls=[{"id": "c3", "name": "echo", "args": {"x": 3}}]),
        ToolMessage(content="C" * 200, tool_call_id="c3", name="echo"),
    ]


def test_clear_tool_uses_clears_old_keeps_recent() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    agent = _agent(
        model,
        middleware=[
            ContextEditingMiddleware(
                edits=[ClearToolUsesEdit(trigger=10, keep=1)],
            )
        ],
    )
    agent.invoke({"messages": _tool_history()})
    sent = model.calls[0]["messages"]
    tool_messages = [m for m in sent if isinstance(m, ToolMessage)]
    assert [m.content for m in tool_messages] == ["[cleared]", "[cleared]", "C" * 200]
    assert tool_messages[0].response_metadata["context_editing"] == {
        "cleared": True,
        "strategy": "clear_tool_uses",
    }


def test_clear_tool_uses_exclude_tools_and_trigger_not_met() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    agent = _agent(
        model,
        middleware=[
            ContextEditingMiddleware(
                edits=[ClearToolUsesEdit(trigger=10, keep=0, exclude_tools=("echo",))],
            )
        ],
    )
    agent.invoke({"messages": _tool_history()})
    sent_tool = [m for m in model.calls[0]["messages"] if isinstance(m, ToolMessage)]
    assert [m.content for m in sent_tool] == ["A" * 200, "B" * 200, "C" * 200]

    model2 = FakeChatModel([AIMessage(content="ok")])
    agent2 = _agent(
        model2,
        middleware=[
            ContextEditingMiddleware(
                edits=[ClearToolUsesEdit(trigger=100_000, keep=0)],
            )
        ],
    )
    agent2.invoke({"messages": _tool_history()})
    sent_tool2 = [m for m in model2.calls[0]["messages"] if isinstance(m, ToolMessage)]
    assert sent_tool2[0].content == "A" * 200


def test_clear_tool_uses_clear_at_least_and_idempotence() -> None:
    messages = _tool_history()
    edit = ClearToolUsesEdit(trigger=10, keep=0, clear_at_least=1)
    count = lambda msgs: count_tokens_approximately(msgs)  # noqa: E731
    edited = list(messages)
    edit.apply(edited, count_tokens=count)
    first_tool = next(m for m in edited if isinstance(m, ToolMessage))
    assert first_tool.content == "[cleared]"
    cleared_metadata = first_tool.response_metadata
    # Already-cleared messages keep their marker and are skipped; clearing
    # resumes with the remaining candidates when still over trigger.
    edit.apply(edited, count_tokens=count)
    assert first_tool.content == "[cleared]"
    assert first_tool.response_metadata == cleared_metadata
    # A no-op edit (trigger not met) leaves the list untouched.
    snapshot = [m.model_dump() for m in edited]
    ClearToolUsesEdit(trigger=10_000_000, keep=0).apply(edited, count_tokens=count)
    assert [m.model_dump() for m in edited] == snapshot


def test_clear_tool_uses_clear_tool_inputs() -> None:
    messages = _tool_history()
    edit = ClearToolUsesEdit(trigger=10, keep=1, clear_tool_inputs=True)
    edited = list(messages)
    edit.apply(edited, count_tokens=count_tokens_approximately)
    ai_message = next(
        m
        for m in edited
        if isinstance(m, AIMessage) and m.tool_calls and m.tool_calls[0]["id"] == "c1"
    )
    assert ai_message.tool_calls[0]["args"] == {}
    assert ai_message.response_metadata["context_editing"]["cleared_tool_inputs"] == ["c1"]
    untouched = next(
        m
        for m in edited
        if isinstance(m, AIMessage) and m.tool_calls and m.tool_calls[0]["id"] == "c3"
    )
    assert untouched.tool_calls[0]["args"] == {"x": 3}


def test_context_editing_does_not_mutate_original_messages() -> None:
    original = _tool_history()
    original_tool_contents = [m.content for m in original if isinstance(m, ToolMessage)]
    mw = ContextEditingMiddleware(edits=[ClearToolUsesEdit(trigger=10, keep=0)])
    captured: list[ModelRequest] = []

    def handler(request: ModelRequest) -> AIMessage:
        captured.append(request)
        return AIMessage(content="ok")

    request = ModelRequest(messages=list(original), state={})
    mw.wrap_model_call(request, handler)
    assert [m.content for m in original if isinstance(m, ToolMessage)] == original_tool_contents
    sent_tools = [m for m in captured[0].messages if isinstance(m, ToolMessage)]
    assert all(m.content == "[cleared]" for m in sent_tools)


def test_context_editing_custom_counter_async_and_validation() -> None:
    seen: list[int] = []

    def counter(messages: Sequence[BaseMessage]) -> int:
        seen.append(len(messages))
        return len(messages)

    model = FakeChatModel([AIMessage(content="ok")])
    agent = _agent(
        model,
        middleware=[
            ContextEditingMiddleware(
                edits=[ClearToolUsesEdit(trigger=1, keep=0)],
                token_counter=counter,
            )
        ],
    )
    agent.invoke({"messages": _tool_history()})
    tool_messages = [m for m in model.calls[0]["messages"] if isinstance(m, ToolMessage)]
    assert all(m.content == "[cleared]" for m in tool_messages)
    assert seen  # custom counter used

    @tool
    async def async_echo(x: int) -> int:
        """Async echo."""
        return x

    model2 = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "async_echo", "args": {"x": 1}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent2 = _agent(
        model2,
        [async_echo],
        middleware=[ContextEditingMiddleware(edits=[ClearToolUsesEdit(trigger=1, keep=0)])],
    )

    async def run() -> dict[str, Any]:
        result: dict[str, Any] = await agent2.ainvoke({"messages": [HumanMessage("go")]})
        return result

    anyio.run(run)
    sent = model2.calls[1]["messages"]
    sent_tool = next(m for m in sent if isinstance(m, ToolMessage))
    assert sent_tool.content == "[cleared]"

    with pytest.raises(ValueError):
        ClearToolUsesEdit(trigger=0)
    with pytest.raises(ValueError):
        ClearToolUsesEdit(trigger=10, keep=-1)
    with pytest.raises(ValueError):
        ContextEditingMiddleware(token_count_method="bad")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Factory topology / node cost / state schema integration
# ---------------------------------------------------------------------------


def test_wrap_only_middleware_adds_no_nodes() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    baseline = {node.id for node in _agent(model).get_graph().nodes}
    wrap_only: list[AgentMiddleware] = [
        ModelRetryMiddleware(),
        ModelFallbackMiddleware(FakeChatModel([AIMessage(content="x")])),
        ContextEditingMiddleware(),
    ]
    for mw in wrap_only:
        nodes = {node.id for node in _agent(model, middleware=[mw]).get_graph().nodes}
        assert nodes == baseline


def test_hook_middleware_only_adds_overridden_hook_nodes() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    baseline = {node.id for node in _agent(model).get_graph().nodes}

    limit_nodes = {
        node.id
        for node in _agent(model, middleware=[ModelCallLimitMiddleware(run_limit=5)])
        .get_graph()
        .nodes
    }
    assert {"before_agent", "before_model", "after_model", "after_agent"} <= limit_nodes
    assert "before_model" not in baseline

    tool_limit_nodes = {
        node.id
        for node in _agent(model, [add], middleware=[ToolCallLimitMiddleware(run_limit=5)])
        .get_graph()
        .nodes
    }
    assert {"before_agent", "after_model", "after_agent"} <= tool_limit_nodes
    assert "before_model" not in tool_limit_nodes
    assert "tools" in tool_limit_nodes


def test_call_limit_with_custom_state_schema_missing_jump_to() -> None:
    class CustomState(TypedDict):
        messages: Any
        note: str

    model = FakeChatModel(
        [AIMessage(content="", tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}])]
    )
    agent = create_agent(
        model,
        [add],
        middleware=[ModelCallLimitMiddleware(run_limit=1)],
        state_schema=CustomState,
        goal_reviewer=DefaultGoalReviewer(),
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    assert "Model call limits exceeded" in result["messages"][-1].content


def test_agent_state_includes_jump_to_field() -> None:
    assert "jump_to" in AgentState.__annotations__
    assert "messages" in AgentState.__annotations__


def test_middleware_state_schema_merge_and_hook_order() -> None:
    events: list[str] = []

    class Recorder(AgentMiddleware):
        def before_agent(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any]:
            events.append("before_agent")
            return {"note": "started"}

        async def abefore_agent(
            self, state: Mapping[str, Any], runtime: Runtime
        ) -> dict[str, Any] | None:
            events.append("abefore_agent")
            return await super().abefore_agent(state, runtime)

    class NoteState(TypedDict):
        note: str

    class NoteMW(AgentMiddleware):
        state_schema = NoteState

    model = FakeChatModel([AIMessage(content="ok")])
    agent = _agent(model, middleware=[Recorder(), NoteMW()])
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert events == ["before_agent"]
    assert result["note"] == "started"


def test_typed_dict_state_schema_custom_update_persists_message_reducer() -> None:
    class Schema(TypedDict):
        messages: Any
        note: str

    class NoteMW(AgentMiddleware):
        def after_agent(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
            return {"note": "done"}

    model = FakeChatModel([AIMessage(content="ok")])
    agent = create_agent(
        model,
        middleware=[NoteMW()],
        state_schema=Schema,
        goal_reviewer=DefaultGoalReviewer(),
    )
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert result["note"] == "done"
    assert result["messages"][-1].content == "ok"


def test_middleware_async_pair_validation_for_builtins() -> None:
    @tool
    async def atool() -> str:
        """Async tool."""
        return "x"

    model = FakeChatModel(
        [
            AIMessage(content="", tool_calls=[{"id": "c1", "name": "atool", "args": {}}]),
            AIMessage(content="done"),
        ]
    )
    middlewares: list[AgentMiddleware] = [
        ModelRetryMiddleware(initial_delay=0),
        ToolRetryMiddleware(initial_delay=0),
        ModelFallbackMiddleware(FakeChatModel([AIMessage(content="fb")])),
        ModelCallLimitMiddleware(run_limit=5),
        ToolCallLimitMiddleware(run_limit=5),
        SummarizationMiddleware(model, trigger=("messages", 100)),
        ContextEditingMiddleware(),
    ]
    for mw in middlewares:
        agent = _agent(model, [atool], middleware=[mw])
        assert agent is not None


def test_merge_updates_dict_merging_for_multiple_tool_limits() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "c1", "name": "add", "args": {"a": 1, "b": 2}},
                    {"id": "c2", "name": "sub", "args": {"a": 3, "b": 1}},
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _agent(
        model,
        [add, sub],
        middleware=[
            ToolCallLimitMiddleware(tool_name="add", run_limit=1),
            ToolCallLimitMiddleware(tool_name="sub", run_limit=1),
        ],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert {m.content for m in tool_messages} == {"3", "2"}
