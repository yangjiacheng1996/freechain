"""A real MCP stdio server (official Python SDK) used by live E2E tests.

Run directly (``python mcp_demo_server.py``) or via ``StdioTransport``; it
exposes two tools: ``add(a, b)`` and ``whoami()``.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("freechain-demo")


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


@mcp.tool()
def whoami() -> str:
    """Return the server name."""
    return "freechain-demo"


if __name__ == "__main__":
    mcp.run(transport="stdio")
