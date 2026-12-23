# OpenAI-compatible 适配器

**简体中文** · [English](../../en/providers/openai-compatible.md)

零厂商 SDK 的通用 OpenAI-compatible HTTP 适配器（`httpx` + `anyio`），
配 `init_chat_model` 注册表与预设使用。

## 初始化与预设

```python
from freechain.chat_models import init_chat_model, register_chat_model

model = init_chat_model("deepseek:deepseek-flash", api_key="sk-...")
model = init_chat_model("openai:gpt-4o", api_key="sk-...", base_url="https://...")
model = init_chat_model("openai:gpt-4o", api_key="sk-...", temperature=0)  # 默认请求参数
```

- 内置预设：`openai` / `deepseek` / `minimax`（默认 base_url + 已知结构化策略 +
  provider 级元数据 context_window / vision / reasoning）；
- `register_chat_model(name, factory)` 显式注册自定义 provider；
  `discover_providers(allow=..., deny=...)` 仅显式调用时从 entry-point 组加载
  （绝不隐式发现）；
- `configurable_fields=[...]` 返回 `ConfigurableChatModel`，按调用经
  `config={"configurable": {...}}` 覆写构造字段。

## 能力

- `invoke` / `ainvoke` / `stream`（SSE）/ `astream` / `batch` / `abatch`；
- `tool_calls` 解析（非法参数 → `invalid_tool_calls`）；`response_format` 透传；
- 原始响应保留于 `response_metadata["raw"]`；厂商特有字段不丢弃；
- 流式 `reasoning_content` 等保留于 `response_metadata`；
- 多模态：内容块 ↔ OpenAI parts 双向翻译（text / image / audio / file；
  video 不支持，与 OpenAI 一致）；`text_format="block"` 保留 parts；
- 显式探测：`list_models()` / `test_connection()`（仅调用时出网，Q68）。

## 错误

provider 失败映射到统一错误族（认证 / 限流 / 超时 / 连接 / 上下文超限 / 拒绝 /
工具调用 / 服务端 / 未知），保留 `status_code` / `body` / `raw_response` /
`__cause__`。错 key → `ModelAuthenticationError`（live 冒烟覆盖）。

## 软提示端点

`json_object` / `json_schema` 被端点当软提示时（如 MiniMax-M4），freechain 自动
前置 schema 说明 `SystemMessage` 保证结构化输出可靠性；minimax 预设不广告
`json_schema`（保留实测可靠的 `json_object` + `tool_calling`）。

## 红线

凭据 / base_url / headers 显式传参；**不读环境变量**；构造期零出网；无隐式
重定向泄露凭据。

相关：[模型契约](../concepts/models.md) · [结构化输出](../concepts/structured-output.md) · [MCP](mcp.md)