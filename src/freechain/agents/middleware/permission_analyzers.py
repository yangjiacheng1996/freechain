"""Default tool analyzers for the permission policy (0.1.4).

An **analyzer** turns a tool call into a :class:`PermissionAssessment`: what
action the call performs, on which resources, and whether it crosses a
capability boundary / is irreversible / is understood (``known``).  The rule
engine (:mod:`~freechain.agents.middleware.permission`) then decides
``allow`` / ``ask`` / ``deny``.

No analyzer is static per tool name: filesystem tools map to semantic actions
(``read`` / ``write`` / ``delete`` / ``move``) with the actual paths as
resources; shell tools use a pluggable ``shell_analyzer`` and otherwise report
``known=False`` (fail-closed: they need an explicit allow rule or approval).
Unknown tools fall back to an unknown assessment on ``["*"]``.

Analyzers may be synchronous or asynchronous; async analyzers are awaited on
async agent paths and rejected with :class:`ToolMiddlewareError` on sync
paths.  Analyzer exceptions and invalid return values fail closed to an
unknown assessment (the reason records the exception type, never arguments).
"""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from freechain.tools.base import ToolCallRequest, ToolMiddlewareError

from .filesystem import _parse_unified_patch
from .permission import PermissionAssessment

__all__ = [
    "ShellAnalyzer",
    "ToolAnalyzer",
    "default_analyzers",
    "invoke_analyzer_async",
    "invoke_analyzer_sync",
    "unknown_assessment",
]

ToolAnalyzer = Callable[
    [ToolCallRequest],
    "PermissionAssessment | Awaitable[PermissionAssessment]",
]
ShellAnalyzer = Callable[[str], "PermissionAssessment | Awaitable[PermissionAssessment]"]

_SHELL_COMMAND_TOOLS: frozenset[str] = frozenset({"run_command", "run_background_command"})
_SHELL_WAIT_TOOL = "wait_background_command"


def unknown_assessment(tool_name: str, reason: str) -> PermissionAssessment:
    """Fail-closed assessment for unknown / unparseable / failed analysis."""
    return PermissionAssessment(
        action=tool_name,
        resources=("*",),
        known=False,
        reason=reason,
    )


def _args(request: ToolCallRequest) -> Mapping[str, Any]:
    raw = request.tool_call.get("args")
    if isinstance(raw, Mapping):
        return raw
    return {}


def _tool_name(request: ToolCallRequest) -> str:
    name = request.tool_call.get("name")
    return name if isinstance(name, str) else ""


def _is_traversal(path: str) -> bool:
    return ".." in path.split("/") or "~" in path


def _norm_path(path: str) -> str:
    normalized = "/" + path.lstrip("/")
    return normalized if normalized != "/" else "/"


def _path_arg(
    args: Mapping[str, Any], key: str, *, default: str | None = None
) -> tuple[str, bool, bool]:
    """Return ``(virtual_path, traversal, missing)`` for a path argument."""
    raw = args.get(key, default)
    if not isinstance(raw, str) or not raw:
        return "*", False, True
    return _norm_path(raw), _is_traversal(raw), False


def _path_analyzer(
    action: str,
    *,
    key: str = "path",
    default: str | None = None,
    irreversible: bool = False,
    require_path: bool = True,
) -> ToolAnalyzer:
    def analyze(request: ToolCallRequest) -> PermissionAssessment:
        args = _args(request)
        virtual, traversal, missing = _path_arg(args, key, default=default)
        if missing and require_path:
            return PermissionAssessment(
                action=action,
                resources=("*",),
                irreversible=irreversible,
                known=False,
                reason=f"missing or invalid '{key}' argument",
            )
        reason = "path traversal" if traversal else ""
        return PermissionAssessment(
            action=action,
            resources=(virtual,),
            boundary=traversal,
            irreversible=irreversible,
            known=not missing,
            reason=reason,
        )

    return analyze


def _ls_analyzer(request: ToolCallRequest) -> PermissionAssessment:
    args = _args(request)
    virtual, traversal, missing = _path_arg(args, "path", default="/")
    return PermissionAssessment(
        action="read",
        resources=(virtual,),
        boundary=traversal,
        known=not missing,
        reason="path traversal" if traversal else "",
    )


def _search_analyzer(request: ToolCallRequest) -> PermissionAssessment:
    args = _args(request)
    virtual, traversal, missing = _path_arg(args, "path", default="/")
    pattern = args.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        return PermissionAssessment(
            action="read",
            resources=("*",),
            known=False,
            reason="missing or invalid 'pattern' argument",
        )
    boundary = traversal or _is_traversal(pattern)
    return PermissionAssessment(
        action="read",
        resources=(virtual, pattern),
        boundary=boundary,
        known=not missing,
        reason="path traversal" if boundary else "",
    )


def _move_analyzer(request: ToolCallRequest) -> PermissionAssessment:
    args = _args(request)
    source, source_traversal, source_missing = _path_arg(args, "source")
    destination, dest_traversal, dest_missing = _path_arg(args, "destination")
    if source_missing or dest_missing:
        return PermissionAssessment(
            action="move",
            resources=("*",),
            irreversible=True,
            known=False,
            reason="missing or invalid 'source' or 'destination' argument",
        )
    boundary = source_traversal or dest_traversal
    return PermissionAssessment(
        action="move",
        resources=(source, destination),
        boundary=boundary,
        irreversible=True,
        known=True,
        reason="path traversal" if boundary else "",
    )


def _apply_patch_analyzer(request: ToolCallRequest) -> PermissionAssessment:
    args = _args(request)
    patch = args.get("patch")
    if not isinstance(patch, str) or not patch.strip():
        return PermissionAssessment(
            action="write",
            resources=("*",),
            known=False,
            reason="missing or empty 'patch' argument",
        )
    try:
        file_patches = _parse_unified_patch(patch)
    except Exception as exc:
        return PermissionAssessment(
            action="write",
            resources=("*",),
            known=False,
            reason=f"unparseable patch ({type(exc).__name__})",
        )
    resources = tuple(dict.fromkeys(_norm_path(item.path) for item in file_patches))
    boundary = any(_is_traversal(item.path) for item in file_patches)
    return PermissionAssessment(
        action="write",
        resources=resources or ("*",),
        boundary=boundary,
        known=True,
        reason="path traversal" if boundary else "",
    )


def _shell_tool_analyzer(shell_analyzer: ShellAnalyzer | None) -> ToolAnalyzer:
    def analyze(request: ToolCallRequest) -> PermissionAssessment | Awaitable[PermissionAssessment]:
        args = _args(request)
        command = args.get("command")
        resource = command if isinstance(command, str) and command else "*"
        if shell_analyzer is None or not isinstance(command, str) or not command:
            reason = (
                "no shell_analyzer configured"
                if shell_analyzer is None
                else "missing or invalid 'command' argument"
            )
            return PermissionAssessment(
                action="shell",
                resources=(resource,),
                known=False,
                reason=reason,
            )
        return shell_analyzer(command)

    return analyze


def _wait_shell_analyzer(shell_analyzer: ShellAnalyzer | None) -> ToolAnalyzer:
    def analyze(request: ToolCallRequest) -> PermissionAssessment | Awaitable[PermissionAssessment]:
        args = _args(request)
        command = args.get("command")
        command_id = args.get("command_id")
        if shell_analyzer is not None and isinstance(command, str) and command:
            return shell_analyzer(command)
        if isinstance(command, str) and command:
            resource = command
        elif isinstance(command_id, str) and command_id:
            resource = command_id
        else:
            resource = "*"
        reason = (
            "no shell_analyzer configured"
            if shell_analyzer is None
            else "wait_background_command has no analyzable command"
        )
        return PermissionAssessment(
            action="shell",
            resources=(resource,),
            known=False,
            reason=reason,
        )

    return analyze


def default_analyzers(shell_analyzer: ShellAnalyzer | None = None) -> dict[str, ToolAnalyzer]:
    """Return the built-in analyzer map (filesystem + shell tools)."""
    return {
        "ls": _ls_analyzer,
        "read_file": _path_analyzer("read"),
        "glob_search": _search_analyzer,
        "grep_search": _search_analyzer,
        "write_file": _path_analyzer("write"),
        "edit_file": _path_analyzer("write"),
        "apply_patch": _apply_patch_analyzer,
        "delete_file": _path_analyzer("delete", irreversible=True),
        "move_file": _move_analyzer,
        "run_command": _shell_tool_analyzer(shell_analyzer),
        "run_background_command": _shell_tool_analyzer(shell_analyzer),
        _SHELL_WAIT_TOOL: _wait_shell_analyzer(shell_analyzer),
    }


def invoke_analyzer_sync(analyzer: ToolAnalyzer, request: ToolCallRequest) -> PermissionAssessment:
    """Run an analyzer synchronously; fail closed on errors / async analyzers."""
    tool_name = _tool_name(request)
    try:
        if inspect.iscoroutinefunction(analyzer):
            raise ToolMiddlewareError(
                f"tool analyzer for {tool_name!r} is asynchronous; "
                "async analyzers require an async agent (ainvoke / astream)"
            )
        result: Any = analyzer(request)
        if inspect.isawaitable(result):
            close = getattr(result, "close", None)
            if callable(close):
                close()
            raise ToolMiddlewareError(
                f"tool analyzer for {tool_name!r} returned an awaitable; "
                "async analyzers require an async agent (ainvoke / astream)"
            )
    except ToolMiddlewareError:
        raise
    except Exception as exc:
        return unknown_assessment(tool_name, f"analyzer failed ({type(exc).__name__})")
    if not isinstance(result, PermissionAssessment):
        return unknown_assessment(
            tool_name,
            f"analyzer returned {type(result).__name__} instead of PermissionAssessment",
        )
    return result


async def invoke_analyzer_async(
    analyzer: ToolAnalyzer, request: ToolCallRequest
) -> PermissionAssessment:
    """Run an analyzer on an async path (awaiting coroutine analyzers)."""
    tool_name = _tool_name(request)
    try:
        result: Any = analyzer(request)
        if inspect.isawaitable(result):
            result = await result
    except ToolMiddlewareError:
        raise
    except Exception as exc:
        return unknown_assessment(tool_name, f"analyzer failed ({type(exc).__name__})")
    if not isinstance(result, PermissionAssessment):
        return unknown_assessment(
            tool_name,
            f"analyzer returned {type(result).__name__} instead of PermissionAssessment",
        )
    return result
