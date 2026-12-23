"""Live E2E smoke for M3 middleware against real providers (Q64 / Q91).

Opt-in: skips unless ``FREECHAIN_LIVE_<PROVIDER>_API_KEY`` is exported.
Scenarios exercise middleware end-to-end with a real model: MCP tools over a
real stdio MCP server, shell commands, subagent delegation, HITL
interrupt/resume, and summarization.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pytest
from freegraph.contracts import Command

from freechain.agents import create_agent
from freechain.agents.middleware import (
    HumanInTheLoopMiddleware,
    MCPToolAdapter,
    ShellToolMiddleware,
    StdioTransport,
    SubAgentMiddleware,
    SubAgentSpec,
    SummarizationMiddleware,
)
from freechain.chat_models import init_chat_model
from freechain.messages import HumanMessage, ToolMessage
from freechain.tools import tool

_LIVE_TIMEOUT = 180.0

_PROVIDERS: dict[str, tuple[str, str, str]] = {
    "deepseek": (
        "FREECHAIN_LIVE_DEEPSEEK_API_KEY",
        "FREECHAIN_LIVE_DEEPSEEK_MODEL",
        "deepseek-flash",
    ),
    "minimax": (
        "FREECHAIN_LIVE_MINIMAX_API_KEY",
        "FREECHAIN_LIVE_MINIMAX_MODEL",
        "MiniMax-M4",
    ),
}

pytestmark = pytest.mark.parametrize("provider", ["deepseek", "minimax"])

_SERVER = Path(__file__).parent / "mcp_demo_server.py"


@tool
def mul(a: int, b: int) -> int:
    """Multiply two integers."""
    return a * b


@tool
def delete_file(path: str) -> str:
    """Delete a file."""
    return f"deleted {path}"


def _api_key(provider: str) -> str:
    key_env = _PROVIDERS[provider][0]
    api_key = os.environ.get(key_env)
    if not api_key:
        pytest.skip(f"{key_env} is not set; live M3 test skipped")
    return api_key


def _model(provider: str) -> Any:
    _, model_env, default_model = _PROVIDERS[provider]
    return init_chat_model(
        f"{provider}:{os.environ.get(model_env) or default_model}",
        api_key=_api_key(provider),
        timeout=_LIVE_TIMEOUT,
    )


def _tool_messages(result: Any) -> list[ToolMessage]:
    return [m for m in result["messages"] if isinstance(m, ToolMessage)]


def test_live_m3_mcp_tools_with_real_model(provider: str) -> None:
    adapter = MCPToolAdapter(transport=StdioTransport([sys.executable, str(_SERVER)]))
    agent = create_agent(
        _model(provider),
        adapter.tools(),
    )
    result = agent.invoke(
        {
            "messages": [
                HumanMessage("Use the add tool to compute 2 + 3. Reply with just the number.")
            ]
        }
    )
    tool_messages = _tool_messages(result)
    assert any(m.content == "5" for m in tool_messages)
    assert "5" in str(result["messages"][-1].content)
    adapter.close()


def test_live_m3_shell_command_with_real_model(provider: str) -> None:
    agent = create_agent(
        _model(provider),
        middleware=[ShellToolMiddleware(allowed_prefixes=["echo"])],
    )
    result = agent.invoke(
        {
            "messages": [
                HumanMessage("Use the run_command tool to execute exactly: echo live-shell-ok")
            ]
        }
    )
    tool_messages = _tool_messages(result)
    assert any("live-shell-ok" in m.content for m in tool_messages)


def test_live_m3_subagent_delegation_with_real_model(provider: str) -> None:
    live = _model(provider)
    agent = create_agent(
        live,
        middleware=[
            SubAgentMiddleware(
                [
                    SubAgentSpec(
                        name="helper",
                        description="Computes products with the mul tool",
                        model=live,
                        tools=[mul],
                    )
                ]
            )
        ],
    )
    result = agent.invoke(
        {
            "messages": [
                HumanMessage(
                    "Delegate to the subagent named helper: multiply 6 by 7 with the "
                    "mul tool. Report the number it returns."
                )
            ]
        }
    )
    tool_messages = _tool_messages(result)
    assert any("42" in m.content for m in tool_messages)
    assert "42" in str(result["messages"][-1].content)


def test_live_m3_hitl_approve_resume_with_real_model(provider: str) -> None:
    agent = create_agent(
        _model(provider),
        [delete_file],
        middleware=[HumanInTheLoopMiddleware({"delete_file": True})],
        checkpointer=_memory_saver(),
    )
    cfg = {"configurable": {"thread_id": f"live-hitl-{provider}"}}
    result = agent.invoke(
        {"messages": [HumanMessage("Call delete_file with path report.txt.")]},
        config=cfg,
    )
    state = agent.get_state(cfg)
    assert state is not None
    if not getattr(state, "interrupts", None):
        # Model answered without calling the gated tool; retry once with a
        # stricter instruction rather than failing the smoke.
        result = agent.invoke(
            {
                "messages": [
                    HumanMessage("You must call the delete_file tool with path report.txt now.")
                ]
            },
            config=cfg,
        )
        state = agent.get_state(cfg)
    assert state is not None and getattr(state, "interrupts", None)
    result = agent.invoke(Command(resume={"type": "approve"}), config=cfg)
    tool_messages = _tool_messages(result)
    assert any(m.content == "deleted report.txt" for m in tool_messages)


def _memory_saver() -> Any:
    from freegraph.persistence import MemorySaver

    return MemorySaver()


def test_live_m3_summarization_with_real_model(provider: str) -> None:
    live = _model(provider)
    agent = create_agent(
        live,
        middleware=[
            SummarizationMiddleware(
                live,
                trigger=("messages", 6),
                keep=("messages", 2),
            )
        ],
    )
    seed = [HumanMessage(f"note {i}: remember item {i}") for i in range(1, 13)]
    result = agent.invoke({"messages": seed})
    assert str(result["messages"][0].content).startswith(
        "Here is a summary of the conversation to date:"
    )
    assert any("item" in str(m.content) for m in result["messages"][:3])
