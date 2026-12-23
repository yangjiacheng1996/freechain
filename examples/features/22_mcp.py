"""Feature demo 22: MCP adapter over a mock HTTP server (offline, no network)."""

from __future__ import annotations

import json
from typing import Any

import httpx
from _common import banner, done

from freechain.agents.middleware import HttpMcpTransport, MCPToolAdapter


def _handler(request: httpx.Request) -> httpx.Response:
    body: dict[str, Any] = json.loads(request.content)
    if "id" not in body:
        return httpx.Response(202)
    method = body["method"]
    if method == "initialize":
        result: Any = {"protocolVersion": "2025-03-26", "capabilities": {}}
    elif method == "tools/list":
        result = {
            "tools": [
                {
                    "name": "echo",
                    "description": "Echo text",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"text": {"type": "string"}},
                        "required": ["text"],
                    },
                }
            ]
        }
    else:
        result = {
            "content": [{"type": "text", "text": "echo:" + body["params"]["arguments"]["text"]}]
        }
    return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})


def main() -> None:
    banner("mcp: JSON-RPC over mock HTTP transport")
    adapter = MCPToolAdapter(
        transport=HttpMcpTransport(
            "https://mcp.invalid/rpc", http_transport=httpx.MockTransport(_handler)
        )
    )
    tools = {t.name: t for t in adapter.tools()}
    print(f"  tools: {sorted(tools)}")
    print(f"  call:  {tools['echo'].invoke({'text': 'hi'})!r}")
    adapter.close()
    done("22_mcp")


if __name__ == "__main__":
    main()
