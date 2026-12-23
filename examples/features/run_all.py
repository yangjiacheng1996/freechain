"""Run every feature demo offline and print a one-line summary per feature.

Usage::

    uv run python examples/features/run_all.py

Each demo is a subprocess; exit code is non-zero if any demo fails.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

FEATURES_DIR = Path(__file__).parent
DEMO_PREFIX = "[OK] "


def main() -> int:
    scripts = sorted(p for p in FEATURES_DIR.glob("[0-9][0-9]_*.py"))
    failures: list[str] = []
    for script in scripts:
        proc = subprocess.run(
            [sys.executable, str(script)],
            capture_output=True,
            text=True,
            cwd=str(FEATURES_DIR),
            timeout=120,
        )
        slug = script.stem
        ok = proc.returncode == 0 and any(
            line.startswith(DEMO_PREFIX) for line in proc.stdout.splitlines()
        )
        status = "PASS" if ok else "FAIL"
        print(f"{status}  {slug}")
        if not ok:
            failures.append(slug)
            tail = (proc.stderr or proc.stdout).strip().splitlines()
            for line in tail[-6:]:
                print(f"      | {line}")
    print(f"\n{len(scripts) - len(failures)}/{len(scripts)} feature demos passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
