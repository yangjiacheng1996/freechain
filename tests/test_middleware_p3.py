"""Contract tests for M3 P3 built-in middleware: tool selection and file search."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import anyio
import pytest

from freechain.agents import ModelRequest, create_agent
from freechain.agents.middleware import (
    FilesystemFileSearchMiddleware,
    LLMToolSelectorMiddleware,
)
from freechain.chat_models import FakeChatModel
from freechain.chat_models.profile import ModelProfile
from freechain.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from freechain.tools import Tool, tool


@tool
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


@tool
def sub(a: int, b: int) -> int:
    """Subtract two numbers."""
    return a - b


@tool
def mul(a: int, b: int) -> int:
    """Multiply two numbers."""
    return a * b


def _main_agent(
    middleware: list[Any],
    *,
    tools: list[Tool] | None = None,
    model: FakeChatModel | None = None,
) -> tuple[FakeChatModel, Any]:
    main = model or FakeChatModel([AIMessage(content="done")])
    return main, create_agent(
        main,
        tools if tools is not None else [add, sub, mul],
        middleware=middleware,
    )


def _bound_tool_names(model: FakeChatModel, call_index: int = 0) -> list[str]:
    tools = model.calls[call_index]["kwargs"].get("tools", [])
    return [schema["function"]["name"] for schema in tools]


# ---------------------------------------------------------------------------
# LLMToolSelectorMiddleware
# ---------------------------------------------------------------------------


def test_tool_selector_fallback_json_filters_and_always_include() -> None:
    selector = FakeChatModel([AIMessage(content='{"tools": ["add"]}')])
    main, agent = _main_agent(
        [
            LLMToolSelectorMiddleware(
                model=selector,
                max_tools=1,
                always_include=["sub"],
            )
        ]
    )
    result = agent.invoke({"messages": [HumanMessage("add numbers")]})
    assert result["messages"][-1].content == "done"
    assert _bound_tool_names(main) == ["add", "sub"]
    prompt = selector.calls[0]["messages"][0].content
    assert "Your goal is to select the most relevant tools" in prompt
    assert "add: Add two numbers." in prompt


def test_tool_selector_structured_output_path() -> None:
    selector = FakeChatModel(
        [AIMessage(content='{"tools": ["sub"]}')],
        profile=ModelProfile(structured_output_methods=("json_object",)),
    )
    main, agent = _main_agent([LLMToolSelectorMiddleware(model=selector)])
    agent.invoke({"messages": [HumanMessage("subtract")]})
    assert _bound_tool_names(main) == ["sub"]
    assert selector.calls[0]["kwargs"]["response_format"] == {"type": "json_object"}


def test_tool_selector_default_uses_agent_model() -> None:
    main = FakeChatModel(
        [
            AIMessage(content='{"tools": ["mul"]}'),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(main, [add, sub, mul], middleware=[LLMToolSelectorMiddleware()])
    agent.invoke({"messages": [HumanMessage("multiply")]})
    assert len(main.calls) == 2
    assert _bound_tool_names(main, 1) == ["mul"]


def test_tool_selector_max_tools_caps_selection() -> None:
    selector = FakeChatModel([AIMessage(content='{"tools": ["sub", "add", "mul"]}')])
    main, agent = _main_agent([LLMToolSelectorMiddleware(model=selector, max_tools=2)])
    agent.invoke({"messages": [HumanMessage("go")]})
    assert _bound_tool_names(main) == ["add", "sub"]


def test_tool_selector_invalid_tool_name_raises() -> None:
    selector = FakeChatModel([AIMessage(content='{"tools": ["bogus"]}')])
    main, agent = _main_agent([LLMToolSelectorMiddleware(model=selector)])
    with pytest.raises(ValueError, match="invalid tools"):
        agent.invoke({"messages": [HumanMessage("go")]})
    assert len(main.calls) == 0


def test_tool_selector_parsing_failure_error_retries() -> None:
    selector = FakeChatModel(
        [
            AIMessage(content="not json"),
            AIMessage(content="still not json"),
        ]
    )
    main, agent = _main_agent([LLMToolSelectorMiddleware(model=selector, max_retries=1)])
    with pytest.raises(ValueError, match="malformed response"):
        agent.invoke({"messages": [HumanMessage("go")]})
    assert len(selector.calls) == 2
    assert len(main.calls) == 0


def test_tool_selector_parsing_failure_fallbacks() -> None:
    def run_with(failure: Any, responses: list[AIMessage]) -> tuple[FakeChatModel, Any]:
        selector = FakeChatModel(responses)
        main, agent = _main_agent(
            [
                LLMToolSelectorMiddleware(
                    model=selector,
                    max_retries=0,
                    max_tools=1,
                    on_parsing_failure=failure,
                )
            ]
        )
        return main, agent

    main_all, agent_all = run_with("all", [AIMessage(content="bad")])
    agent_all.invoke({"messages": [HumanMessage("go")]})
    assert set(_bound_tool_names(main_all)) == {"add", "sub", "mul"}

    main_none, agent_none = run_with("none", [AIMessage(content="bad")])
    agent_none.invoke({"messages": [HumanMessage("go")]})
    assert _bound_tool_names(main_none) == []

    main_list, agent_list = run_with(["sub"], [AIMessage(content="bad")])
    agent_list.invoke({"messages": [HumanMessage("go")]})
    assert _bound_tool_names(main_list) == ["sub"]

    seen: list[Any] = []

    def chooser(response: Any) -> list[str]:
        seen.append(response)
        return ["add"]

    main_callable, agent_callable = run_with(chooser, [AIMessage(content="bad")])
    agent_callable.invoke({"messages": [HumanMessage("go")]})
    assert _bound_tool_names(main_callable) == ["add"]
    assert seen == ["bad"]


def test_tool_selector_always_include_missing_and_no_user_message() -> None:
    selector = FakeChatModel([AIMessage(content='{"tools": ["add"]}')])
    _, agent = _main_agent([LLMToolSelectorMiddleware(model=selector, always_include=["missing"])])
    with pytest.raises(ValueError, match="always_include"):
        agent.invoke({"messages": [HumanMessage("go")]})

    mw = LLMToolSelectorMiddleware(model=selector)
    request = ModelRequest(messages=[SystemMessage(content="sys")], state={}, tools=[add])
    with pytest.raises(AssertionError):
        mw.wrap_model_call(request, lambda r: AIMessage(content="x"))


def test_tool_selector_no_tools_and_all_always_include_passthrough() -> None:
    selector = FakeChatModel([])
    main = FakeChatModel([AIMessage(content="done")])
    agent = create_agent(main, middleware=[LLMToolSelectorMiddleware(model=selector)])
    result = agent.invoke({"messages": [HumanMessage("hi")]})
    assert result["messages"][-1].content == "done"
    assert selector.calls == []

    main2 = FakeChatModel([AIMessage(content="done")])
    agent2 = create_agent(
        main2,
        [add],
        middleware=[LLMToolSelectorMiddleware(model=selector, always_include=["add"])],
    )
    agent2.invoke({"messages": [HumanMessage("hi")]})
    assert selector.calls == []
    assert _bound_tool_names(main2) == ["add"]


def test_tool_selector_validation_and_async() -> None:
    with pytest.raises(ValueError):
        LLMToolSelectorMiddleware(max_retries=-1)
    with pytest.raises(ValueError):
        LLMToolSelectorMiddleware(max_tools=-1)
    with pytest.raises(TypeError):
        LLMToolSelectorMiddleware(model=object())  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        LLMToolSelectorMiddleware(on_parsing_failure=123)  # type: ignore[arg-type]

    @tool
    async def async_tool() -> str:
        """Async tool."""
        return "async"

    selector = FakeChatModel([AIMessage(content='{"tools": ["async_tool"]}')])
    main = FakeChatModel([AIMessage(content="done")])
    agent = create_agent(
        main,
        [add, async_tool],
        middleware=[LLMToolSelectorMiddleware(model=selector)],
    )

    async def run() -> dict[str, Any]:
        result: dict[str, Any] = await agent.ainvoke({"messages": [HumanMessage("go")]})
        return result

    result = anyio.run(run)
    assert result["messages"][-1].content == "done"
    assert _bound_tool_names(main) == ["async_tool"]


def test_tool_selector_adds_no_nodes() -> None:
    baseline = {
        n.id for n in create_agent(FakeChatModel([AIMessage(content="x")])).get_graph().nodes
    }
    nodes = {
        n.id
        for n in _main_agent([LLMToolSelectorMiddleware(model=FakeChatModel([]))])[1]
        .get_graph()
        .nodes
    }
    assert nodes - baseline == {"tools"}


# ---------------------------------------------------------------------------
# FilesystemFileSearchMiddleware
# ---------------------------------------------------------------------------


def _write_tree(root: Path) -> None:
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text("def hello():\n    return 'world'\n")
    (root / "src" / "b.py").write_text("print('other')\n")
    (root / "src" / "c.txt").write_text("hello text\nhello again\n")
    (root / "README.md").write_text("hello readme\n")


def _file_tool(mw: FilesystemFileSearchMiddleware, name: str) -> Tool:
    return next(tool for tool in mw.tools if tool.name == name)


def test_file_search_glob_paths_and_mtime_order(tmp_path: Path) -> None:
    _write_tree(tmp_path)
    a = tmp_path / "src" / "a.py"
    b = tmp_path / "src" / "b.py"
    os.utime(a, (1_000_000, 1_000_000))
    os.utime(b, (2_000_000, 2_000_000))
    mw = FilesystemFileSearchMiddleware(root_path=str(tmp_path))
    assert [tool.name for tool in mw.tools] == ["glob_search", "grep_search"]
    result = _file_tool(mw, "glob_search").invoke({"pattern": "**/*.py"})
    assert result == "/src/b.py\n/src/a.py"
    assert _file_tool(mw, "glob_search").invoke({"pattern": "*.md", "path": "/"}) == "/README.md"
    assert _file_tool(mw, "glob_search").invoke({"pattern": "*.py", "path": "src"}) == (
        "/src/b.py\n/src/a.py"
    )
    assert _file_tool(mw, "glob_search").invoke({"pattern": "*.zzz"}) == "No files found"
    assert _file_tool(mw, "glob_search").invoke({"pattern": "../outside"}) == "No files found"
    assert _file_tool(mw, "glob_search").invoke({"pattern": "/etc/passwd"}) == "No files found"
    assert _file_tool(mw, "glob_search").invoke({"pattern": "*.py", "path": "/.."}) == (
        "No files found"
    )


def test_file_search_grep_output_modes_and_filters(tmp_path: Path) -> None:
    _write_tree(tmp_path)
    mw = FilesystemFileSearchMiddleware(root_path=str(tmp_path))
    grep = _file_tool(mw, "grep_search")
    assert grep.invoke({"pattern": "hello"}) == "/README.md\n/src/a.py\n/src/c.txt"
    assert grep.invoke({"pattern": "hello", "output_mode": "content"}) == (
        "/README.md:1:hello readme\n"
        "/src/a.py:1:def hello():\n"
        "/src/c.txt:1:hello text\n"
        "/src/c.txt:2:hello again"
    )
    assert grep.invoke({"pattern": "hello", "output_mode": "count"}) == (
        "/README.md:1\n/src/a.py:1\n/src/c.txt:2"
    )
    assert grep.invoke({"pattern": "hello", "include": "*.{py,txt}"}) == ("/src/a.py\n/src/c.txt")
    assert grep.invoke({"pattern": "hello", "path": "/src"}) == "/src/a.py\n/src/c.txt"
    assert grep.invoke({"pattern": "missing"}) == "No matches found"
    assert grep.invoke({"pattern": "hello", "path": "/.."}) == "No matches found"
    assert grep.invoke({"pattern": "[", "include": "*"}).startswith("Invalid regex pattern:")
    assert grep.invoke({"pattern": "hello", "include": "{bad"}) == "Invalid include pattern"


def test_file_search_blocks_symlink_escape_and_large_files(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret hello\n")
    try:
        (root / "link.txt").symlink_to(outside)
    except OSError:  # pragma: no cover - platform without symlink permission
        pytest.skip("symlinks unavailable")
    (root / "big.txt").write_text("hello " * 1000 + "\n")
    mw = FilesystemFileSearchMiddleware(root_path=str(root))
    assert _file_tool(mw, "glob_search").invoke({"pattern": "**/*"}) == "/big.txt"
    assert _file_tool(mw, "grep_search").invoke({"pattern": "hello"}) == "/big.txt"
    mw.max_file_size_bytes = 100
    assert _file_tool(mw, "grep_search").invoke({"pattern": "hello"}) == "No matches found"


def test_file_search_tools_in_agent_and_node_cost(tmp_path: Path) -> None:
    _write_tree(tmp_path)
    mw = FilesystemFileSearchMiddleware(root_path=str(tmp_path))
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "glob_search", "args": {"pattern": "**/*.py"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    baseline_agent = create_agent(
        FakeChatModel([AIMessage(content="x")]),
        middleware=[],
    )
    agent = create_agent(model, middleware=[mw])
    result = agent.invoke({"messages": [HumanMessage("find py files")]})
    assert set(_bound_tool_names(model)) == {"glob_search", "grep_search"}
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert "/src/a.py" in tool_message.content
    assert "/src/b.py" in tool_message.content
    # zero extra graph nodes: only the tools node appears because tools were added
    baseline_nodes = {n.id for n in baseline_agent.get_graph().nodes}
    nodes = {n.id for n in agent.get_graph().nodes}
    assert nodes - baseline_nodes == {"tools"}


def test_file_search_validation_and_pure_python_flag(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        FilesystemFileSearchMiddleware(root_path=str(tmp_path), max_file_size_mb=0)
    mw = FilesystemFileSearchMiddleware(
        root_path=str(tmp_path), use_ripgrep=False, max_file_size_mb=2
    )
    assert mw.use_ripgrep is False
    assert mw.max_file_size_bytes == 2 * 1024 * 1024


def test_file_search_ripgrep_matches_python_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a.txt").write_text("alpha\nneedle here\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("# needle\nprint('x')\n", encoding="utf-8")
    (tmp_path / "c.log").write_text("nothing\n", encoding="utf-8")

    rg_mw = FilesystemFileSearchMiddleware(root_path=str(tmp_path))
    py_mw = FilesystemFileSearchMiddleware(root_path=str(tmp_path), use_ripgrep=False)
    rg_tool = next(t for t in rg_mw.tools if t.name == "grep_search")
    py_tool = next(t for t in py_mw.tools if t.name == "grep_search")
    for kwargs in (
        {"pattern": "needle"},
        {"pattern": "needle", "output_mode": "content"},
        {"pattern": "needle", "output_mode": "count"},
        {"pattern": "needle", "include": "*.py"},
    ):
        assert rg_tool.invoke(kwargs) == py_tool.invoke(kwargs)

    monkeypatch.setattr("freechain.agents.middleware.file_search.shutil.which", lambda name: None)
    forced_fallback = rg_tool.invoke({"pattern": "needle", "output_mode": "content"})
    assert forced_fallback == py_tool.invoke({"pattern": "needle", "output_mode": "content"})
