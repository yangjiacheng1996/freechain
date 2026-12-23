# 持久化 / 中断 / Store

**简体中文** · [English](../../en/concepts/persistence.md)

运行时能力归 freegraph；freechain 只负责配置映射与消息序列化登记。

## Checkpoint（短期记忆）

```python
from freegraph.persistence import MemorySaver
from freechain.persistence import register_message_types
from freegraph.persistence import SqliteSaver
import sqlite3

agent = create_agent(model, tools, checkpointer=MemorySaver())
cfg = {"configurable": {"thread_id": "session-1"}}
agent.invoke({"messages": [...]}, config=cfg)  # 同 thread 续跑 = 跨轮记忆
```

- `MemorySaver` 进程内 deepcopy；`SqliteSaver` / `AsyncSqliteSaver` 落盘跨进程；
- **Pydantic 消息落盘需登记类型**：`register_message_types(SqliteSaver(conn))`
  （稳定 `type_id` 如 `freechain.message.v1.HumanMessage`；未登记写入显式
  `TypeError`、读取 `ValueError`——受控反序列化，绝不按路径 import）；
- `get_state` / `get_state_history` / time-travel 分叉直接可用。

## 中断与恢复（HITL 底座）

```python
from freegraph.contracts import Command

agent.invoke({"messages": [...]}, config=cfg)  # 挂起在 interrupt 处
state = agent.get_state(cfg)  # state.interrupts[0].value 为载荷
agent.invoke(Command(resume={"type": "approve"}), config=cfg)  # 恢复
```

- 节点内 `interrupt(payload)` 挂起落盘；`Command(resume=value)` 恢复；
- `HumanInTheLoopMiddleware` 即建于此（见 [harness/hitl](../harness/hitl.md)）；
- 无 checkpointer 时 HITL 中间件在 `create_agent` 显式报错。

## Store（长期记忆）

```python
from freegraph.persistence import InMemoryStore

agent = create_agent(model, tools, store=InMemoryStore())
# 工具 / 节点经 runtime.store 读写命名空间键值（见 harness/memory.md）
```

短期记忆 = State + messages + checkpointer；长期记忆 = 透传 freegraph Store；
freechain 不自建存储后端。

## 坑

- `thread_id` 兼容顶层与 `configurable["thread_id"]` 两种写法；
- 活对象（模型 / 工具 / middleware）不进 State，否则 checkpoint 失败；
- 中断恢复的 resume 值按 interrupt id 定向（多中断用 resume map）。

相关：[Agent](agents.md) · [HITL](../harness/hitl.md) · [记忆](../harness/memory.md)