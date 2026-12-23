"""Differential scenarios for M3 middleware (Q92).

Verdicts (SAME / DIFF) match COMPAT.md §4 / §7 registrations verbatim.
Upstream anchors: langchain 1.7.x / langchain-core 1.9.x (see COMPAT.md
differential-baseline).  When the ``differential`` dependency group is not
installed the whole module skips (Q86): ``uv sync``.
"""

from __future__ import annotations

from typing import Any, cast

import pytest

pytest.importorskip(
    "langchain_core",
    reason="differential group not installed; run: uv sync",
)
pytest.importorskip(
    "langchain",
    reason="differential group not installed; run: uv sync",
)

from langchain.agents import create_agent as lc_create_agent  # noqa: E402
from langchain.agents.middleware import (  # noqa: E402
    ClearToolUsesEdit as LCClearToolUsesEdit,
)
from langchain.agents.middleware import (  # noqa: E402
    HumanInTheLoopMiddleware as LCHumanInTheLoopMiddleware,
)
from langchain.agents.middleware import (  # noqa: E402
    ModelCallLimitMiddleware as LCModelCallLimitMiddleware,
)
from langchain.agents.middleware import (  # noqa: E402
    ModelFallbackMiddleware as LCModelFallbackMiddleware,
)
from langchain.agents.middleware import (  # noqa: E402
    ModelRetryMiddleware as LCModelRetryMiddleware,
)
from langchain.agents.middleware import (  # noqa: E402
    PIIMiddleware as LCPIIMiddleware,
)
from langchain.agents.middleware import (  # noqa: E402
    SummarizationMiddleware as LCSummarizationMiddleware,
)
from langchain.agents.middleware import (  # noqa: E402
    TodoListMiddleware as LCTodoListMiddleware,
)
from langchain.agents.middleware import (  # noqa: E402
    ToolCallLimitMiddleware as LCToolCallLimitMiddleware,
)
from langchain.agents.middleware import (  # noqa: E402
    ToolRetryMiddleware as LCToolRetryMiddleware,
)
from langchain.agents.middleware import (  # noqa: E402
    ToolSearchMiddleware as LCToolSearchMiddleware,
)
from langchain_core.language_models import BaseChatModel as LCBaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage as LCAIMessage  # noqa: E402
from langchain_core.messages import HumanMessage as LCHumanMessage  # noqa: E402
from langchain_core.messages import ToolMessage as LCToolMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402
from langchain_core.tools import tool as lc_tool  # noqa: E402
from pydantic import Field, PrivateAttr  # noqa: E402

from freechain.agents import create_agent as fc_create_agent  # noqa: E402
from freechain.agents.middleware import (  # noqa: E402
    DEFAULT_TOOL_PLACEHOLDER as FC_DEFAULT_TOOL_PLACEHOLDER,
)
from freechain.agents.middleware import (  # noqa: E402
    ClearToolUsesEdit as FCClearToolUsesEdit,
)
from freechain.agents.middleware import (  # noqa: E402
    HumanInTheLoopMiddleware as FCHumanInTheLoopMiddleware,
)
from freechain.agents.middleware import (  # noqa: E402
    ModelCallLimitMiddleware as FCModelCallLimitMiddleware,
)
from freechain.agents.middleware import (  # noqa: E402
    ModelFallbackMiddleware as FCModelFallbackMiddleware,
)
from freechain.agents.middleware import (  # noqa: E402
    ModelRetryMiddleware as FCModelRetryMiddleware,
)
from freechain.agents.middleware import (  # noqa: E402
    PIIMiddleware as FCPIIMiddleware,
)
from freechain.agents.middleware import (  # noqa: E402
    SummarizationMiddleware as FCSummarizationMiddleware,
)
from freechain.agents.middleware import (  # noqa: E402
    TodoListMiddleware as FCTodoListMiddleware,
)
from freechain.agents.middleware import (  # noqa: E402
    ToolCallLimitMiddleware as FCToolCallLimitMiddleware,
)
from freechain.agents.middleware import (  # noqa: E402
    ToolRetryMiddleware as FCToolRetryMiddleware,
)
from freechain.agents.middleware import (  # noqa: E402
    ToolSearchMiddleware as FCToolSearchMiddleware,
)
from freechain.chat_models import FakeChatModel  # noqa: E402
from freechain.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402
from freechain.tools import tool as fc_tool  # noqa: E402


@lc_tool
def lc_add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


@fc_tool
def fc_add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


@lc_tool
def lc_flaky(x: int) -> int:
    """Always fails."""
    raise ValueError("kaput")


@fc_tool
def fc_flaky(x: int) -> int:
    """Always fails."""
    raise ValueError("kaput")


def _flaky_calls(prefix: str) -> list[dict[str, Any]]:
    return [{"name": f"{prefix}_flaky", "args": {"x": 1}, "id": "c1", "type": "tool_call"}]


class _LCScripted(LCBaseChatModel):
    """LangChain chat model replaying messages / raising exceptions."""

    responses: list[Any] = Field(default_factory=list)
    _seen: list[list[Any]] = PrivateAttr(default_factory=list)
    _kwargs_seen: list[dict[str, Any]] = PrivateAttr(default_factory=list)
    _bound_tools: list[Any] = PrivateAttr(default_factory=list)

    def bind_tools(self, tools: Any, **kwargs: Any) -> _LCScripted:
        self._bound_tools = list(tools)
        return self

    def __init__(self, responses: list[Any], **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.responses = list(responses)

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(
        self,
        messages: list[Any],
        stop: Any = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self._seen.append(list(messages))
        self._kwargs_seen.append(kwargs)
        item = self.responses.pop(0) if self.responses else LCAIMessage(content="done")
        if isinstance(item, Exception):
            raise item
        return ChatResult(generations=[ChatGeneration(message=item)])


def _fc_tool_calls(name: str = "fc_add") -> list[dict[str, Any]]:
    return [{"name": name, "args": {"a": 1, "b": 2}, "id": "c1", "type": "tool_call"}]


def _lc_tool_calls(name: str = "lc_add") -> list[dict[str, Any]]:
    return [{"name": name, "args": {"a": 1, "b": 2}, "id": "c1", "type": "tool_call"}]


# ---------------------------------------------------------------------------
# SAME scenarios
# ---------------------------------------------------------------------------


def test_model_retry_exhausted_continue_message_same() -> None:
    lc_model = _LCScripted([ValueError("boom"), ValueError("boom"), ValueError("boom")])
    fc_model = FakeChatModel([ValueError("boom"), ValueError("boom"), ValueError("boom")])
    lc_result = lc_create_agent(
        lc_model, middleware=[LCModelRetryMiddleware(max_retries=2, initial_delay=0)]
    ).invoke({"messages": [LCHumanMessage("hi")]})
    fc_result = fc_create_agent(
        fc_model, middleware=[FCModelRetryMiddleware(max_retries=2, initial_delay=0)]
    ).invoke({"messages": [HumanMessage("hi")]})
    expected = "Model call failed after 3 attempts with ValueError: boom"
    assert lc_result["messages"][-1].content == expected
    assert fc_result["messages"][-1].content == expected
    assert len(lc_model._seen) == 3
    assert len(fc_model.calls) == 3


def test_model_retry_transient_success_same() -> None:
    lc_model = _LCScripted([ValueError("x"), LCAIMessage(content="ok")])
    fc_model = FakeChatModel([ValueError("x"), AIMessage(content="ok")])
    lc_result = lc_create_agent(
        lc_model, middleware=[LCModelRetryMiddleware(max_retries=1, initial_delay=0)]
    ).invoke({"messages": [LCHumanMessage("hi")]})
    fc_result = fc_create_agent(
        fc_model, middleware=[FCModelRetryMiddleware(max_retries=1, initial_delay=0)]
    ).invoke({"messages": [HumanMessage("hi")]})
    assert lc_result["messages"][-1].content == "ok"
    assert fc_result["messages"][-1].content == "ok"


def test_tool_retry_failure_message_same() -> None:
    lc_model = _LCScripted(
        [
            LCAIMessage(content="", tool_calls=_flaky_calls("lc")),
            LCAIMessage(content="done"),
        ]
    )
    fc_model = FakeChatModel(
        [
            AIMessage(content="", tool_calls=_flaky_calls("fc")),
            AIMessage(content="done"),
        ]
    )
    lc_result = lc_create_agent(
        lc_model,
        [lc_flaky],
        middleware=[LCToolRetryMiddleware(max_retries=1, initial_delay=0)],
    ).invoke({"messages": [LCHumanMessage("go")]})
    fc_result = fc_create_agent(
        fc_model,
        [fc_flaky],
        middleware=[FCToolRetryMiddleware(max_retries=1, initial_delay=0)],
    ).invoke({"messages": [HumanMessage("go")]})
    lc_expected = (
        "Tool 'lc_flaky' failed after 2 attempts with ValueError: kaput. Please try again."
    )
    fc_expected = (
        "Tool 'fc_flaky' failed after 2 attempts with ValueError: kaput. Please try again."
    )
    lc_tool_msgs = [m for m in lc_result["messages"] if isinstance(m, LCToolMessage)]
    fc_tool_msgs = [m for m in fc_result["messages"] if isinstance(m, ToolMessage)]
    assert lc_tool_msgs[0].content == lc_expected
    assert fc_tool_msgs[0].content == fc_expected


def test_model_fallback_same() -> None:
    lc_primary = _LCScripted([RuntimeError("down")])
    lc_fallback = _LCScripted([LCAIMessage(content="fb")])
    fc_primary = FakeChatModel([RuntimeError("down")])
    fc_fallback = FakeChatModel([AIMessage(content="fb")])
    lc_result = lc_create_agent(
        lc_primary, middleware=[LCModelFallbackMiddleware(lc_fallback)]
    ).invoke({"messages": [LCHumanMessage("hi")]})
    fc_result = fc_create_agent(
        fc_primary, middleware=[FCModelFallbackMiddleware(fc_fallback)]
    ).invoke({"messages": [HumanMessage("hi")]})
    assert lc_result["messages"][-1].content == "fb"
    assert fc_result["messages"][-1].content == "fb"


def test_model_call_limit_end_message_same() -> None:
    lc_model = _LCScripted(
        [LCAIMessage(content="", tool_calls=_lc_tool_calls()), LCAIMessage(content="second")]
    )
    fc_model = FakeChatModel(
        [AIMessage(content="", tool_calls=_fc_tool_calls()), AIMessage(content="second")]
    )
    lc_result = lc_create_agent(
        lc_model,
        [lc_add],
        middleware=[LCModelCallLimitMiddleware(run_limit=1)],
    ).invoke({"messages": [LCHumanMessage("go")]})
    fc_result = fc_create_agent(
        fc_model,
        [fc_add],
        middleware=[FCModelCallLimitMiddleware(run_limit=1)],
    ).invoke({"messages": [HumanMessage("go")]})
    expected = "Model call limits exceeded: run limit (1/1)"
    assert lc_result["messages"][-1].content == expected
    assert fc_result["messages"][-1].content == expected


def test_tool_call_limit_continue_messages_same() -> None:
    calls = _lc_tool_calls() + [
        {"name": "lc_add", "args": {"a": 3, "b": 4}, "id": "c2", "type": "tool_call"}
    ]
    fc_calls = _fc_tool_calls() + [
        {"name": "fc_add", "args": {"a": 3, "b": 4}, "id": "c2", "type": "tool_call"}
    ]
    lc_model = _LCScripted([LCAIMessage(content="", tool_calls=calls), LCAIMessage(content="done")])
    fc_model = FakeChatModel(
        [AIMessage(content="", tool_calls=fc_calls), AIMessage(content="done")]
    )
    lc_result = lc_create_agent(
        lc_model,
        [lc_add],
        middleware=[LCToolCallLimitMiddleware(run_limit=1)],
    ).invoke({"messages": [LCHumanMessage("go")]})
    fc_result = fc_create_agent(
        fc_model,
        [fc_add],
        middleware=[FCToolCallLimitMiddleware(run_limit=1)],
    ).invoke({"messages": [HumanMessage("go")]})
    blocked = "Tool call limit exceeded. Do not make additional tool calls."
    lc_blocked = [
        m for m in lc_result["messages"] if isinstance(m, LCToolMessage) and m.status == "error"
    ]
    fc_blocked = [
        m for m in fc_result["messages"] if isinstance(m, ToolMessage) and m.status == "error"
    ]
    lc_success = [
        m for m in lc_result["messages"] if isinstance(m, LCToolMessage) and m.status == "success"
    ]
    fc_success = [
        m for m in fc_result["messages"] if isinstance(m, ToolMessage) and m.status == "success"
    ]
    assert [m.content for m in lc_blocked] == [blocked]
    assert [m.content for m in fc_blocked] == [blocked]
    assert [m.content for m in lc_success] == ["3"]
    assert [m.content for m in fc_success] == ["3"]


def test_summarization_prefix_same_and_metadata_diff() -> None:
    seed_lc = [LCHumanMessage(f"u{i}") for i in range(1, 6)]
    seed_fc = [HumanMessage(f"u{i}") for i in range(1, 6)]
    lc_summary_model = _LCScripted([LCAIMessage(content="SUMMARY")])
    fc_summary_model = FakeChatModel([AIMessage(content="SUMMARY")])
    lc_model = _LCScripted([LCAIMessage(content="after")])
    fc_model = FakeChatModel([AIMessage(content="after")])
    lc_result = lc_create_agent(
        lc_model,
        middleware=[
            LCSummarizationMiddleware(
                lc_summary_model, trigger=("messages", 3), keep=("messages", 2)
            )
        ],
    ).invoke(cast(Any, {"messages": seed_lc}))
    fc_result = fc_create_agent(
        fc_model,
        middleware=[
            FCSummarizationMiddleware(
                fc_summary_model, trigger=("messages", 3), keep=("messages", 2)
            )
        ],
    ).invoke({"messages": seed_fc})
    expected_prefix = "Here is a summary of the conversation to date:\n\n"
    assert lc_result["messages"][0].content == expected_prefix + "SUMMARY"
    assert fc_result["messages"][0].content == expected_prefix + "SUMMARY"
    # Registered DIFF detail: provenance metadata key differs.
    assert lc_result["messages"][0].additional_kwargs.get("lc_source") == "summarization"
    assert fc_result["messages"][0].additional_kwargs.get("freechain_source") == "summarization"
    assert lc_result["messages"][0].additional_kwargs != fc_result["messages"][0].additional_kwargs


def test_clear_tool_uses_placeholder_and_apply_same() -> None:
    assert LCClearToolUsesEdit().placeholder == FC_DEFAULT_TOOL_PLACEHOLDER == "[cleared]"

    def counter(messages: Any) -> int:
        return 10_000

    lc_edit = LCClearToolUsesEdit(trigger=1, keep=0)
    fc_edit = FCClearToolUsesEdit(trigger=1, keep=0)

    lc_messages: list[Any] = [
        LCAIMessage(content="", tool_calls=[{"name": "x", "args": {}, "id": "c1"}]),
        LCToolMessage(content="result", tool_call_id="c1"),
    ]
    lc_edit.apply(lc_messages, count_tokens=counter)
    fc_messages = [
        AIMessage(content="", tool_calls=[{"name": "x", "args": {}, "id": "c1"}]),
        ToolMessage(content="result", tool_call_id="c1"),
    ]
    fc_edit.apply(fc_messages, count_tokens=counter)
    assert [m.content for m in lc_messages] == [m.content for m in fc_messages]
    assert fc_messages[1].content == "[cleared]"


def test_pii_input_redaction_same() -> None:
    lc_model = _LCScripted([LCAIMessage(content="ok")])
    fc_model = FakeChatModel([AIMessage(content="ok")])
    lc_create_agent(lc_model, middleware=[LCPIIMiddleware("email", strategy="redact")]).invoke(
        {"messages": [LCHumanMessage("mail me at a@b.com")]}
    )
    fc_create_agent(fc_model, middleware=[FCPIIMiddleware("email", strategy="redact")]).invoke(
        {"messages": [HumanMessage("mail me at a@b.com")]}
    )
    lc_seen = str(lc_model._seen[0][-1].content)
    fc_seen = str(fc_model.calls[0]["messages"][-1].content)
    assert lc_seen == fc_seen == "mail me at [REDACTED_EMAIL]"


def test_todo_parallel_guard_message_same() -> None:
    todo_calls = [
        {
            "name": "write_todos",
            "args": {"todos": [{"content": "a", "status": "pending"}]},
            "id": "t1",
            "type": "tool_call",
        },
        {
            "name": "write_todos",
            "args": {"todos": [{"content": "b", "status": "pending"}]},
            "id": "t2",
            "type": "tool_call",
        },
    ]
    lc_model = _LCScripted(
        [LCAIMessage(content="", tool_calls=todo_calls), LCAIMessage(content="done")]
    )
    fc_model = FakeChatModel(
        [AIMessage(content="", tool_calls=todo_calls), AIMessage(content="done")]
    )
    lc_result = lc_create_agent(lc_model, middleware=[LCTodoListMiddleware()]).invoke(
        {"messages": [LCHumanMessage("go")]}
    )
    fc_result = fc_create_agent(fc_model, middleware=[FCTodoListMiddleware()]).invoke(
        {"messages": [HumanMessage("go")]}
    )
    expected = (
        "Error: The `write_todos` tool should never be called multiple times "
        "in parallel. Please call it only once per model invocation to update "
        "the todo list."
    )
    lc_errors = [
        m for m in lc_result["messages"] if isinstance(m, LCToolMessage) and m.status == "error"
    ]
    fc_errors = [
        m for m in fc_result["messages"] if isinstance(m, ToolMessage) and m.status == "error"
    ]
    assert len(lc_errors) == 2
    assert len(fc_errors) == 2
    assert [m.content for m in lc_errors] == [expected, expected]
    assert [m.content for m in fc_errors] == [expected, expected]


def test_tool_search_initial_visibility_same() -> None:
    lc_model = _LCScripted([LCAIMessage(content="done")])
    fc_model = FakeChatModel([AIMessage(content="done")])
    lc_create_agent(
        lc_model,
        [lc_add],
        middleware=[LCToolSearchMiddleware(searchable_tools=["lc_add"])],
    ).invoke({"messages": [LCHumanMessage("go")]})
    fc_create_agent(
        fc_model,
        [fc_add],
        middleware=[FCToolSearchMiddleware(searchable_tools=["fc_add"])],
    ).invoke({"messages": [HumanMessage("go")]})
    lc_bound = {getattr(t, "name", None) for t in lc_model._bound_tools}
    fc_bound = {
        schema["function"]["name"] for schema in fc_model.calls[0]["kwargs"].get("tools", [])
    }
    assert lc_bound == {"tool_search"}
    assert fc_bound == {"tool_search"}


# ---------------------------------------------------------------------------
# DIFF scenarios
# ---------------------------------------------------------------------------


def test_tool_search_result_format_diff() -> None:
    lc_model = _LCScripted(
        [
            LCAIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "tool_search",
                        "args": {"query": "add"},
                        "id": "s1",
                        "type": "tool_call",
                    }
                ],
            ),
            LCAIMessage(content="done"),
        ]
    )
    fc_model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "tool_search",
                        "args": {"query": "add"},
                        "id": "s1",
                        "type": "tool_call",
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    lc_result = lc_create_agent(
        lc_model,
        [lc_add],
        middleware=[LCToolSearchMiddleware(searchable_tools=["lc_add"])],
    ).invoke({"messages": [LCHumanMessage("go")]})
    fc_result = fc_create_agent(
        fc_model,
        [fc_add],
        middleware=[FCToolSearchMiddleware(searchable_tools=["fc_add"])],
    ).invoke({"messages": [HumanMessage("go")]})
    lc_content = str(
        next(
            m.content
            for m in lc_result["messages"]
            if isinstance(m, LCToolMessage) and m.tool_call_id == "s1"
        )
    )
    fc_content = str(
        next(
            m.content
            for m in fc_result["messages"]
            if isinstance(m, ToolMessage) and m.tool_call_id == "s1"
        )
    )
    assert "Matching tools" in fc_content
    assert lc_content != fc_content


def test_hitl_api_shape_diff() -> None:
    # LangChain exposes batched / per-call interrupt modes; freechain is
    # per-call only (registered DIFF: API shape).
    lc_mw = LCHumanInTheLoopMiddleware({"lc_add": True}, interrupt_mode="batched")
    assert lc_mw is not None
    with pytest.raises(TypeError):
        FCHumanInTheLoopMiddleware({"fc_add": True}, interrupt_mode="batched")  # type: ignore[call-arg]


def test_harness_factory_diff() -> None:
    import langchain.agents as lc_agents

    import freechain.agents as fc_agents

    assert not hasattr(lc_agents, "create_harness_agent")
    assert hasattr(fc_agents, "create_harness_agent")
