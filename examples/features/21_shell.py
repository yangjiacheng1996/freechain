"""Feature demo 21: shell short/long commands (offline, real subprocess)."""

from __future__ import annotations

from _common import banner, done

from freechain.agents.middleware import ShellToolMiddleware
from freechain.tools import ToolRuntime


def main() -> None:
    banner("shell: run_command blocks; background + wait")
    mw = ShellToolMiddleware(allowed_prefixes=["echo", "sleep"])
    tools = {t.name: t for t in mw.tools}
    out = tools["run_command"].invoke({"command": "echo short-cmd"})
    print(f"  short: {out!r}")
    placeholder = tools["run_background_command"].invoke(
        {"command": "echo bg-cmd"}, runtime=ToolRuntime(tool_call_id="c1")
    )
    waited = tools["wait_background_command"].invoke({"command": "echo bg-cmd", "timeout": 10})
    print(f"  background started: {placeholder.content[:30]!r}…")
    print(f"  waited result: {waited!r}")
    assert "bg-cmd" in waited
    done("21_shell")


if __name__ == "__main__":
    main()
