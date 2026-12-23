# 模型契约（Models）

**简体中文** · [English](../../en/concepts/models.md)

`BaseChatModel` 是 provider 无关的最小可调用抽象：agent 循环与你的代码只依赖
公开方法，厂商差异藏在适配器里。

## 公开方法

`invoke` / `ainvoke` · `stream` / `astream` · `bind_tools` · `batch` / `abatch` ·
`with_structured_output` · `model_name` / `capabilities` / `model_profile`。

模型可**脱离 agent 独立使用**；`bind_tools` 返回包装对象，把 OpenAI 风格
function schema 经 `tools` 关键字转发给底层生成钩子。

## 能力声明

```python
from freechain.chat_models import ModelProfile

model.model_profile            # 生效 profile（显式 profile 优先，否则由 capabilities 派生）
ModelProfile(provider=..., model_name=..., context_window=..., supports_tools=...,
             structured_output_methods=("json_schema", "tool_calling"), ...)
```

`context_window` 等元数据会被 `SummarizationMiddleware` 的 fraction 触发器使用。

## 统一错误族

所有 provider 失败映射到 `ModelError` 家族：认证 / 限流 / 超时 / 连接 / 上下文超限 /
内容拒绝 / 工具调用 / 服务端 / 未知 / 结构化输出；保留 `status_code` / `body` /
`raw_response` 与 `__cause__`。重试中间件默认只重试瞬态错误（限流 / 超时 / 连接 /
服务端）。

## 离线测试模型

```python
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage

model = FakeChatModel(
    [AIMessage(content="ok"), ValueError("transient"), AIMessage(content="again")],
    review_response=AIMessage(content="DONE"),  # Goal 评审通道（不占主队列）
)
```

回放响应序列 / 块序列 / 异常；记录每次调用（`model.calls`）供断言。
详见 [测试与离线验收](../testing.md)。

## 坑

- 凭据只走显式参数；无 `api_key` 时适配器不会隐式出网；
- 模型实例**不进持久化 State**（图配置 / 依赖注入）；
- 与 LangChain `BaseChatModel` 的差异（回调 / 缓存 / 序列化体系不照搬）见
  [`COMPAT.md`](../../../COMPAT.md)。

相关：[结构化输出](structured-output.md) · [providers/openai-compatible](../providers/openai-compatible.md)