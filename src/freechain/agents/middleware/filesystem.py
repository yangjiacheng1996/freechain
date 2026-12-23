"""Filesystem tools middleware (AGENTS.md Q81 / Q84 / Q90, M3 P4).

Injects file operation tools scoped strictly to an explicit ``root_path``:

* ``ls(path="/")`` — list entries (directories with a trailing ``/``);
* ``read_file(path, offset=0, limit=None)`` — read a text file;
* ``write_file(path, content)`` — create/overwrite a text file;
* ``edit_file(path, old_string, new_string, replace_all=False)`` — exact
  string replacement.

Paths are virtual absolute paths rooted at ``root_path``.  Traversal patterns
(``..`` / ``~``), absolute escape and symlinks resolving outside the root are
rejected.  ``read_only=True`` omits the write tools.  Pair write tools with
``HumanInTheLoopMiddleware`` for approval-gated access when needed (Q90).
"""

from __future__ import annotations

from pathlib import Path

from freechain.tools import Tool, ToolException, tool

from .base import AgentMiddleware

__all__ = ["FilesystemMiddleware"]


class FilesystemMiddleware(AgentMiddleware):
    """Provide root-scoped file read/write/edit/list tools."""

    def __init__(self, root_path: str, *, read_only: bool = False) -> None:
        self.root_path = Path(root_path).resolve()
        self.read_only = read_only

        @tool
        def ls(path: str = "/") -> str:
            """List files and directories at the given path within the workspace."""
            target = self._resolve(path)
            if not target.exists():
                raise ToolException(f"Path not found: {path}")
            if not target.is_dir():
                raise ToolException(f"Not a directory: {path}")
            entries: list[str] = []
            for child in sorted(target.iterdir(), key=lambda item: item.name):
                try:
                    child.relative_to(self.root_path)
                except ValueError:
                    continue
                if not self._within_root(child):
                    continue
                relative = "/" + child.relative_to(self.root_path).as_posix()
                entries.append(relative + ("/" if child.is_dir() else ""))
            return "\n".join(entries) if entries else "No files found"

        @tool
        def read_file(path: str, offset: int = 0, limit: int | None = None) -> str:
            """Read a text file, optionally returning a slice of lines."""
            if offset < 0:
                raise ToolException("offset must be >= 0")
            if limit is not None and limit < 0:
                raise ToolException("limit must be >= 0 or None")
            target = self._resolve(path)
            if not target.exists() or not target.is_file():
                raise ToolException(f"File not found: {path}")
            try:
                content = target.read_text(encoding="utf-8")
            except UnicodeDecodeError as exc:
                raise ToolException(f"File is not valid UTF-8 text: {path}") from exc
            if offset == 0 and limit is None:
                return content
            lines = content.splitlines()
            sliced = lines[offset : offset + limit if limit is not None else None]
            return "\n".join(sliced)

        tools: list[Tool] = [ls, read_file]
        if not read_only:

            @tool
            def write_file(path: str, content: str) -> str:
                """Create or overwrite a UTF-8 text file within the workspace."""
                target = self._resolve(path)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                return f"Wrote {len(content)} characters to {self._virtual(target)}"

            @tool
            def edit_file(
                path: str,
                old_string: str,
                new_string: str,
                replace_all: bool = False,
            ) -> str:
                """Replace an exact string in a file (optionally all occurrences)."""
                if not old_string:
                    raise ToolException("old_string must not be empty")
                target = self._resolve(path)
                if not target.exists() or not target.is_file():
                    raise ToolException(f"File not found: {path}")
                content = target.read_text(encoding="utf-8")
                occurrences = content.count(old_string)
                if occurrences == 0:
                    raise ToolException(f"old_string not found in {path}")
                if occurrences > 1 and not replace_all:
                    raise ToolException(
                        f"old_string occurs {occurrences} times in {path}; "
                        "pass replace_all=True to replace every occurrence"
                    )
                updated = (
                    content.replace(old_string, new_string)
                    if replace_all
                    else content.replace(old_string, new_string, 1)
                )
                target.write_text(updated, encoding="utf-8")
                return f"Edited {self._virtual(target)} ({occurrences} replacement(s))"

            tools.extend([write_file, edit_file])

        self.tools: tuple[Tool, ...] = tuple(tools)

    def _within_root(self, path: Path) -> bool:
        try:
            return path.resolve().is_relative_to(self.root_path)
        except (OSError, ValueError):
            return False

    def _resolve(self, path: str) -> Path:
        if not path.startswith("/"):
            path = "/" + path
        if ".." in path.split("/") or "~" in path:
            raise ToolException("Path traversal not allowed")
        relative = path.lstrip("/")
        full_path = (self.root_path / relative).resolve()
        try:
            full_path.relative_to(self.root_path)
        except ValueError:
            raise ToolException(f"Path outside root directory: {path}") from None
        return full_path

    def _virtual(self, path: Path) -> str:
        return "/" + path.relative_to(self.root_path).as_posix()
