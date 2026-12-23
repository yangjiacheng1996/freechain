"""Live E2E against a **real** MCP stdio server (official Python SDK).

No API key needed: the server is a local subprocess speaking real MCP
JSON-RPC over stdio.  Skipped when the ``e2e`` dependency group is not
installed.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp", reason="e2e group not installed; run: uv sync")

from freechain.agents import create_agent  # noqa: E402
from freechain.agents.middleware import MCPToolAdapter, StdioTransport  # noqa: E402
from freechain.chat_models import FakeChatModel  # noqa: E402
from freechain.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402

_SERVER = Path(__file__).parent / "mcp_demo_server.py"


def _adapter() -> MCPToolAdapter:
    return MCPToolAdapter(transport=StdioTransport([sys.executable, str(_SERVER)]))


def test_real_mcp_server_tool_listing_and_call() -> None:
    adapter = _adapter()
    tools = {tool.name: tool for tool in adapter.tools()}
    assert set(tools) == {"add", "whoami"}
    schema = tools["add"].tool_schema()["function"]["parameters"]
    assert set(schema["properties"]) == {"a", "b"}
    assert tools["add"].invoke({"a": 2, "b": 3}) == "5"
    assert tools["whoami"].invoke({}) == "freechain-demo"
    adapter.close()


def test_real_mcp_server_in_agent_loop() -> None:
    adapter = _adapter()
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "add", "args": {"a": 20, "b": 22}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, adapter.tools())
    result = agent.invoke({"messages": [HumanMessage("compute")]})
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages[0].content == "42"
    assert result["messages"][-1].content == "done"
    adapter.close()
