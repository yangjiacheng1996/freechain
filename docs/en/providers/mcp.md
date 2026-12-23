# MCP adapter

**English** · [简体中文](../../providers/mcp.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Brings tools from external MCP servers into the freechain `Tool` contract:
**zero MCP SDK dependency**, a native JSON-RPC 2.0 client.

## Usage

```python
from freechain.agents import create_agent
from freechain.agents.middleware import MCPToolAdapter, StdioTransport, HttpMcpTransport

# stdio: explicit command; the subprocess starts only on the first request
adapter = MCPToolAdapter(
    transport=StdioTransport([sys.executable, "my_mcp_server.py"]),
)
# or HTTP: explicit URL / headers (for OAuth etc., pass the Bearer header explicitly)
adapter = MCPToolAdapter(
    transport=HttpMcpTransport(
        "https://mcp.example.com/rpc", headers={"Authorization": "Bearer ..."}
    ),
)

agent = create_agent(model, adapter.tools())  # lazily fetches the tool list
# adapter.refresh() refetches explicitly; adapter.close() closes the transport
```

## Behavior

- Lazy initialization: construction sends no requests; `initialize` +
  `tools/list` (cursor pagination supported) + `tools/call` happen only on the
  first `tools()` / tool call;
- JSON Schema → Pydantic argument models (nesting / enum / optional / defaults
  supported);
- Tool results: text content is concatenated; `isError` results become
  `ToolException` (model-visible errors); JSON-RPC error → `McpError`;
- `name_prefix` prevents naming conflicts; duplicate / invalid tool names raise
  explicit errors;
- stdio transport: newline-delimited JSON-RPC; the `running` attribute observes
  the subprocess; `close()` terminates and reaps it.

## Authentication and advanced features (v1 boundaries)

- Authentication goes through explicit `headers` (Bearer tokens etc.);
  **OAuth flows / resource subscriptions are not implemented** (deferred until
  real demand);
- Tool capability only (`tools/*`); `resources/*` and prompts are not wired in.

## Testing

Offline E2E tests start a real stdio server with the official MCP Python SDK
(the `e2e` test-time dependency group,
`tests/live/test_live_mcp_server.py`); see [Testing](../../testing.md)
*(Chinese for now)*.

Related: [Tools](../concepts/tools.md) ·
[OpenAI-compatible](openai-compatible.md)