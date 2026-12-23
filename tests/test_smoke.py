"""M0 smoke tests: package identity and forbidden-module import gates."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import freechain

_FORBIDDEN_ROOTS = frozenset({"langchain", "langgraph", "langsmith", "deepagents"})


def test_version_is_string() -> None:
    assert isinstance(freechain.__version__, str)
    assert freechain.__version__


def test_py_typed_is_shipped() -> None:
    package_dir = Path(freechain.__file__).parent
    assert (package_dir / "py.typed").is_file()


def test_import_does_not_load_forbidden_modules() -> None:
    code = (
        "import sys, freechain\n"
        "bad = sorted({name.split('.')[0] for name in sys.modules})\n"
        "forbidden = {'langchain', 'langgraph', 'langsmith', 'deepagents'}\n"
        "print(','.join(name for name in bad if name in forbidden))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
    )
    assert result.stdout.strip() == "", result.stdout
