# 子智能体（SubAgent）

**简体中文** · [English](../../en/harness/subagent.md)

主 Agent 通过 `task` 工具把自包含任务委派给**隔离子 Agent**（独立消息状态、
独立模型 / 工具 / middleware），适合上下文隔离与并行职责拆分。

## 用法

```python
from freechain.agents.middleware import SubAgentMiddleware, SubAgentSpec

sub = SubAgentSpec(
    name="researcher",
    description="检索并总结资料",
    model=init_chat_model("deepseek:deepseek-flash", api_key="sk-..."),
    tools=[web_search],
    system_prompt="你是研究助理。",
    max_rounds=6,
)
agent = create_agent(
    main_model,
    main_tools,
    middleware=[SubAgentMiddleware([sub])],
)
```

模型调用 `task(description="...", subagent_type="researcher")`；子 Agent 跑完
返回最终 assistant 文本作为工具结果。

## 行为细节

- **隔离**：子 Agent 全新消息状态，不继承父会话历史；父 / 子模型与工具显式声明，
  不自动继承；
- **惰性编译**：子 Agent 图在首次委派时编译；
- **异步原生**：`task` 工具的同步路径统一以独立线程 + 新事件循环驱动子 Agent 的
  `ainvoke`，异步图路径走 `atask`（`Tool.afunc`）——含异步工具的子 Agent 在全部三种
  父图模式（同步 `invoke` / 同步编译图上的 `ainvoke` / 异步图）下均可用；
- 单子智能体时可省略 `subagent_type`；多子智能体缺失或名字错误 → error ToolMessage；
- 重复 / 空名 / 空描述在构造期显式 `ValueError`。

## 选型提示

- 需要**共享父上下文**时用工具 / middleware，不要开子 Agent；
- 子 Agent 内部仍有强制 Goal 评审（可经 `goal_reviewer=` 替换）；
- 子 Agent 的持久化独立（`checkpointer=` 单独传），不与父共享 thread。

相关：[middleware 机制](../concepts/middleware.md) · [持久化](../concepts/persistence.md)