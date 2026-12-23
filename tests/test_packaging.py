"""Packaging-purity gate (AGENTS.md Q94).

Builds wheel + sdist from the working tree and asserts the contents stay
inside the whitelist:

* **wheel** — ``freechain/**`` (including ``py.typed``) + ``*.dist-info/**``;
* **sdist** — ``src/freechain/**`` + ``README.md`` / ``LICENSE`` /
  ``pyproject.toml`` / ``PKG-INFO`` (+ hatchling's automatic ``.gitignore``,
  harmless packaging metadata).

Tests, harness, examples, specs and dev docs must never ship (Q94), and the
sdist include-list in ``pyproject.toml`` is the mechanism — this gate pins it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parents[1]

_SDIST_ALLOWED_TOP_LEVEL = {
    "PKG-INFO",
    "README.md",
    "LICENSE",
    "pyproject.toml",
    # hatchling adds the repo .gitignore to sdists automatically; harmless
    # metadata, not dev content.
    ".gitignore",
}


def test_wheel_and_sdist_contain_only_whitelisted_files() -> None:
    uv = shutil.which("uv")
    if uv is None:  # pragma: no cover — uv is present in every supported env
        pytest.skip("uv not available")

    with tempfile.TemporaryDirectory() as tmp:
        out_dir = Path(tmp) / "dist"
        result = subprocess.run(
            [uv, "build", "--out-dir", str(out_dir)],
            cwd=_PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
            timeout=600,
        )
        assert result.returncode == 0, result.stderr

        wheels = sorted(out_dir.glob("*.whl"))
        sdists = sorted(out_dir.glob("*.tar.gz"))
        assert len(wheels) == 1, f"expected exactly one wheel, got {wheels}"
        assert len(sdists) == 1, f"expected exactly one sdist, got {sdists}"

        # -- wheel: freechain/** + dist-info only; py.typed preserved --------
        with zipfile.ZipFile(wheels[0]) as zf:
            wheel_names = zf.namelist()
        for name in wheel_names:
            assert name.startswith("freechain/") or ".dist-info/" in name, (
                f"non-whitelisted file in wheel: {name}"
            )
        assert "freechain/py.typed" in wheel_names, "wheel must preserve py.typed (Q94)"

        # -- sdist: src/freechain/** + whitelisted top-level docs only -------
        sdist = sdists[0]
        root = sdist.name[: -len(".tar.gz")]
        with tarfile.open(sdist) as tf:
            members = [n[len(root) + 1 :] for n in tf.getnames() if n.startswith(root + "/")]
        assert members, "sdist is empty"
        for member in members:
            top = member.split("/", 1)[0]
            assert member.startswith("src/freechain/") or top in _SDIST_ALLOWED_TOP_LEVEL, (
                f"non-whitelisted file in sdist: {member}"
            )
        assert any(m.startswith("src/freechain/") for m in members)
