"""Tests for default permission analyzers (filesystem / shell / fallback)."""

from __future__ import annotations

from typing import Any

import anyio
import pytest

from freechain.agents.middleware import (
    PermissionAssessment,
    default_analyzers,
)
from freechain.agents.middleware.permission_analyzers import (
    invoke_analyzer_async,
    invoke_analyzer_sync,
    unknown_assessment,
)
from freechain.tools.base import ToolCallRequest, ToolMiddlewareError


def _request(name: str, args: dict[str, object] | None = None) -> ToolCallRequest:
    return ToolCallRequest(tool_call={"id": "c1", "name": name, "args": args or {}}, state={})


def _run(name: str, args: dict[str, object] | None = None) -> PermissionAssessment:
    analyzer = default_analyzers()[name]
    return invoke_analyzer_sync(analyzer, _request(name, args))


def test_default_analyzer_keys() -> None:
    analyzers = default_analyzers()
    assert set(analyzers) == {
        "ls",
        "read_file",
        "glob_search",
        "grep_search",
        "write_file",
        "edit_file",
        "apply_patch",
        "delete_file",
        "move_file",
        "run_command",
        "run_background_command",
        "wait_background_command",
    }


def test_filesystem_read_analyzers() -> None:
    ls = _run("ls")
    assert ls.action == "read"
    assert ls.resources == ("/",)
    assert ls.known is True
    assert ls.boundary is False

    ls_sub = _run("ls", {"path": "sub/"})
    assert ls_sub.resources == ("/sub/",)

    read = _run("read_file", {"path": "docs/a.md"})
    assert read.action == "read"
    assert read.resources == ("/docs/a.md",)
    assert read.known is True

    traversal = _run("read_file", {"path": "../etc/passwd"})
    assert traversal.resources == ("/../etc/passwd",)
    assert traversal.boundary is True
    assert traversal.known is True

    missing = _run("read_file", {})
    assert missing.known is False
    assert missing.resources == ("*",)
    assert missing.action == "read"

    glob = _run("glob_search", {"pattern": "**/*.py", "path": "/src"})
    assert glob.action == "read"
    assert glob.resources == ("/src", "**/*.py")
    assert glob.boundary is False

    glob_default_path = _run("glob_search", {"pattern": "*.txt"})
    assert glob_default_path.resources == ("/", "*.txt")

    grep = _run("grep_search", {"pattern": "needle", "path": "src"})
    assert grep.action == "read"
    assert grep.resources == ("/src", "needle")

    grep_traversal = _run("grep_search", {"pattern": "../secret", "path": "/src"})
    assert grep_traversal.boundary is True

    missing_pattern = _run("glob_search", {"path": "/src"})
    assert missing_pattern.known is False
    assert missing_pattern.resources == ("*",)


def test_filesystem_write_analyzers() -> None:
    write = _run("write_file", {"path": "a.txt", "content": "x"})
    assert write.action == "write"
    assert write.resources == ("/a.txt",)
    assert write.irreversible is False
    assert write.known is True

    edit = _run("edit_file", {"path": "/a.txt", "old_string": "a", "new_string": "b"})
    assert edit.action == "write"
    assert edit.resources == ("/a.txt",)

    edit_missing = _run("edit_file", {"old_string": "a"})
    assert edit_missing.known is False
    assert edit_missing.resources == ("*",)

    edit_traversal = _run("edit_file", {"path": "~/secret"})
    assert edit_traversal.boundary is True


def test_apply_patch_analyzer() -> None:
    patch = "--- a/src/app.py\n+++ b/src/app.py\n@@ -1,2 +1,2 @@\n-old\n+new\n context\n"
    parsed = _run("apply_patch", {"patch": patch})
    assert parsed.action == "write"
    assert parsed.resources == ("/src/app.py",)
    assert parsed.known is True
    assert parsed.boundary is False

    two_files = patch + ("\n--- a/docs/readme.md\n+++ b/docs/readme.md\n@@ -1,1 +1,1 @@\n-x\n+y\n")
    both = _run("apply_patch", {"patch": two_files})
    assert both.resources == ("/src/app.py", "/docs/readme.md")

    invalid = _run("apply_patch", {"patch": "not a patch"})
    assert invalid.known is False
    assert invalid.resources == ("*",)
    assert invalid.action == "write"
    assert "ToolException" in invalid.reason

    empty = _run("apply_patch", {"patch": "   "})
    assert empty.known is False
    missing = _run("apply_patch", {})
    assert missing.known is False


def test_delete_and_move_analyzers() -> None:
    delete = _run("delete_file", {"path": "old.txt"})
    assert delete.action == "delete"
    assert delete.resources == ("/old.txt",)
    assert delete.irreversible is True
    assert delete.known is True

    delete_traversal = _run("delete_file", {"path": "/a/../b"})
    assert delete_traversal.boundary is True
    assert delete_traversal.irreversible is True

    delete_missing = _run("delete_file", {})
    assert delete_missing.known is False
    assert delete_missing.irreversible is True

    move = _run("move_file", {"source": "a.txt", "destination": "dir/b.txt"})
    assert move.action == "move"
    assert move.resources == ("/a.txt", "/dir/b.txt")
    assert move.irreversible is True
    assert move.known is True

    move_traversal = _run("move_file", {"source": "a.txt", "destination": "~/b"})
    assert move_traversal.boundary is True

    move_missing = _run("move_file", {"source": "a.txt"})
    assert move_missing.known is False
    assert move_missing.resources == ("*",)
    assert move_missing.irreversible is True


def test_shell_analyzers_without_hook_are_unknown() -> None:
    run = _run("run_command", {"command": "echo hi"})
    assert run.action == "shell"
    assert run.resources == ("echo hi",)
    assert run.known is False
    assert "shell_analyzer" in run.reason

    background = _run("run_background_command", {"command": "sleep 5"})
    assert background.known is False
    assert background.resources == ("sleep 5",)

    wait_by_id = _run("wait_background_command", {"command_id": "bg_123"})
    assert wait_by_id.known is False
    assert wait_by_id.resources == ("bg_123",)

    wait_nothing = _run("wait_background_command", {})
    assert wait_nothing.known is False
    assert wait_nothing.resources == ("*",)


def test_shell_analyzer_hook_injection() -> None:
    seen: list[str] = []

    def classify(command: str) -> PermissionAssessment:
        seen.append(command)
        head = command.split()[0]
        return PermissionAssessment(
            action="shell",
            resources=(head,),
            known=True,
            reason=f"classified {head}",
        )

    analyzers = default_analyzers(shell_analyzer=classify)
    run = invoke_analyzer_sync(
        analyzers["run_command"], _request("run_command", {"command": "git status"})
    )
    assert run.action == "shell"
    assert run.resources == ("git",)
    assert run.known is True
    assert run.reason == "classified git"

    invoke_analyzer_sync(
        analyzers["run_background_command"],
        _request("run_background_command", {"command": "pytest -q"}),
    )
    invoke_analyzer_sync(
        analyzers["wait_background_command"],
        _request("wait_background_command", {"command_id": "bg_1", "command": "pytest -q"}),
    )
    assert seen == ["git status", "pytest -q", "pytest -q"]

    # wait by command id only cannot use the hook -> fail-closed unknown
    wait_id = invoke_analyzer_sync(
        analyzers["wait_background_command"],
        _request("wait_background_command", {"command_id": "bg_1"}),
    )
    assert wait_id.known is False
    assert wait_id.resources == ("bg_1",)
    assert len(seen) == 3

    # missing command never calls the hook
    missing = invoke_analyzer_sync(analyzers["run_command"], _request("run_command", {}))
    assert missing.known is False
    assert missing.resources == ("*",)
    assert len(seen) == 3


def test_analyzer_failures_fail_closed_without_leaking_args() -> None:
    def broken(request: ToolCallRequest) -> PermissionAssessment:
        args = request.tool_call.get("args", {})
        raise RuntimeError(f"boom with {args.get('secret')}")

    failed = invoke_analyzer_sync(broken, _request("mystery", {"secret": "top-secret-value"}))
    assert failed.known is False
    assert failed.resources == ("*",)
    assert failed.action == "mystery"
    assert "RuntimeError" in failed.reason
    assert "top-secret-value" not in failed.reason

    def invalid(request: ToolCallRequest) -> PermissionAssessment:
        return "not an assessment"  # type: ignore[return-value]

    invalid_result = invoke_analyzer_sync(invalid, _request("mystery"))
    assert invalid_result.known is False
    assert "str" in invalid_result.reason

    unknown = unknown_assessment("mystery", "no analyzer")
    assert unknown.known is False
    assert unknown.resources == ("*",)
    assert unknown.action == "mystery"
    assert unknown.reason == "no analyzer"


def test_async_analyzer_paths() -> None:
    async def async_analyzer(request: ToolCallRequest) -> PermissionAssessment:
        return PermissionAssessment(action="write", resources=("/async.txt",))

    request = _request("write_file", {"path": "async.txt"})
    with pytest.raises(ToolMiddlewareError, match="asynchronous"):
        invoke_analyzer_sync(async_analyzer, request)

    def returns_coroutine(request: ToolCallRequest) -> Any:
        async def inner() -> PermissionAssessment:
            return PermissionAssessment(action="write", resources=("/x",))

        return inner()

    with pytest.raises(ToolMiddlewareError, match="awaitable"):
        invoke_analyzer_sync(returns_coroutine, request)

    async def run() -> tuple[PermissionAssessment, PermissionAssessment]:
        first = await invoke_analyzer_async(async_analyzer, request)
        second = await invoke_analyzer_async(returns_coroutine, request)
        return first, second

    first, second = anyio.run(run)
    assert first.action == "write"
    assert first.resources == ("/async.txt",)
    assert second.action == "write"
    assert second.resources == ("/x",)

    async def broken(request: ToolCallRequest) -> PermissionAssessment:
        raise ValueError("nope")

    failed = anyio.run(invoke_analyzer_async, broken, request)
    assert failed.known is False
    assert "ValueError" in failed.reason
