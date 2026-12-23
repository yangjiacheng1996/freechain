# MCP 适配器

**简体中文** · [English](../../en/providers/mcp.md)

把外部 MCP 服务器的工具接入 freechain `Tool` 契约：**零 MCP SDK 依赖**，
原生 JSON-RPC 2.0 客户端。

## 用法

```python
from freechain.agents import create_agent
from freechain.agents.middleware import MCPToolAdapter, StdioTransport, HttpMcpTransport

# stdio：显式 command，首次请求才启动子进程
adapter = MCPToolAdapter(
    transport=StdioTransport([sys.executable, "my_mcp_server.py"]),
)
# 或 HTTP：显式 URL / headers（OAuth 等认证请显式传 Bearer header）
adapter = MCPToolAdapter(
    transport=HttpMcpTransport(
        "https://mcp.example.com/rpc", headers={"Authorization": "Bearer ..."}
    ),
)

agent = create_agent(model, adapter.tools())  # 懒拉取工具列表
# adapter.refresh() 显式重拉；adapter.close() 关闭传输
```

## 行为

- 懒初始化：构造不发任何请求；首次 `tools()` / 工具调用才 `initialize` +
  `tools/list`（游标分页支持）+ `tools/call`；
- JSON Schema → Pydantic 参数模型（嵌套 / enum / 可选 / 默认值支持）；
- 工具结果：text 内容拼接；`isError` 结果转 `ToolException`（模型可见错误）；
  JSON-RPC error → `McpError`；
- `name_prefix` 防命名冲突；重复 / 非法工具名显式报错；
- stdio 传输：newline-delimited JSON-RPC，`running` 属性观察子进程，`close()`
  终止回收。

## 认证与高级特性（v1 边界）

- 认证走显式 `headers`（Bearer token 等）；**OAuth 流程 / 资源订阅未实现**
  （后置，等真实需求）；
- 仅工具能力（`tools/*`）；`resources/*`、prompts 未接入。

## 测试

离线 E2E 用官方 MCP Python SDK 起真实 stdio 服务器（`e2e` 测试期依赖组，
`tests/live/test_live_mcp_server.py`）；见 [测试](../testing.md)。

相关：[工具](../concepts/tools.md) · [OpenAI-compatible](openai-compatible.md)