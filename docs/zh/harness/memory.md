# 长期记忆（Memory）

**简体中文** · [English](../../en/harness/memory.md)

跨会话 / 跨线程的长期记忆，透传 freegraph **Store**（命名空间键值）。短期记忆
仍是 State + messages + checkpointer（见 [持久化](../concepts/persistence.md)）。

## 用法

```python
from freegraph.persistence import InMemoryStore  # 或 SqliteStore 落盘
from freechain.agents import create_agent
from freechain.agents.middleware import MemoryMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[MemoryMiddleware(namespace=("app", "memories"))],
    store=InMemoryStore(),  # 必须提供 store
)
```

注入工具：

| 工具 | 行为 |
|---|---|
| `write_memory(key, content)` | 写入 / 覆盖条目 |
| `read_memory(key)` | 读取单条 |
| `search_memories(query=None, limit=10)` | 内容子串过滤，按 `updated_at` 倒序 |
| `delete_memory(key)` | 删除 |

`read_only=True` 只注入只读工具；`namespace` 默认 `("memories",)`。

## 行为细节

- store 经 `ToolRuntime.store` 注入工具，**不进 State**（活对象红线）；
- 未传 store 时工具调用转 error ToolMessage（显式提示缺 store）；
- 工具 schema 对模型隐藏 runtime 注入参数。

## 坑

- 记忆条目值约定为 `{"content": str}`（`read_memory` 返回 content）；
- 跨进程持久化用 `SqliteStore`（freegraph 提供），注意其序列化登记约定；
- 长期记忆 ≠ 向量检索：语义检索请自行封装为普通 Tool（§1.4 不内置 RAG）。

相关：[持久化](../concepts/persistence.md) · [工具](../concepts/tools.md)