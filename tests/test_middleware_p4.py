"""Contract tests for M3 P4 built-in middleware: SubAgent, Skills, Filesystem, Memory."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import anyio
import pytest
from freegraph.contracts import Store
from freegraph.persistence import InMemoryStore

from freechain.agents import DefaultGoalReviewer, Runtime, create_agent
from freechain.agents.middleware import (
    FilesystemMiddleware,
    MemoryMiddleware,
    SkillsMiddleware,
    SubAgentMiddleware,
    SubAgentSpec,
    TodoListMiddleware,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.tools import Tool, ToolException, tool


@tool
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


@tool
def sub(a: int, b: int) -> int:
    """Subtract two numbers."""
    return a - b


def _tool_messages(result: Mapping[str, Any]) -> list[ToolMessage]:
    return [m for m in result["messages"] if isinstance(m, ToolMessage)]


def _store() -> Store:
    return cast(Store, InMemoryStore())


# ---------------------------------------------------------------------------
# SubAgentMiddleware
# ---------------------------------------------------------------------------


def test_subagent_task_tool_runs_isolated_agent() -> None:
    sub_model = FakeChatModel([AIMessage(content="sub answer")])
    main_model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "task",
                        "args": {"subagent_type": "helper", "description": "compute 1+2"},
                    }
                ],
            ),
            AIMessage(content="main done"),
        ]
    )
    mw = SubAgentMiddleware(
        [
            SubAgentSpec(
                name="helper",
                description="helps with math",
                model=sub_model,
                tools=[add],
                system_prompt="SUB PROMPT",
            )
        ]
    )
    agent = create_agent(main_model, middleware=[mw])
    result = agent.invoke({"messages": [HumanMessage("main question")]})
    messages = _tool_messages(result)
    assert [m.content for m in messages] == ["sub answer"]
    assert result["messages"][-1].content == "main done"
    sub_call = sub_model.calls[0]
    assert [m.content for m in sub_call["messages"]] == ["SUB PROMPT", "compute 1+2"]
    assert [s["function"]["name"] for s in sub_call["kwargs"]["tools"]] == ["add"]


def test_subagent_default_single_subagent_and_caching() -> None:
    sub_model = FakeChatModel([AIMessage(content="one"), AIMessage(content="two")])
    main_model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "t1", "name": "task", "args": {"description": "first"}}],
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "t2", "name": "task", "args": {"description": "second"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    mw = SubAgentMiddleware([{"name": "solo", "description": "only one", "model": sub_model}])
    agent = create_agent(main_model, middleware=[mw])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    assert [m.content for m in _tool_messages(result)] == ["one", "two"]
    assert len(mw._agents) == 1
    assert len(sub_model.calls) == 2


def test_subagent_errors_unknown_and_missing_type() -> None:
    sub_model = FakeChatModel([])
    main_model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "t1", "name": "task", "args": {"description": "x"}}],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t2",
                        "name": "task",
                        "args": {"description": "x", "subagent_type": "bogus"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    mw = SubAgentMiddleware(
        [
            SubAgentSpec(name="a", description="A", model=sub_model),
            SubAgentSpec(name="b", description="B", model=sub_model),
        ]
    )
    agent = create_agent(main_model, middleware=[mw])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    messages = _tool_messages(result)
    assert [m.status for m in messages] == ["error", "error"]
    assert "subagent_type is required" in str(messages[0].content)
    assert "unknown subagent" in str(messages[1].content)


def test_subagent_subagent_middleware_and_validation() -> None:
    sub_model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "write_todos",
                        "args": {"todos": [{"content": "x", "status": "pending"}]},
                    }
                ],
            ),
            AIMessage(content="planned"),
        ]
    )
    main_model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "task",
                        "args": {"subagent_type": "planner", "description": "plan"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    mw = SubAgentMiddleware(
        [
            SubAgentSpec(
                name="planner",
                description="plans",
                model=sub_model,
                middleware=[TodoListMiddleware()],
            )
        ]
    )
    agent = create_agent(main_model, middleware=[mw])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    assert _tool_messages(result)[0].content == "planned"
    assert any(
        s["function"]["name"] == "write_todos" for s in sub_model.calls[0]["kwargs"]["tools"]
    )

    with pytest.raises(ValueError, match="duplicate subagent"):
        SubAgentMiddleware(
            [
                SubAgentSpec(name="x", description="x", model=sub_model),
                SubAgentSpec(name="x", description="y", model=sub_model),
            ]
        )
    with pytest.raises(ValueError):
        SubAgentMiddleware([SubAgentSpec(name="", description="x", model=sub_model)])
    with pytest.raises(ValueError):
        SubAgentMiddleware([SubAgentSpec(name="x", description="", model=sub_model)])
    with pytest.raises(TypeError):
        SubAgentMiddleware([object()])  # type: ignore[list-item]

    empty = SubAgentMiddleware([])
    assert empty.tools == ()


def test_subagent_tool_schema_hides_injected_args() -> None:
    mw = SubAgentMiddleware([SubAgentSpec(name="a", description="A", model=FakeChatModel([]))])
    schema = mw.tools[0].args_schema.model_json_schema()
    assert set(schema["properties"]) == {"description", "subagent_type"}


# ---------------------------------------------------------------------------
# SkillsMiddleware
# ---------------------------------------------------------------------------


def _write_skill(root: Path, folder: str, name: str, description: str, body: str) -> None:
    skill_dir = root / folder
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n{body}\n",
        encoding="utf-8",
    )


def test_skills_scan_prompt_and_load_tool(tmp_path: Path) -> None:
    _write_skill(tmp_path, "math", "math", "do math", "Use add for sums.")
    _write_skill(tmp_path, "writer", "writer", "write docs", "Write clearly.")
    mw = SkillsMiddleware(str(tmp_path))
    assert list(mw.skills) == ["math", "writer"]
    assert mw.skills["math"].body == "Use add for sums."
    assert mw.skills["math"].description == "do math"

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "s1", "name": "load_skill", "args": {"name": "math"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, middleware=[mw])
    result = agent.invoke({"messages": [HumanMessage("help with math")]})
    prompt = model.calls[0]["messages"][0].content
    assert "## Skills" in prompt
    assert "- math: do math" in prompt
    assert "- writer: write docs" in prompt
    assert _tool_messages(result)[0].content == "Use add for sums."
    assert result["messages"][-1].content == "done"
    assert [s["function"]["name"] for s in model.calls[0]["kwargs"]["tools"]] == ["load_skill"]


def test_skills_root_skill_custom_tool_and_unknown_skill(tmp_path: Path) -> None:
    (tmp_path / "SKILL.md").write_text(
        "---\nname: root_skill\ndescription: root\n---\nRoot body.\n", encoding="utf-8"
    )
    mw = SkillsMiddleware(tmp_path, tool_name="open_skill")
    assert list(mw.skills) == ["root_skill"]

    tool_obj = mw.tools[0]
    assert tool_obj.name == "open_skill"
    assert tool_obj.invoke({"name": "root_skill"}) == "Root body."
    with pytest.raises(ToolException, match="not found"):
        tool_obj.invoke({"name": "missing"})

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "s1", "name": "open_skill", "args": {"name": "nope"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, middleware=[mw])
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert _tool_messages(result)[0].status == "error"
    assert "not found" in str(_tool_messages(result)[0].content)


def test_skills_hot_reload(tmp_path: Path) -> None:
    _write_skill(tmp_path, "a", "alpha", "first", "Alpha body.")
    mw = SkillsMiddleware(tmp_path)
    assert list(mw.skills) == ["alpha"]
    _write_skill(tmp_path, "b", "beta", "second", "Beta body.")
    assert list(mw.skills) == ["alpha", "beta"]

    _write_skill(tmp_path, "a", "alpha", "updated", "Alpha updated.")
    assert mw.skills["alpha"].description == "updated"
    assert mw.skills["alpha"].body == "Alpha updated."


def test_skills_errors_and_empty_dir(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="skill directory not found"):
        SkillsMiddleware(tmp_path / "missing")
    with pytest.raises(ValueError):
        SkillsMiddleware([])

    _write_skill(tmp_path, "dup1", "dup", "one", "body")
    _write_skill(tmp_path, "dup2", "dup", "two", "body")
    with pytest.raises(ValueError, match="duplicate skill name"):
        _ = SkillsMiddleware(tmp_path).skills

    bad_root = tmp_path / "bad"
    bad_dir = bad_root / "broken"
    bad_dir.mkdir(parents=True)
    (bad_dir / "SKILL.md").write_text("---\nname: x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing closing"):
        _ = SkillsMiddleware(bad_root).skills

    bad_line_dir = bad_root / "bad_line"
    bad_line_dir.mkdir()
    (bad_line_dir / "SKILL.md").write_text("---\nnot a key value\n---\nbody\n", encoding="utf-8")
    with pytest.raises(ValueError, match="frontmatter line"):
        _ = SkillsMiddleware(bad_root).skills

    empty = tmp_path / "empty"
    empty.mkdir()
    mw = SkillsMiddleware(empty)
    assert mw.skills == {}
    request = None
    assert mw.dynamic_prompt({}, Runtime()) is None
    assert request is None


def test_skills_adds_no_nodes() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    baseline = {n.id for n in create_agent(model).get_graph().nodes}
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        nodes = {
            n.id for n in create_agent(model, middleware=[SkillsMiddleware(d)]).get_graph().nodes
        }
    assert nodes - baseline == {"tools"}


# ---------------------------------------------------------------------------
# FilesystemMiddleware
# ---------------------------------------------------------------------------


def _fs_tools(mw: FilesystemMiddleware) -> dict[str, Tool]:
    return {tool.name: tool for tool in mw.tools}


def test_filesystem_write_read_edit_ls(tmp_path: Path) -> None:
    mw = FilesystemMiddleware(str(tmp_path))
    tools = _fs_tools(mw)
    assert list(tools) == [
        "ls",
        "read_file",
        "write_file",
        "edit_file",
        "delete_file",
        "move_file",
        "apply_patch",
    ]
    assert tools["write_file"].invoke({"path": "dir/a.txt", "content": "one\ntwo\n"}) == (
        "Wrote 8 characters to /dir/a.txt"
    )
    assert tools["read_file"].invoke({"path": "/dir/a.txt"}) == "one\ntwo\n"
    assert tools["read_file"].invoke({"path": "/dir/a.txt", "offset": 1, "limit": 1}) == "two"
    assert tools["ls"].invoke({}) == "/dir/"
    assert tools["ls"].invoke({"path": "dir"}) == "/dir/a.txt"
    assert (
        tools["edit_file"].invoke({"path": "/dir/a.txt", "old_string": "two", "new_string": "TWO"})
        == "Edited /dir/a.txt (1 replacement(s))"
    )
    assert tools["read_file"].invoke({"path": "/dir/a.txt"}) == "one\nTWO\n"


def test_filesystem_edit_errors_and_replace_all(tmp_path: Path) -> None:
    target = tmp_path / "a.txt"
    target.write_text("x x x", encoding="utf-8")
    tools = _fs_tools(FilesystemMiddleware(str(tmp_path)))
    edit = tools["edit_file"]
    with pytest.raises(ToolException, match="occurs 3 times"):
        edit.invoke({"path": "/a.txt", "old_string": "x", "new_string": "y"})
    assert target.read_text() == "x x x"
    assert (
        edit.invoke({"path": "/a.txt", "old_string": "x", "new_string": "y", "replace_all": True})
        == "Edited /a.txt (3 replacement(s))"
    )
    assert target.read_text() == "y y y"
    with pytest.raises(ToolException, match="not found"):
        edit.invoke({"path": "/a.txt", "old_string": "zzz", "new_string": "q"})
    with pytest.raises(ToolException, match="must not be empty"):
        edit.invoke({"path": "/a.txt", "old_string": "", "new_string": "q"})
    with pytest.raises(ToolException, match="File not found"):
        edit.invoke({"path": "/missing.txt", "old_string": "a", "new_string": "b"})


def test_filesystem_read_errors_slice_and_read_only(tmp_path: Path) -> None:
    (tmp_path / "bin.dat").write_bytes(b"\xff\xfe\x00")
    tools = _fs_tools(FilesystemMiddleware(str(tmp_path)))
    with pytest.raises(ToolException, match="UTF-8"):
        tools["read_file"].invoke({"path": "/bin.dat"})
    with pytest.raises(ToolException, match="File not found"):
        tools["read_file"].invoke({"path": "/missing"})
    with pytest.raises(ToolException, match="offset"):
        tools["read_file"].invoke({"path": "/bin.dat", "offset": -1})
    with pytest.raises(ToolException, match="Not a directory"):
        tools["ls"].invoke({"path": "/bin.dat"})
    with pytest.raises(ToolException, match="Path not found"):
        tools["ls"].invoke({"path": "/nope"})

    read_only = FilesystemMiddleware(str(tmp_path), read_only=True)
    assert [tool.name for tool in read_only.tools] == ["ls", "read_file"]


def test_filesystem_path_traversal_and_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    try:
        (root / "link.txt").symlink_to(outside)
    except OSError:  # pragma: no cover
        pytest.skip("symlinks unavailable")
    tools = _fs_tools(FilesystemMiddleware(str(root)))
    for bad in ("/../outside.txt", "/~", "~", "/a/../../outside.txt"):
        with pytest.raises(ToolException):
            tools["read_file"].invoke({"path": bad})
    with pytest.raises(ToolException, match="outside|Outside"):
        tools["read_file"].invoke({"path": "/link.txt"})
    with pytest.raises(ToolException, match="outside|Outside"):
        tools["write_file"].invoke({"path": "/link.txt", "content": "overwrite"})
    assert outside.read_text() == "secret"


def test_filesystem_agent_integration_and_node_cost(tmp_path: Path) -> None:
    mw = FilesystemMiddleware(str(tmp_path))
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "c1",
                        "name": "write_file",
                        "args": {"path": "/hello.txt", "content": "hello world"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "c2",
                        "name": "read_file",
                        "args": {"path": "/hello.txt"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, middleware=[mw])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    messages = _tool_messages(result)
    assert messages[0].status == "success"
    assert messages[1].content == "hello world"
    assert (tmp_path / "hello.txt").read_text() == "hello world"
    baseline = {
        n.id for n in create_agent(FakeChatModel([AIMessage(content="x")])).get_graph().nodes
    }
    nodes = {n.id for n in agent.get_graph().nodes}
    assert nodes - baseline == {"tools"}


def test_filesystem_agent_error_tool_message(tmp_path: Path) -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "c1",
                        "name": "read_file",
                        "args": {"path": "/../etc/passwd"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, middleware=[FilesystemMiddleware(str(tmp_path))])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_message = _tool_messages(result)[0]
    assert tool_message.status == "error"
    assert "Path traversal" in str(tool_message.content)


# ---------------------------------------------------------------------------
# MemoryMiddleware
# ---------------------------------------------------------------------------


def test_memory_write_read_search_delete_with_store() -> None:
    store = _store()
    mw = MemoryMiddleware()
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m1",
                        "name": "write_memory",
                        "args": {"key": "pref", "content": "likes tea"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m2",
                        "name": "write_memory",
                        "args": {"key": "city", "content": "lives in Paris"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m3",
                        "name": "search_memories",
                        "args": {"query": "tea"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m4",
                        "name": "read_memory",
                        "args": {"key": "pref"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m5",
                        "name": "delete_memory",
                        "args": {"key": "pref"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m6",
                        "name": "read_memory",
                        "args": {"key": "pref"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, middleware=[mw], store=store)
    result = agent.invoke({"messages": [HumanMessage("remember")]})
    contents = [m.content for m in _tool_messages(result)]
    assert contents[2] == "pref: likes tea"
    assert contents[3] == "likes tea"
    assert contents[4] == "Deleted memory 'pref'."
    assert contents[5] == "No memory found for key 'pref'."
    assert store.get(("memories",), "pref") is None
    assert store.get(("memories",), "city") is not None


def test_memory_persists_across_agents_and_search_limit_query() -> None:
    store = _store()
    writer = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m1",
                        "name": "write_memory",
                        "args": {"key": "a", "content": "alpha"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    first = create_agent(writer, middleware=[MemoryMiddleware()], store=store)
    first.invoke({"messages": [HumanMessage("store a")]})

    reader = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m2",
                        "name": "search_memories",
                        "args": {"query": "alpha", "limit": 1},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m3",
                        "name": "read_memory",
                        "args": {"key": "a"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    second = create_agent(reader, middleware=[MemoryMiddleware()], store=store)
    result = second.invoke({"messages": [HumanMessage("recall")]})
    contents = [m.content for m in _tool_messages(result)]
    assert contents == ["a: alpha", "alpha"]


def test_memory_missing_store_custom_namespace_read_only_and_validation() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m1",
                        "name": "write_memory",
                        "args": {"key": "k", "content": "v"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, middleware=[MemoryMiddleware()])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_message = _tool_messages(result)[0]
    assert tool_message.status == "error"
    assert "requires a freegraph Store" in str(tool_message.content)

    store = _store()
    mw = MemoryMiddleware(namespace=("app", "notes"))
    tools = {tool.name: tool for tool in mw.tools}
    from freechain.tools import ToolRuntime

    runtime = ToolRuntime(store=store)
    assert tools["write_memory"].invoke({"key": "k", "content": "v"}, runtime=runtime) == (
        "Stored memory 'k'."
    )
    assert store.get(("app", "notes"), "k") is not None
    assert tools["search_memories"].invoke({"query": "zzz"}, runtime=runtime) == (
        "No memories found."
    )
    with pytest.raises(ToolException, match="limit"):
        tools["search_memories"].invoke({"limit": 0}, runtime=runtime)
    assert tools["delete_memory"].invoke({"key": "missing"}, runtime=runtime) == (
        "No memory found for key 'missing'."
    )

    read_only = MemoryMiddleware(read_only=True)
    assert [tool.name for tool in read_only.tools] == ["read_memory", "search_memories"]

    with pytest.raises(ValueError):
        MemoryMiddleware(namespace=())
    with pytest.raises(ValueError):
        MemoryMiddleware(namespace=("ok", ""))
    with pytest.raises(ValueError):
        MemoryMiddleware(namespace=["ok", 3])  # type: ignore[list-item]


def test_memory_tool_schema_hides_runtime_and_no_nodes() -> None:
    mw = MemoryMiddleware()
    tools = {tool.name: tool for tool in mw.tools}
    write_props = set(tools["write_memory"].args_schema.model_json_schema()["properties"])
    assert write_props == {"key", "content"}
    search_props = set(tools["search_memories"].args_schema.model_json_schema()["properties"])
    assert search_props == {"query", "limit"}

    model = FakeChatModel([AIMessage(content="ok")])
    baseline = {n.id for n in create_agent(model).get_graph().nodes}
    agent = create_agent(model, middleware=[mw], store=_store())
    nodes = {n.id for n in agent.get_graph().nodes}
    assert nodes - baseline == {"tools"}


def test_tool_afunc_native_async_path() -> None:
    from freechain.tools import Tool

    def sync_impl() -> str:
        return "sync"

    async def async_impl() -> str:
        return "async"

    tool_obj = Tool(sync_impl, name="dual", afunc=async_impl)
    assert tool_obj.invoke({}) == "sync"
    assert anyio.run(tool_obj.ainvoke, {}) == "async"


def test_subagent_async_main_and_async_subagent_tool() -> None:
    @tool
    async def async_add(a: int, b: int) -> int:
        """Async add."""
        return a + b

    sub_model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "sa", "name": "async_add", "args": {"a": 2, "b": 3}}],
            ),
            AIMessage(content="sub async result"),
        ]
    )
    main_model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "task",
                        "args": {"subagent_type": "helper", "description": "add 2+3"},
                    }
                ],
            ),
            AIMessage(content="main done"),
        ]
    )
    mw = SubAgentMiddleware(
        [
            SubAgentSpec(
                name="helper",
                description="math helper",
                model=sub_model,
                tools=[async_add],
            )
        ]
    )
    agent = create_agent(
        main_model, [async_add], middleware=[mw], goal_reviewer=DefaultGoalReviewer()
    )

    async def run() -> dict[str, Any]:
        result: dict[str, Any] = await agent.ainvoke({"messages": [HumanMessage("go")]})
        return result

    result = anyio.run(run)
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages[0].content == "sub async result"
    assert result["messages"][-1].content == "main done"


@tool
async def async_add(a: int, b: int) -> int:
    """Async add used by the subagent graph-mode tests."""
    return a + b


def _async_subagent_main_model() -> FakeChatModel:
    return FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "task",
                        "args": {"subagent_type": "helper", "description": "x"},
                    }
                ],
            ),
            AIMessage(content="main done"),
        ]
    )


def _async_subagent_middleware() -> SubAgentMiddleware:
    return SubAgentMiddleware(
        [
            SubAgentSpec(
                name="helper",
                description="helper with async tools",
                model=FakeChatModel([AIMessage(content="sub answer")]),
                tools=[async_add],
            )
        ]
    )


def test_subagent_async_subagent_from_sync_invoke() -> None:
    agent = create_agent(
        _async_subagent_main_model(),
        middleware=[_async_subagent_middleware()],
        goal_reviewer=DefaultGoalReviewer(),
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_msgs = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_msgs[0].content == "sub answer"
    assert result["messages"][-1].content == "main done"


def test_subagent_async_subagent_from_ainvoke_on_sync_graph() -> None:
    import warnings

    agent = create_agent(
        _async_subagent_main_model(),
        middleware=[_async_subagent_middleware()],
        goal_reviewer=DefaultGoalReviewer(),
    )

    async def run() -> dict[str, Any]:
        return await agent.ainvoke({"messages": [HumanMessage("go")]})

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = anyio.run(run)
    assert not [w for w in caught if issubclass(w.category, RuntimeWarning)]
    tool_msgs = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_msgs[0].content == "sub answer"
    assert result["messages"][-1].content == "main done"


def test_subagent_async_parent_graph_delegation() -> None:
    @tool
    async def parent_async() -> str:
        """Async parent tool forcing an async-compiled graph."""
        return "ok"

    agent = create_agent(
        _async_subagent_main_model(),
        [parent_async],
        middleware=[_async_subagent_middleware()],
        goal_reviewer=DefaultGoalReviewer(),
    )

    async def run() -> dict[str, Any]:
        return await agent.ainvoke({"messages": [HumanMessage("go")]})

    result = anyio.run(run)
    tool_msgs = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_msgs[0].content == "sub answer"
    assert result["messages"][-1].content == "main done"
