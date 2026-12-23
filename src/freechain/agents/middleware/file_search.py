"""Filesystem file-search middleware (AGENTS.md Q81 / Q84, M3 P3).

Adds two tools scoped to an explicit ``root_path``:

* ``glob_search(pattern, path="/")`` — file pattern matching by path,
  returning virtual paths sorted by modification time (newest first);
* ``grep_search(pattern, path="/", include=None, output_mode=...)`` — regex
  content search with ``files_with_matches`` / ``content`` / ``count`` output.

The search is implemented in pure Python (no ``ripgrep`` subprocess) and
enforces root containment after resolving symlinks; paths use virtual absolute
paths rooted at ``root_path`` (``"/"`` = root).
"""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path
from typing import Literal

from freechain.tools import Tool, tool

from .base import AgentMiddleware

__all__ = ["FilesystemFileSearchMiddleware"]


def _is_within_root(candidate: Path, root: Path) -> bool:
    try:
        return candidate.resolve().is_relative_to(root.resolve())
    except (OSError, ValueError):
        return False


def _expand_include_patterns(pattern: str) -> list[str] | None:
    if "}" in pattern and "{" not in pattern:
        return None
    expanded: list[str] = []

    def expand(current: str) -> None:
        start = current.find("{")
        if start == -1:
            expanded.append(current)
            return
        end = current.find("}", start)
        if end == -1:
            raise ValueError
        prefix = current[:start]
        suffix = current[end + 1 :]
        inner = current[start + 1 : end]
        if not inner:
            raise ValueError
        for option in inner.split(","):
            expand(prefix + option + suffix)

    try:
        expand(pattern)
    except ValueError:
        return None
    return expanded


def _is_valid_include_pattern(pattern: str) -> bool:
    if not pattern or any(char in pattern for char in ("\x00", "\n", "\r")):
        return False
    expanded = _expand_include_patterns(pattern)
    if expanded is None:
        return False
    try:
        for candidate in expanded:
            re.compile(fnmatch.translate(candidate))
    except re.error:
        return False
    return True


def _match_include_pattern(basename: str, pattern: str) -> bool:
    expanded = _expand_include_patterns(pattern)
    if not expanded:
        return False
    return any(fnmatch.fnmatch(basename, candidate) for candidate in expanded)


class FilesystemFileSearchMiddleware(AgentMiddleware):
    """Provide ``glob_search`` and ``grep_search`` tools over a root directory."""

    def __init__(
        self,
        *,
        root_path: str,
        use_ripgrep: bool = True,
        max_file_size_mb: int = 10,
    ) -> None:
        if max_file_size_mb <= 0:
            raise ValueError("max_file_size_mb must be > 0")
        self.root_path = Path(root_path).resolve()
        #: Accepted for LangChain API compatibility; the search is pure Python.
        self.use_ripgrep = use_ripgrep
        self.max_file_size_bytes = max_file_size_mb * 1024 * 1024

        @tool
        def glob_search(pattern: str, path: str = "/") -> str:
            """Fast file pattern matching tool that works with any codebase size.

            Supports glob patterns like `**/*.js` or `src/**/*.ts`. Returns
            matching file paths sorted by modification time (newest first).
            """
            try:
                base_full = self._resolve_path(path)
            except ValueError:
                return "No files found"
            if not base_full.exists() or not base_full.is_dir():
                return "No files found"
            if pattern.startswith("/") or any(part == ".." for part in pattern.split("/")):
                return "No files found"
            matching: list[tuple[float, str]] = []
            try:
                matches = list(base_full.glob(pattern))
            except (ValueError, OSError):
                return "No files found"
            for match in matches:
                if not match.is_file() or not _is_within_root(match, self.root_path):
                    continue
                try:
                    mtime = match.stat().st_mtime
                    relative = match.relative_to(self.root_path).as_posix()
                except (OSError, ValueError):
                    continue
                matching.append((mtime, f"/{relative}"))
            if not matching:
                return "No files found"
            matching.sort(key=lambda item: item[0], reverse=True)
            return "\n".join(path for _, path in matching)

        @tool
        def grep_search(
            pattern: str,
            path: str = "/",
            include: str | None = None,
            output_mode: Literal["files_with_matches", "content", "count"] = "files_with_matches",
        ) -> str:
            """Fast content search tool that searches file contents with regex.

            Supports `files_with_matches`, `content` (file:line:content) and
            `count` (file:count) output modes.
            """
            try:
                re.compile(pattern)
            except re.error as exc:
                return f"Invalid regex pattern: {exc}"
            if include and not _is_valid_include_pattern(include):
                return "Invalid include pattern"
            results = self._python_search(pattern, path, include)
            if not results:
                return "No matches found"
            return self._format_grep_results(results, output_mode)

        self._glob_tool = glob_search
        self._grep_tool = grep_search
        self.tools: tuple[Tool, ...] = (glob_search, grep_search)

    def _resolve_path(self, path: str) -> Path:
        if not path.startswith("/"):
            path = "/" + path
        if ".." in path or "~" in path:
            raise ValueError("Path traversal not allowed")
        relative = path.lstrip("/")
        full_path = (self.root_path / relative).resolve()
        try:
            full_path.relative_to(self.root_path)
        except ValueError:
            raise ValueError(f"Path outside root directory: {path}") from None
        return full_path

    def _python_search(
        self, pattern: str, base_path: str, include: str | None
    ) -> dict[str, list[tuple[int, str]]]:
        try:
            base_full = self._resolve_path(base_path)
        except ValueError:
            return {}
        if not base_full.exists():
            return {}
        regex = re.compile(pattern)
        results: dict[str, list[tuple[int, str]]] = {}
        if base_full.is_file():
            candidates = [base_full]
        else:
            candidates = []
            for walk_root, _dirs, files in os.walk(base_full, followlinks=False):
                for name in files:
                    candidates.append(Path(walk_root) / name)
        for file_path in candidates:
            if not _is_within_root(file_path, self.root_path):
                continue
            if not file_path.is_file():
                continue
            if include and not _match_include_pattern(file_path.name, include):
                continue
            try:
                if file_path.stat().st_size > self.max_file_size_bytes:
                    continue
                content = file_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            try:
                relative = file_path.relative_to(self.root_path).as_posix()
            except ValueError:
                continue
            virtual_path = f"/{relative}"
            for line_number, line in enumerate(content.splitlines(), 1):
                if regex.search(line):
                    results.setdefault(virtual_path, []).append((line_number, line))
        return results

    @staticmethod
    def _format_grep_results(
        results: dict[str, list[tuple[int, str]]],
        output_mode: str,
    ) -> str:
        if output_mode == "content":
            lines: list[str] = []
            for file_path in sorted(results):
                for line_number, line in results[file_path]:
                    lines.append(f"{file_path}:{line_number}:{line}")
            return "\n".join(lines)
        if output_mode == "count":
            return "\n".join(
                f"{file_path}:{len(results[file_path])}" for file_path in sorted(results)
            )
        return "\n".join(sorted(results))
