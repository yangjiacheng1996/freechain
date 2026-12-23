"""Contract tests for ShellToolMiddleware (short blocking + long background).

POSIX-only: the commands exercised below use POSIX shell syntax (``;``,
``1>&2``, ``sleep``, ``true``); on Windows ``shell=True`` spawns ``cmd.exe``
where these do not parse.  The middleware itself works on Windows for simple
commands; the suite skips there until cross-platform fixtures land.
"""

from __future__ import annotations

import sys
from typing import Any

import pytest

from freechain.agents import Runtime, create_agent
from freechain.agents.middleware import ShellToolMiddleware
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.tools import ToolException, ToolRuntime

pytestmark = pytest.mark.skipif(
    sys.platform == "win32",
    reason="POSIX shell syntax (sleep / ; / 1>&2); Windows runs cmd.exe",
)


def _tool(mw: ShellToolMiddleware, name: str) -> Any:
    return next(tool for tool in mw.tools if tool.name == name)


def test_run_command_output_stderr_and_exit_code() -> None:
    mw = ShellToolMiddleware()
    run = _tool(mw, "run_command")
    assert run.invoke({"command": "echo out; echo err 1>&2"}) == "out\nerr\n"
    assert run.invoke({"command": "exit 3"}) == "[exit code 3]"
    assert run.invoke({"command": "true"}) == "(no output)"


def test_run_command_timeout_kills_process() -> None:
    mw = ShellToolMiddleware()
    result = _tool(mw, "run_command").invoke({"command": "sleep 5", "timeout": 0.3})
    assert "timed out after 0.3s and was killed" in result


def test_allowed_prefixes_allowlist() -> None:
    mw = ShellToolMiddleware(allowed_prefixes=["echo", "ls"])
    run = _tool(mw, "run_command")
    assert run.invoke({"command": "echo ok"}) == "ok\n"
    with pytest.raises(ToolException, match="not allowed"):
        run.invoke({"command": "rm -rf /"})
    with pytest.raises(ToolException, match="not allowed"):
        _tool(mw, "run_background_command").invoke(
            {"command": "whoami"}, runtime=ToolRuntime(tool_call_id="c1")
        )


def test_background_placeholder_wait_and_idle_injection() -> None:
    mw = ShellToolMiddleware()
    start = _tool(mw, "run_background_command")
    wait = _tool(mw, "wait_background_command")
    runtime = ToolRuntime(tool_call_id="call-9")
    placeholder = start.invoke({"command": "echo injected-output"}, runtime=runtime)
    assert isinstance(placeholder, ToolMessage)
    assert "Background command started" in placeholder.content
    assert placeholder.tool_call_id == "call-9"

    output = wait.invoke({"command_id": placeholder.id})
    assert "injected-output" in output

    # The idle-boundary hook replaces the placeholder in place (same id).
    update = mw.before_model({"messages": [placeholder]}, Runtime())
    assert update is not None
    (replaced,) = update["messages"]
    assert replaced.id == placeholder.id
    assert replaced.tool_call_id == "call-9"
    assert "injected-output" in replaced.content
    # A second hook pass is a no-op (already injected).
    assert mw.before_model({"messages": [replaced]}, Runtime()) is None


def test_agent_background_flow_replaces_placeholder() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "b1",
                        "name": "run_background_command",
                        "args": {"command": "sleep 0.2; echo bg-result"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "w1",
                        "name": "wait_background_command",
                        "args": {"command": "sleep 0.2; echo bg-result"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    mw = ShellToolMiddleware()
    agent = create_agent(model, middleware=[mw])
    result = agent.invoke({"messages": [HumanMessage("run")]})
    contents = [str(m.content) for m in result["messages"] if isinstance(m, ToolMessage)]
    # The wait tool blocked on the command prefix and returned the output...
    assert any("bg-result" in c for c in contents)
    # ...and the idle-boundary hook replaced the placeholder in place.
    assert not any(c.startswith("Background command started") for c in contents)
    assert result["messages"][-1].content == "done"


def test_background_timeout_reports_kill() -> None:
    mw = ShellToolMiddleware()
    placeholder = _tool(mw, "run_background_command").invoke(
        {"command": "sleep 5", "timeout": 0.2}, runtime=ToolRuntime(tool_call_id="c1")
    )
    output = _tool(mw, "wait_background_command").invoke(
        {"command_id": placeholder.id, "timeout": 5}
    )
    assert "timed out after 0.2s and was killed" in output


def test_background_unknown_id_and_cap_and_validation() -> None:
    mw = ShellToolMiddleware(max_background=1)
    with pytest.raises(ToolException, match="unknown background command"):
        _tool(mw, "wait_background_command").invoke({"command_id": "bg_nope"})
    first = _tool(mw, "run_background_command").invoke(
        {"command": "sleep 1"}, runtime=ToolRuntime(tool_call_id="c1")
    )
    with pytest.raises(ToolException, match="too many background commands"):
        _tool(mw, "run_background_command").invoke(
            {"command": "sleep 1"}, runtime=ToolRuntime(tool_call_id="c2")
        )
    _tool(mw, "wait_background_command").invoke({"command_id": first.id, "timeout": 5})

    with pytest.raises(ValueError):
        ShellToolMiddleware(timeout=0)
    with pytest.raises(ValueError):
        ShellToolMiddleware(background_timeout=-1)
    with pytest.raises(ValueError):
        ShellToolMiddleware(max_background=0)


def test_before_model_none_without_finished_commands() -> None:
    mw = ShellToolMiddleware()
    assert mw.before_model({"messages": []}, Runtime()) is None


def test_shell_node_cost_and_tool_schemas() -> None:
    mw = ShellToolMiddleware()
    schemas = {
        tool.name: list(tool.tool_schema()["function"]["parameters"]["properties"])
        for tool in mw.tools
    }
    assert schemas == {
        "run_command": ["command", "timeout"],
        "run_background_command": ["command", "timeout"],
        "wait_background_command": ["command_id", "timeout", "command"],
    }
    model = FakeChatModel([AIMessage(content="ok")])
    baseline = {n.id for n in create_agent(model).get_graph().nodes}
    nodes = {n.id for n in create_agent(model, middleware=[mw]).get_graph().nodes}
    assert nodes - baseline == {"before_model", "tools"}
