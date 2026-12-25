"""Tests for the FilesystemMiddleware delete/move/apply_patch extensions."""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any

import pytest

from freechain.agents.middleware import FilesystemMiddleware
from freechain.tools import Tool, ToolException


def _tools(mw: FilesystemMiddleware) -> dict[str, Tool]:
    return {tool.name: tool for tool in mw.tools}


def _unified(old: str, new: str, path: str = "a.txt") -> str:
    return "".join(
        difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        )
    )


# ---------------------------------------------------------------------------
# delete_file
# ---------------------------------------------------------------------------


def test_delete_file_ok_and_errors(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    (tmp_path / "dir").mkdir()
    (tmp_path / "dir" / "inner.txt").write_text("y", encoding="utf-8")
    tools = _tools(FilesystemMiddleware(str(tmp_path)))
    assert tools["delete_file"].invoke({"path": "/a.txt"}) == "Deleted /a.txt"
    assert not (tmp_path / "a.txt").exists()
    with pytest.raises(ToolException, match="File not found"):
        tools["delete_file"].invoke({"path": "/a.txt"})
    with pytest.raises(ToolException, match="directory"):
        tools["delete_file"].invoke({"path": "/dir"})
    # nothing is deleted recursively
    assert (tmp_path / "dir" / "inner.txt").exists()
    for bad in ("/../a.txt", "/~", "/a/../../x.txt"):
        with pytest.raises(ToolException):
            tools["delete_file"].invoke({"path": bad})


def test_delete_file_rejects_symlinks(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    try:
        (root / "escape.txt").symlink_to(outside)
        (root / "inside.txt").write_text("data", encoding="utf-8")
        (root / "link.txt").symlink_to(root / "inside.txt")
    except OSError:  # pragma: no cover
        pytest.skip("symlinks unavailable")
    tools = _tools(FilesystemMiddleware(str(root)))
    with pytest.raises(ToolException, match="outside|Outside"):
        tools["delete_file"].invoke({"path": "/escape.txt"})
    with pytest.raises(ToolException, match="symlink"):
        tools["delete_file"].invoke({"path": "/link.txt"})
    assert outside.read_text() == "secret"
    assert (root / "inside.txt").exists()


# ---------------------------------------------------------------------------
# move_file
# ---------------------------------------------------------------------------


def test_move_file_ok_overwrite_and_errors(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("A", encoding="utf-8")
    (tmp_path / "b.txt").write_text("B", encoding="utf-8")
    (tmp_path / "dir").mkdir()
    tools = _tools(FilesystemMiddleware(str(tmp_path)))
    assert (
        tools["move_file"].invoke({"source": "/a.txt", "destination": "/sub/dir/c.txt"})
        == "Moved /a.txt -> /sub/dir/c.txt"
    )
    assert (tmp_path / "sub" / "dir" / "c.txt").read_text() == "A"
    assert not (tmp_path / "a.txt").exists()
    with pytest.raises(ToolException, match="exists"):
        tools["move_file"].invoke({"source": "/sub/dir/c.txt", "destination": "/b.txt"})
    assert (tmp_path / "b.txt").read_text() == "B"
    assert (
        tools["move_file"].invoke(
            {"source": "/sub/dir/c.txt", "destination": "/b.txt", "overwrite": True}
        )
        == "Moved /sub/dir/c.txt -> /b.txt"
    )
    assert (tmp_path / "b.txt").read_text() == "A"
    with pytest.raises(ToolException, match="Source not found"):
        tools["move_file"].invoke({"source": "/missing", "destination": "/x"})
    with pytest.raises(ToolException, match="directory"):
        tools["move_file"].invoke({"source": "/dir", "destination": "/x"})
    with pytest.raises(ToolException, match="directory"):
        tools["move_file"].invoke({"source": "/b.txt", "destination": "/dir"})
    with pytest.raises(ToolException, match="same"):
        tools["move_file"].invoke({"source": "/b.txt", "destination": "/b.txt"})
    with pytest.raises(ToolException, match="traversal"):
        tools["move_file"].invoke({"source": "/b.txt", "destination": "/../escape.txt"})
    with pytest.raises(ToolException, match="traversal"):
        tools["move_file"].invoke({"source": "/../inside.txt", "destination": "/x"})


def test_move_file_symlink_escape_rejected(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    (root / "src.txt").write_text("S", encoding="utf-8")
    try:
        (root / "outdir").symlink_to(outside_dir)
        (root / "link.txt").symlink_to(root / "src.txt")
    except OSError:  # pragma: no cover
        pytest.skip("symlinks unavailable")
    tools = _tools(FilesystemMiddleware(str(root)))
    with pytest.raises(ToolException, match="outside|Outside"):
        tools["move_file"].invoke({"source": "/src.txt", "destination": "/outdir/x.txt"})
    with pytest.raises(ToolException, match="symlink"):
        tools["move_file"].invoke({"source": "/link.txt", "destination": "/dst.txt"})
    with pytest.raises(ToolException, match="symlink"):
        tools["move_file"].invoke({"source": "/src.txt", "destination": "/link.txt"})
    assert (root / "src.txt").read_text() == "S"
    assert not any(outside_dir.iterdir())


# ---------------------------------------------------------------------------
# apply_patch
# ---------------------------------------------------------------------------


def test_apply_patch_single_file(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")
    patch = _unified("one\ntwo\nthree\n", "one\nTWO\nthree\n")
    tools = _tools(FilesystemMiddleware(str(tmp_path)))
    result = tools["apply_patch"].invoke({"patch": patch})
    assert result == "Patched 1 file(s): /a.txt (+1 -1, 1 hunk(s))"
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "one\nTWO\nthree\n"
    temp_leftovers = [p.name for p in tmp_path.iterdir() if p.name.startswith(".freechain-")]
    assert temp_leftovers == []


def test_apply_patch_multi_hunk_and_multi_file(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("1\n2\n3\n4\n5\n6\n7\n8\n9\n10\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("alpha\nbeta\n", encoding="utf-8")
    old_a = "1\n2\n3\n4\n5\n6\n7\n8\n9\n10\n"
    new_a = "1\nTWO\n3\n4\n5\n6\n7\n8\n9\nTEN\n"
    patch = _unified(old_a, new_a, "a.txt") + _unified("alpha\nbeta\n", "alpha\nBETA\n", "b.txt")
    tools = _tools(FilesystemMiddleware(str(tmp_path)))
    result = tools["apply_patch"].invoke({"patch": patch})
    assert result.startswith("Patched 2 file(s): ")
    assert "/a.txt (+2 -2, 2 hunk(s))" in result
    assert "/b.txt (+1 -1, 1 hunk(s))" in result
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == new_a
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "alpha\nBETA\n"


def test_apply_patch_mismatch_is_all_or_nothing(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")
    good = _unified("one\ntwo\nthree\n", "one\nTWO\nthree\n", "a.txt")
    bad = "\n".join(
        [
            "--- a/b.txt",
            "+++ b/b.txt",
            "@@ -1,2 +1,2 @@",
            " wrong context",
            "-old",
            "+new",
            "",
        ]
    )
    (tmp_path / "b.txt").write_text("actual\ncontent\n", encoding="utf-8")
    tools = _tools(FilesystemMiddleware(str(tmp_path)))
    with pytest.raises(ToolException, match="does not match"):
        tools["apply_patch"].invoke({"patch": good + bad})
    # nothing changed, valid file included
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "one\ntwo\nthree\n"
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "actual\ncontent\n"


def test_apply_patch_rejects_unsupported_and_unsafe(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("one\ntwo\n", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("secret\n", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    (root / "a.txt").write_text("one\ntwo\n", encoding="utf-8")
    try:
        (root / "link.txt").symlink_to(outside)
        (root / "linkin.txt").symlink_to(root / "a.txt")
    except OSError:  # pragma: no cover
        pytest.skip("symlinks unavailable")
    tools = _tools(FilesystemMiddleware(str(root)))

    with pytest.raises(ToolException, match="empty|Empty"):
        tools["apply_patch"].invoke({"patch": "  \n"})
    with pytest.raises(ToolException, match="File not found"):
        tools["apply_patch"].invoke({"patch": _unified("x\n", "y\n", "missing.txt")})
    with pytest.raises(ToolException, match="relative"):
        tools["apply_patch"].invoke({"patch": _unified("x\n", "y\n", "/etc/passwd")})
    with pytest.raises(ToolException, match="traversal"):
        tools["apply_patch"].invoke({"patch": _unified("x\n", "y\n", "../outside.txt")})
    with pytest.raises(ToolException, match="outside|Outside"):
        tools["apply_patch"].invoke({"patch": _unified("secret\n", "pwned\n", "link.txt")})
    with pytest.raises(ToolException, match="symlink"):
        tools["apply_patch"].invoke({"patch": _unified("one\ntwo\n", "one\nTWO\n", "linkin.txt")})
    with pytest.raises(ToolException, match="dev/null"):
        tools["apply_patch"].invoke({"patch": "--- /dev/null\n+++ b/new.txt\n@@ -0,0 +1 @@\n+x\n"})
    with pytest.raises(ToolException, match="renames"):
        tools["apply_patch"].invoke(
            {"patch": "--- a/a.txt\n+++ b/b.txt\n@@ -1 +1 @@\n-one\n+ONE\n"}
        )
    with pytest.raises(ToolException, match="No newline"):
        tools["apply_patch"].invoke(
            {
                "patch": (
                    "--- a/a.txt\n+++ b/a.txt\n@@ -1,2 +1,2 @@\n one\n-two\n+TWO\n"
                    "\\ No newline at end of file\n"
                )
            }
        )
    with pytest.raises(ToolException, match="malformed"):
        tools["apply_patch"].invoke({"patch": "--- a/a.txt\n+++ b/a.txt\n@@ bogus @@\n"})
    with pytest.raises(ToolException, match="counts"):
        tools["apply_patch"].invoke(
            {"patch": "--- a/a.txt\n+++ b/a.txt\n@@ -1,3 +1,3 @@\n one\n-two\n+TWO\n"}
        )
    with pytest.raises(ToolException, match="insertion-only"):
        tools["apply_patch"].invoke({"patch": "--- a/a.txt\n+++ b/a.txt\n@@ -1,0 +2,1 @@\n+new\n"})
    with pytest.raises(ToolException, match="out of order"):
        tools["apply_patch"].invoke(
            {
                "patch": "\n".join(
                    [
                        "--- a/a.txt",
                        "+++ b/a.txt",
                        "@@ -2,1 +2,1 @@",
                        "-two",
                        "+TWO",
                        "@@ -1,1 +1,1 @@",
                        "-one",
                        "+ONE",
                        "",
                    ]
                )
            }
        )
    assert (root / "a.txt").read_text(encoding="utf-8") == "one\ntwo\n"
    assert outside.read_text(encoding="utf-8") == "secret\n"


def test_read_only_omits_new_tools(tmp_path: Path) -> None:
    read_only = FilesystemMiddleware(str(tmp_path), read_only=True)
    assert [tool.name for tool in read_only.tools] == ["ls", "read_file"]


def test_apply_patch_rolls_back_on_replace_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    (tmp_path / "a.txt").write_text("one\ntwo\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("alpha\nbeta\n", encoding="utf-8")
    patch = _unified("one\ntwo\n", "one\nTWO\n", "a.txt") + _unified(
        "alpha\nbeta\n", "alpha\nBETA\n", "b.txt"
    )
    real_replace = os.replace

    def flaky_replace(src: Any, dst: Any) -> None:
        if Path(str(dst)).name == "b.txt" and str(src).endswith(".tmp"):
            raise OSError("simulated disk error")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky_replace)
    tools = _tools(FilesystemMiddleware(str(tmp_path)))
    with pytest.raises(OSError, match="simulated"):
        tools["apply_patch"].invoke({"patch": patch})
    # a.txt had been replaced first; the failed commit restores its original
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "one\ntwo\n"
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "alpha\nbeta\n"
    leftovers = [p.name for p in tmp_path.iterdir() if p.name.startswith(".freechain-")]
    assert leftovers == []
