# PII 脱敏

**简体中文** · [English](../../en/harness/pii.md)

检测并处理文本中的个人身份信息：输入（用户消息）、模型输出、工具结果三个边界。

## 用法

```python
from freechain.agents.middleware import PIIMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[
        PIIMiddleware("email", strategy="redact"),
        PIIMiddleware("credit_card", strategy="mask"),
        PIIMiddleware("employee_id", strategy="redact", detector=r"EMP-\d{4}"),
    ],
)
```

## 内置检测器与策略

| 检测器 | 说明 |
|---|---|
| `email` / `credit_card`（Luhn 校验）/ `ip`（ipaddress 校验）/ `mac_address` / `url` | 内置 |
| 自定义 | `detector=` 传正则字符串或 callable（返回 `PIIMatch` 列表） |

| 策略 | 行为 |
|---|---|
| `redact` | 替换为 `[REDACTED_<TYPE>]` |
| `mask` | 部分掩码（如 `a@****.com`、`****-****-****-1234`） |
| `hash` | 确定性哈希 `<type_hash:xxxxxxxx>` |
| `block` | 抛 `PIIDetectionError`（继承 `ModelError`，默认不重试） |

## 作用边界

| 参数 | 边界 | 缺省 |
|---|---|---|
| `apply_to_input` | 用户消息（`before_model` 写回 State + 请求兜底） | True |
| `apply_to_output` | 模型回复（写入 State 前） | False |
| `apply_to_tool_results` | 工具结果 / Command 消息（写入 State 前） | False |

内容块消息只处理 `text` 字段；二进制附件不提取。

## 坑

- 内置检测器是**格式匹配**，可能漏报 / 误报，不要作为唯一防线；
- `block` 策略下被阻断消息仍留在 checkpoint State（与 LangChain 一致），
  需 `update_state` 替换或删除后继续；
- Agent 管线的 `astream` 路径经回归测试**零泄漏**（状态更新仅在脱敏后发出）；
  原始模型流 / 管线外文本用 `PIIMiddleware.redact_text(chunk)` 逐块脱敏
  （跨块切分的 span 为尽力而为）。

相关：[HITL](hitl.md) · [middleware 机制](../concepts/middleware.md)