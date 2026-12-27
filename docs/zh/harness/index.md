# Harness 能力总览与选型

**简体中文** · [English](../../en/harness/index.md)

Harness 组件 = 开箱即用的中间件 / 工具组合（规划、委派、文件、记忆、搜索、治理）。
全部经 `freechain.agents.middleware` 导出，挂法一致：

```python
from freechain.agents import create_agent
from freechain.agents.middleware import TodoListMiddleware

agent = create_agent(model, tools, middleware=[TodoListMiddleware()])
```

## 选型表

| 我要… | 用 | 章节 |
|---|---|---|
| 敏感操作执行前人工审批 | `HumanInTheLoopMiddleware` | [hitl](hitl.md) |
| 工具调用按 `action + resource + effect` 规则授权（规则引擎 + analyzer + 硬红线） | `PermissionPolicyMiddleware` | [tool-permission](tool-permission.md) |
| 智能体主动向用户提问（单选 / 多选 / 文本 / 布尔） | `AskUserQuestionMiddleware` | [ask-user](ask-user.md) |
| 自定义交互弹框（版本化 schema + 中断/恢复） | `interaction` 协议族 | [interaction-protocol](interaction-protocol.md) |
| 输入 / 输出 / 工具结果脱敏 | `PIIMiddleware` | [pii](pii.md) |
| 让模型做任务规划 / 跟踪 | `TodoListMiddleware` | [todo](todo.md) |
| 主 Agent 委派隔离子 Agent | `SubAgentMiddleware` | [subagent](subagent.md) |
| 技能目录渐进披露 | `SkillsMiddleware` / `SkillsAdapter` | [skills](skills.md) |
| 根目录隔离的文件读写 / 搜索 | `FilesystemMiddleware` / `FilesystemFileSearchMiddleware` | [filesystem](filesystem.md) |
| 跨会话长期记忆 | `MemoryMiddleware` | [memory](memory.md) |
| 跑 shell 命令（短 / 长） | `ShellToolMiddleware` | [shell](shell.md) |
| 工具太多，模型上下文放不下 | `ToolSearchMiddleware` / `LLMToolSelectorMiddleware` | [tool-search](tool-search.md) |
| 一键装配上述组件 | `create_harness_agent` | [tool-search](tool-search.md#预装配工厂) |

## 可靠性与上下文（见 concepts 与内置中间件）

| 我要… | 用 |
|---|---|
| 模型 / 工具失败自动重试 | `ModelRetryMiddleware` / `ToolRetryMiddleware` |
| 主模型挂了自动换备胎 | `ModelFallbackMiddleware` |
| 防失控循环 | `ModelCallLimitMiddleware` / `ToolCallLimitMiddleware` |
| 长对话自动压缩 | `SummarizationMiddleware` |
| 清理旧工具输出省 token | `ContextEditingMiddleware` |

挂多个中间件时顺序即包装嵌套顺序（先注册 = 最外层）；治理类（HITL / PII）
建议放在重试 / 回退**外层**，避免对已审批 / 已脱敏内容重复处理。