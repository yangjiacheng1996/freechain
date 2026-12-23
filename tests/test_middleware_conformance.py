"""Conformance tests for M3 built-in middleware (sync/async parity).

Every built-in middleware must behave equivalently in a synchronous agent and
in an asynchronous agent (the async graph is forced by using an async tool).
These tests are the reusable conformance suite for middleware components.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

import anyio
import pytest
from freegraph.contracts import Command, Store
from freegraph.persistence import AsyncSqliteSaver, InMemoryStore, MemorySaver

from freechain.agents import (
    AgentMiddleware,
    DefaultGoalReviewer,
    create_agent,
    create_harness_agent,
)
from freechain.agents.middleware import (
    ClearToolUsesEdit,
    ContextEditingMiddleware,
    FilesystemFileSearchMiddleware,
    FilesystemMiddleware,
    HumanInTheLoopMiddleware,
    LLMToolSelectorMiddleware,
    MCPToolAdapter,
    MemoryMiddleware,
    ModelCallLimitMiddleware,
    ModelFallbackMiddleware,
    ModelRetryMiddleware,
    PIIMiddleware,
    ShellToolMiddleware,
    SkillsAdapter,
    SkillsMiddleware,
    SubAgentMiddleware,
    SubAgentSpec,
    SummarizationMiddleware,
    TodoListMiddleware,
    ToolCallLimitMiddleware,
    ToolRetryMiddleware,
    ToolSearchMiddleware,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.persistence import register_message_types
from freechain.tools import Tool, tool


@tool
async def async_tool() -> str:
    """Forces an async agent graph."""
    return "async-ok"


@tool
def sync_tool() -> str:
    """Synchronous tool used by HITL conformance."""
    return "sync-ok"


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
    store: Store | None = None,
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
            store=store,
        )

        async def run() -> dict[str, Any]:
            return await agent.ainvoke({"messages": list(messages)})

        return anyio.run(run)
    agent = create_agent(
        model,
        tools or (),
        middleware=middleware,
        goal_reviewer=DefaultGoalReviewer(),
        store=store,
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


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_todo_list(async_mode: bool) -> None:
    todos = [{"content": "step", "status": "in_progress"}]
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "t1", "name": "write_todos", "args": {"todos": todos}}],
            ),
            AIMessage(content="done"),
        ]
    )
    result = _invoke(
        model,
        [TodoListMiddleware()],
        [HumanMessage("plan")],
        async_mode=async_mode,
    )
    assert result["todos"] == todos
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_pii(async_mode: bool) -> None:
    if async_mode:

        @tool
        async def leak() -> str:
            """Async leak."""
            return "leak@example.com"

    else:

        @tool
        def leak() -> str:
            """Sync leak."""
            return "leak@example.com"

    model = FakeChatModel(
        [
            AIMessage(content="", tool_calls=[{"id": "c1", "name": "leak", "args": {}}]),
            AIMessage(content="answer secret@example.com"),
        ]
    )
    result = _invoke(
        model,
        [
            PIIMiddleware(
                "email",
                strategy="redact",
                apply_to_input=True,
                apply_to_output=True,
                apply_to_tool_results=True,
            )
        ],
        [HumanMessage("mail input@example.com")],
        async_mode=async_mode,
        tools=[leak],
    )
    assert result["messages"][0].content == "mail [REDACTED_EMAIL]"
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "[REDACTED_EMAIL]"
    assert result["messages"][-1].content == "answer [REDACTED_EMAIL]"


def test_conformance_hitl_sync() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "sync_tool", "args": {}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(
        model,
        [sync_tool],
        middleware=[HumanInTheLoopMiddleware({"sync_tool": True})],
        checkpointer=MemorySaver(),
        goal_reviewer=DefaultGoalReviewer(),
    )
    cfg = {"configurable": {"thread_id": "hitl-sync"}}
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    state = agent.get_state(cfg)
    assert state is not None and len(state.interrupts) == 1
    result = agent.invoke(Command(resume="approve"), config=cfg)
    assert result["messages"][-1].content == "done"


def test_conformance_hitl_async() -> None:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    saver = register_message_types(AsyncSqliteSaver(conn))
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "async_tool", "args": {}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(
        model,
        [async_tool],
        middleware=[HumanInTheLoopMiddleware({"async_tool": True})],
        checkpointer=saver,
        goal_reviewer=DefaultGoalReviewer(),
    )
    cfg = {"configurable": {"thread_id": "hitl-async"}}

    async def run() -> dict[str, Any]:
        await agent.ainvoke({"messages": [HumanMessage("go")]}, config=cfg)
        state = await agent.aget_state(cfg)
        assert state is not None and len(state.interrupts) == 1
        result: dict[str, Any] = await agent.ainvoke(Command(resume="approve"), config=cfg)
        return result

    result = anyio.run(run)
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_tool_selector(async_mode: bool) -> None:
    selector = FakeChatModel([AIMessage(content='{"tools": ["sync_tool"]}')])
    model = FakeChatModel([AIMessage(content="done")])
    result = _invoke(
        model,
        [LLMToolSelectorMiddleware(model=selector)],
        [HumanMessage("use sync tool")],
        async_mode=async_mode,
        tools=[sync_tool],
    )
    assert result["messages"][-1].content == "done"
    bound = model.calls[0]["kwargs"]["tools"]
    assert [schema["function"]["name"] for schema in bound] == ["sync_tool"]


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_file_search(async_mode: bool, tmp_path: Path) -> None:
    (tmp_path / "sample.py").write_text("print('hello')\n")
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "glob_search", "args": {"pattern": "**/*.py"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    result = _invoke(
        model,
        [FilesystemFileSearchMiddleware(root_path=str(tmp_path))],
        [HumanMessage("find files")],
        async_mode=async_mode,
    )
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert "/sample.py" in tool_message.content
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_subagent(async_mode: bool) -> None:
    sub_model = FakeChatModel([AIMessage(content="sub ok")])
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "task",
                        "args": {"subagent_type": "helper", "description": "go"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    result = _invoke(
        model,
        [SubAgentMiddleware([SubAgentSpec(name="helper", description="helps", model=sub_model)])],
        [HumanMessage("delegate")],
        async_mode=async_mode,
    )
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "sub ok"
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_skills(async_mode: bool, tmp_path: Path) -> None:
    skill_dir = tmp_path / "math"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        "---\nname: math\ndescription: do math\n---\nUse add.\n", encoding="utf-8"
    )
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "s1", "name": "load_skill", "args": {"name": "math"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    result = _invoke(
        model,
        [SkillsMiddleware(tmp_path)],
        [HumanMessage("do math")],
        async_mode=async_mode,
    )
    assert "## Skills" in str(model.calls[0]["messages"][0].content)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "Use add."
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_filesystem(async_mode: bool, tmp_path: Path) -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "c1",
                        "name": "write_file",
                        "args": {"path": "/a.txt", "content": "hello"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "c2", "name": "read_file", "args": {"path": "/a.txt"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    result = _invoke(
        model,
        [FilesystemMiddleware(str(tmp_path))],
        [HumanMessage("write and read")],
        async_mode=async_mode,
    )
    messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [m.status for m in messages] == ["success", "success"]
    assert messages[1].content == "hello"
    assert (tmp_path / "a.txt").read_text() == "hello"
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_memory(async_mode: bool) -> None:
    store = cast(Store, InMemoryStore())
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m1",
                        "name": "write_memory",
                        "args": {"key": "k", "content": "remembered"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "m2", "name": "read_memory", "args": {"key": "k"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    result = _invoke(
        model,
        [MemoryMiddleware()],
        [HumanMessage("remember")],
        async_mode=async_mode,
        store=store,
    )
    messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert messages[0].content == "Stored memory 'k'."
    assert messages[1].content == "remembered"
    assert result["messages"][-1].content == "done"
    assert store.get(("memories",), "k") is not None


class _ConformanceMcpTransport:
    def request(
        self, method: str, params: Mapping[str, Any] | None, request_id: int
    ) -> Mapping[str, Any]:
        if method == "initialize":
            result: Any = {"protocolVersion": "2025-03-26", "capabilities": {}}
        elif method == "tools/list":
            result = {
                "tools": [
                    {
                        "name": "echo",
                        "description": "Echo text",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"text": {"type": "string"}},
                            "required": ["text"],
                        },
                    }
                ]
            }
        elif method == "tools/call":
            assert params is not None
            result = {"content": [{"type": "text", "text": "echo:" + params["arguments"]["text"]}]}
        else:
            result = {}
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def notify(self, method: str, params: Mapping[str, Any] | None = None) -> None:
        return None


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_mcp_adapter(async_mode: bool) -> None:
    tools = MCPToolAdapter(transport=_ConformanceMcpTransport()).tools()
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "echo", "args": {"text": "hi"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    result = _invoke(
        model,
        [],
        [HumanMessage("call mcp")],
        async_mode=async_mode,
        tools=tools,
    )
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "echo:hi"
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_skills_adapter(async_mode: bool, tmp_path: Path) -> None:
    skill_dir = tmp_path / "math"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        "---\nname: math\ndescription: do math\n---\nUse add.\n", encoding="utf-8"
    )
    tools = SkillsAdapter(tmp_path).tools()
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "s1", "name": "math", "args": {}}],
            ),
            AIMessage(content="done"),
        ]
    )
    result = _invoke(
        model,
        [],
        [HumanMessage("use math")],
        async_mode=async_mode,
        tools=tools,
    )
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "Use add."
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_harness_factory(async_mode: bool, tmp_path: Path) -> None:
    (tmp_path / "sample.py").write_text("print('hello')\n")
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "glob_search", "args": {"pattern": "**/*.py"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    tool = [async_tool] if async_mode else [sync_tool]
    agent = create_harness_agent(
        model,
        tool,
        root_path=tmp_path,
        goal_reviewer=DefaultGoalReviewer(),
    )
    if async_mode:

        async def run() -> dict[str, Any]:
            result: dict[str, Any] = await agent.ainvoke({"messages": [HumanMessage("find")]})
            return result

        result = anyio.run(run)
    else:
        result = agent.invoke({"messages": [HumanMessage("find")]})
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert "/sample.py" in tool_message.content
    assert result["messages"][-1].content == "done"


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_tool_search(async_mode: bool) -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "s1", "name": "tool_search", "args": {"query": "sync tool"}}],
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "sync_tool", "args": {}}],
            ),
            AIMessage(content="done"),
        ]
    )
    result = _invoke(
        model,
        [ToolSearchMiddleware(searchable_tools=["sync_tool"])],
        [HumanMessage("find and call")],
        async_mode=async_mode,
        tools=[sync_tool],
    )
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages[-1].content == "sync-ok"
    assert result["messages"][-1].content == "done"
    assert result["tool_search_loaded"] == ["sync_tool"]


@pytest.mark.parametrize("async_mode", [False, True])
def test_conformance_shell(async_mode: bool) -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "c1",
                        "name": "run_background_command",
                        "args": {"command": "echo shell-conformance"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "w1",
                        "name": "wait_background_command",
                        "args": {"command": "echo shell-conformance"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(
        model,
        middleware=[ShellToolMiddleware(allowed_prefixes=["echo"])],
        goal_reviewer=DefaultGoalReviewer(),
    )
    if async_mode:

        async def run() -> dict[str, Any]:
            result: dict[str, Any] = await agent.ainvoke({"messages": [HumanMessage("run")]})
            return result

        result = anyio.run(run)
    else:
        result = agent.invoke({"messages": [HumanMessage("run")]})
    contents = [str(m.content) for m in result["messages"] if isinstance(m, ToolMessage)]
    assert any("shell-conformance" in c for c in contents)
    assert not any(c.startswith("Background command started") for c in contents)
    assert result["messages"][-1].content == "done"
