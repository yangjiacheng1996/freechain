"""Filesystem tools middleware (AGENTS.md Q81 / Q84 / Q90, M3 P4).

Injects file operation tools scoped strictly to an explicit ``root_path``:

* ``ls(path="/")`` — list entries (directories with a trailing ``/``);
* ``read_file(path, offset=0, limit=None)`` — read a text file;
* ``write_file(path, content)`` — create/overwrite a text file;
* ``edit_file(path, old_string, new_string, replace_all=False)`` — exact
  string replacement;
* ``delete_file(path)`` — delete a single regular file (directories are
  refused; nothing is ever deleted recursively);
* ``move_file(source, destination, overwrite=False)`` — move/rename a file
  inside the root (parent directories are created; overwrite is opt-in);
* ``apply_patch(patch)`` — apply a strict unified-diff text patch (see the
  boundary notes below; validate-all-then-write, atomic per-file replace).

Paths are virtual absolute paths rooted at ``root_path``.  Traversal patterns
(``..`` / ``~``), absolute escape and symlinks resolving outside the root are
rejected.  ``read_only=True`` omits the write tools.  Pair write tools with
``HumanInTheLoopMiddleware`` / ``ToolPermissionPolicyMiddleware`` for
approval-gated access when needed (Q90).

``apply_patch`` supports the following unified-diff subset only, and fails
loudly (``ToolException``, no file modified) on anything else:

* ``--- <path>`` / ``+++ <path>`` headers (``a/`` / ``b/`` prefixes stripped,
  ``diff --git`` lines tolerated); paths are relative to the workspace root;
* ``@@ -l,s +l,s @@`` hunks with context (space), removed (``-``) and added
  (``+``) lines; hunks must be in ascending order, non-overlapping, and match
  the declared line numbers exactly (no fuzz / offset search);
* not supported: creating/deleting files (``/dev/null``), renames, insertion-
  only hunks, ``\\ No newline at end of file`` markers, binary patches.
"""

from __future__ import annotations

import os
import re
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from freechain.tools import Tool, ToolException, tool

from .base import AgentMiddleware

__all__ = ["FilesystemMiddleware"]

_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass
class _Hunk:
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class _FilePatch:
    path: str
    hunks: list[_Hunk]


def _normalize_patch_path(raw: str) -> str:
    """Normalize a patch path to a workspace-root-relative path."""
    path = raw.strip()
    if path.startswith(("a/", "b/")):
        path = path[2:]
    if not path:
        raise ToolException("Patch path must not be empty")
    if path.startswith("/") or path.startswith("~"):
        raise ToolException(f"Patch path must be relative to the workspace root: {raw!r}")
    parts = path.split("/")
    if ".." in parts or "~" in parts:
        raise ToolException(f"Path traversal not allowed in patch path: {raw!r}")
    return path


def _parse_unified_patch(patch: str) -> list[_FilePatch]:
    """Parse a strict unified-diff patch into per-file hunks."""
    raw_lines = patch.splitlines()
    n = len(raw_lines)
    i = 0
    files: list[_FilePatch] = []
    while i < n:
        line = raw_lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("diff --git "):
            i += 1
            continue
        if not line.startswith("--- "):
            raise ToolException(f"Patch parse error at line {i + 1}: expected '--- <path>' header")
        old_spec = line[4:].split("\t", 1)[0].strip()
        i += 1
        if i >= n or not raw_lines[i].startswith("+++ "):
            raise ToolException(
                f"Patch parse error at line {i + 1}: expected '+++ <path>' after '---'"
            )
        new_spec = raw_lines[i][4:].split("\t", 1)[0].strip()
        i += 1
        if old_spec == "/dev/null" or new_spec == "/dev/null":
            raise ToolException(
                "apply_patch does not support creating or deleting files via /dev/null; "
                "use write_file / delete_file instead"
            )
        path = _normalize_patch_path(new_spec)
        old_path = _normalize_patch_path(old_spec)
        if old_path != path:
            raise ToolException("apply_patch does not support renames (--- and +++ paths differ)")
        hunks: list[_Hunk] = []
        while i < n and raw_lines[i].startswith("@@"):
            header = raw_lines[i]
            match = _HUNK_HEADER_RE.match(header)
            if not match:
                raise ToolException(
                    f"Patch parse error at line {i + 1}: malformed hunk header {header[:40]!r}"
                )
            old_start = int(match.group(1))
            old_count = int(match.group(2)) if match.group(2) is not None else 1
            new_start = int(match.group(3))
            new_count = int(match.group(4)) if match.group(4) is not None else 1
            i += 1
            body: list[tuple[str, str]] = []
            seen_old = seen_new = 0
            while i < n and (seen_old < old_count or seen_new < new_count):
                body_line = raw_lines[i]
                if body_line == "":
                    tag, text_line = " ", ""
                else:
                    tag, text_line = body_line[0], body_line[1:]
                if tag == "\\":
                    raise ToolException(
                        "apply_patch does not support '\\ No newline at end of file' markers"
                    )
                if tag not in (" ", "-", "+"):
                    raise ToolException(
                        f"Patch parse error at line {i + 1}: unexpected hunk line "
                        f"{body_line[:20]!r}"
                    )
                body.append((tag, text_line))
                if tag in (" ", "-"):
                    seen_old += 1
                if tag in (" ", "+"):
                    seen_new += 1
                i += 1
            if seen_old != old_count or seen_new != new_count:
                raise ToolException(
                    f"Patch parse error in hunk at line {old_start}: hunk line counts do not "
                    f"match the header (-{old_count} +{new_count})"
                )
            if i < n and raw_lines[i].startswith("\\"):
                raise ToolException(
                    "apply_patch does not support '\\ No newline at end of file' markers"
                )
            if old_count == 0:
                raise ToolException(
                    "apply_patch does not support insertion-only hunks (old range is empty)"
                )
            hunks.append(_Hunk(old_start, old_count, new_start, new_count, body))
        if not hunks:
            raise ToolException(f"Patch parse error: no hunks for {path!r}")
        files.append(_FilePatch(path, hunks))
    if not files:
        raise ToolException("Patch is empty: nothing to apply")
    return files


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

            @tool
            def delete_file(path: str) -> str:
                """Delete a single regular file within the workspace (directories are refused)."""
                candidate, target = self._check_target(path)
                if candidate.is_symlink():
                    raise ToolException(f"Refusing to delete a symlink: {path}")
                if not target.exists():
                    raise ToolException(f"File not found: {path}")
                if target.is_dir():
                    raise ToolException(
                        f"Refusing to delete a directory: {path} "
                        "(only single files can be deleted; nothing is deleted recursively)"
                    )
                if not target.is_file():
                    raise ToolException(f"Not a regular file: {path}")
                target.unlink()
                return f"Deleted {self._virtual(target)}"

            @tool
            def move_file(source: str, destination: str, overwrite: bool = False) -> str:
                """Move or rename a file within the workspace.

                Parent directories are created automatically; overwriting an
                existing destination requires ``overwrite=True``.
                """
                src_candidate, src = self._check_target(source)
                dst_candidate, dst = self._check_target(destination)
                if src_candidate.is_symlink():
                    raise ToolException(f"Refusing to move a symlink: {source}")
                if not src.exists():
                    raise ToolException(f"Source not found: {source}")
                if src.is_dir():
                    raise ToolException(
                        f"Source is a directory (only files can be moved): {source}"
                    )
                if not src.is_file():
                    raise ToolException(f"Source is not a regular file: {source}")
                if dst_candidate.is_symlink():
                    raise ToolException(f"Refusing to overwrite a symlink: {destination}")
                if src == dst:
                    raise ToolException("Source and destination are the same path")
                if dst.exists():
                    if dst.is_dir():
                        raise ToolException(f"Destination is a directory: {destination}")
                    if not overwrite:
                        raise ToolException(
                            f"Destination already exists: {destination} "
                            "(pass overwrite=True to replace it)"
                        )
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.replace(src, dst)
                return f"Moved {self._virtual(src)} -> {self._virtual(dst)}"

            @tool
            def apply_patch(patch: str) -> str:
                """Apply a unified-diff text patch within the workspace (strict, all-or-nothing)."""
                if not patch.strip():
                    raise ToolException("Patch is empty: nothing to apply")
                planned: list[tuple[Path, str, str]] = []
                summaries: list[str] = []
                for file_patch in _parse_unified_patch(patch):
                    virtual, hunks, added, removed, updated, target, original = self._prepare_patch(
                        file_patch
                    )
                    planned.append((target, updated, original))
                    summaries.append(f"{virtual} (+{added} -{removed}, {hunks} hunk(s))")
                self._commit_patch(planned)
                return f"Patched {len(planned)} file(s): " + "; ".join(summaries)

            tools.extend([write_file, edit_file, delete_file, move_file, apply_patch])

        self.tools: tuple[Tool, ...] = tuple(tools)

    # -- safety / helpers ---------------------------------------------------

    def _within_root(self, path: Path) -> bool:
        try:
            return path.resolve().is_relative_to(self.root_path)
        except (OSError, ValueError):
            return False

    def _check_target(self, path: str) -> tuple[Path, Path]:
        """Validate traversal/escape and return ``(candidate, resolved)`` paths."""
        if not path.startswith("/"):
            path = "/" + path
        if ".." in path.split("/") or "~" in path:
            raise ToolException("Path traversal not allowed")
        candidate = self.root_path / path.lstrip("/")
        resolved = candidate.resolve()
        try:
            resolved.relative_to(self.root_path)
        except ValueError:
            raise ToolException(f"Path outside root directory: {path}") from None
        return candidate, resolved

    def _resolve(self, path: str) -> Path:
        return self._check_target(path)[1]

    def _virtual(self, path: Path) -> str:
        return "/" + path.relative_to(self.root_path).as_posix()

    def _prepare_patch(self, file_patch: _FilePatch) -> tuple[str, int, int, int, str, Path, str]:
        """Validate one file's hunks in memory.

        Returns ``(virtual, hunks, added, removed, updated, target, original)``.
        """
        virtual = "/" + file_patch.path
        candidate, target = self._check_target(virtual)
        if candidate.is_symlink():
            raise ToolException(f"Refusing to patch a symlink: {virtual}")
        if not target.exists() or not target.is_file():
            raise ToolException(f"File not found: {virtual}")
        try:
            original = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ToolException(f"File is not valid UTF-8 text: {virtual}") from exc
        had_newline = original.endswith("\n")
        lines = original.split("\n")
        if had_newline:
            lines = lines[:-1]
        previous_end = 0
        for index, hunk in enumerate(file_patch.hunks, start=1):
            if hunk.old_start < previous_end + 1:
                raise ToolException(
                    f"Hunk {index} of {virtual} is out of order or overlaps a previous hunk"
                )
            previous_end = hunk.old_start + hunk.old_count - 1
        added = removed = 0
        for hunk in sorted(file_patch.hunks, key=lambda item: item.old_start, reverse=True):
            start = hunk.old_start - 1
            expected = [text for tag, text in hunk.lines if tag in (" ", "-")]
            replacement = [text for tag, text in hunk.lines if tag in (" ", "+")]
            actual = lines[start : start + hunk.old_count]
            if actual != expected:
                raise ToolException(
                    f"Hunk at line {hunk.old_start} of {virtual} does not match the file content"
                )
            lines[start : start + hunk.old_count] = replacement
            added += sum(1 for tag, _ in hunk.lines if tag == "+")
            removed += sum(1 for tag, _ in hunk.lines if tag == "-")
        updated = "\n".join(lines) + ("\n" if had_newline else "")
        return virtual, len(file_patch.hunks), added, removed, updated, target, original

    @staticmethod
    def _stage_file(target: Path, content: str) -> Path:
        """Write ``content`` to a same-directory temp file; return its path."""
        fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".freechain-", suffix=".tmp")
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
        except BaseException:
            try:
                tmp_path.unlink()
            except OSError:
                pass
            raise
        return tmp_path

    def _commit_patch(self, planned: Sequence[tuple[Path, str, str]]) -> None:
        """Two-phase commit for apply_patch.

        Phase 1 stages every updated content in a same-directory temp file; any
        staging failure removes all temp files and touches no target.  Phase 2
        runs ``os.replace`` per file; if one replace fails (rare I/O error),
        files already replaced are best-effort restored from their in-memory
        originals and the remaining temp files are removed.
        """
        staged: list[tuple[Path, Path, str]] = []
        try:
            for target, updated, original in planned:
                staged.append((self._stage_file(target, updated), target, original))
        except BaseException:
            for tmp_path, _target, _original in staged:
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            raise
        replaced: list[tuple[Path, str]] = []
        try:
            for tmp_path, target, original in staged:
                os.replace(tmp_path, target)
                replaced.append((target, original))
        except BaseException:
            for tmp_path, _target, _original in staged[len(replaced) :]:
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            for target, original in reversed(replaced):
                try:
                    restore_tmp = self._stage_file(target, original)
                    os.replace(restore_tmp, target)
                except OSError:
                    pass
            raise
