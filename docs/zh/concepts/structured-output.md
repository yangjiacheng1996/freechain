# 结构化输出（Structured Output）

**简体中文** · [English](../../en/concepts/structured-output.md)

让模型返回**通过 schema 校验**的结构化数据，而不是自由文本。freechain 支持
provider 原生与 tool-calling 双策略，按模型能力自动选择或显式指定。

## 模型级：with_structured_output

```python
from pydantic import BaseModel


class Answer(BaseModel):
    """A scored answer."""

    score: int
    reason: str


structured = model.with_structured_output(Answer, method="json_schema")
# method: "json_schema" | "json_object" | "tool_calling" | None(自动)
value = structured.invoke(messages)  # → Answer 实例（校验失败抛 StructuredOutputError）
```

- schema 支持 Pydantic `BaseModel` / `TypedDict` / JSON-schema dict；
- 自动选择按 `model_profile.structured_output_methods` 偏好序
  （json_schema → json_object → tool_calling）；
- `max_retries` + `retry_hook` 可在解析失败时重试；
- **流式**：`structured.stream(...)` 产出可解析的 partial dict，末项为校验通过的结果。

## Agent 级：response_format

```python
agent = create_agent(model, tools, response_format=Answer)
result = agent.invoke({"messages": [...]})
result["structured_response"]  # Answer 实例
```

- `tool_calling` 策略：schema 作为额外工具暴露，模型调用后校验并替换为最终
  `AIMessage`，Goal 评审照常运行；
- 原生策略（json_schema / json_object）：每次模型调用带 `response_format`，
  最终文本解析校验入 `structured_response`；
- 工具名冲突在构图期显式报错。

## 坑

- `json_object` 是**软提示**端点（如 MiniMax-M4 不强制 response_format）时，
  freechain 会自动前置 schema 说明 `SystemMessage` 保证可靠性；
- 校验失败抛 `StructuredOutputError`（保留 raw_output / schema / validation_error）；
- 与 LangChain 的差异（默认实现形态、schema 修饰键）见 [`COMPAT.md`](../../../COMPAT.md)。

相关：[模型契约](models.md) · [Agent](agents.md)