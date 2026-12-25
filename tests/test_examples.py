"""Gate: the shipped example runs offline from a clean subprocess (Q6 / Q94).

``examples/quickstart.py`` is the runnable vertical slice of the M1 milestone;
it must keep working with zero network, zero accounts and zero API keys.  The
example is deliberately outside the package whitelist (Q94: sdist / wheel ship
only ``src/freechain`` + docs), so this test is its only automation hook.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_quickstart_example_runs_offline() -> None:
    result = subprocess.run(
        [sys.executable, str(_PROJECT_ROOT / "examples" / "quickstart.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
        cwd=_PROJECT_ROOT,
        timeout=120,
    )
    assert result.returncode == 0, f"example failed:\n{result.stderr}"
    assert "QUICKSTART OK" in result.stdout
    # the trace must show the full ReAct loop: tool call -> tool result -> answer
    assert "tool" in result.stdout
    assert "Beijing is sunny" in result.stdout
    # turn 2 proves the checkpointer restored history
    assert "history now holds 6 messages" in result.stdout
    # a clean run leaves stderr empty (no warnings, no accidental egress noise)
    assert result.stderr == ""


def test_middleware_tour_example_runs_offline() -> None:
    result = subprocess.run(
        [sys.executable, str(_PROJECT_ROOT / "examples" / "middleware_tour.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
        cwd=_PROJECT_ROOT,
        timeout=120,
    )
    assert result.returncode == 0, f"example failed:\n{result.stderr}"
    assert "MIDDLEWARE TOUR OK" in result.stdout
    # the tour must demonstrate the headline M3 behaviors
    assert "[REDACTED_EMAIL]" in result.stdout
    assert "interrupt: name=delete_file" in result.stdout
    assert "Model call limits exceeded" in result.stdout
    assert result.stderr == ""


def test_interaction_demo_example_runs_offline() -> None:
    result = subprocess.run(
        [sys.executable, str(_PROJECT_ROOT / "examples" / "interaction_demo.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
        cwd=_PROJECT_ROOT,
        timeout=120,
    )
    assert result.returncode == 0, f"example failed:\n{result.stderr}"
    assert "INTERACTION DEMO OK" in result.stdout
    assert "question interrupt" in result.stdout
    assert "approval interrupt" in result.stdout
    assert result.stderr == ""


def test_feature_demos_run_all() -> None:
    result = subprocess.run(
        [sys.executable, str(_PROJECT_ROOT / "examples" / "features" / "run_all.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
        cwd=_PROJECT_ROOT,
        timeout=600,
    )
    assert result.returncode == 0, f"feature demos failed:\n{result.stdout[-2000:]}"
    assert "24/24 feature demos passed" in result.stdout
