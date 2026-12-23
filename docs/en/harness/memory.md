# Long-term memory

**English** · [简体中文](../../zh/harness/memory.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Long-term memory across sessions / threads, passing through the freegraph
**Store** (namespaced key-value). Short-term memory remains State + messages +
checkpointer (see [Persistence](../concepts/persistence.md)).

## Usage

```python
from freegraph.persistence import InMemoryStore  # or SqliteStore to persist on disk
from freechain.agents import create_agent
from freechain.agents.middleware import MemoryMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[MemoryMiddleware(namespace=("app", "memories"))],
    store=InMemoryStore(),  # a store must be provided
)
```

Injected tools:

| Tool | Behavior |
|---|---|
| `write_memory(key, content)` | writes / overwrites an entry |
| `read_memory(key)` | reads a single entry |
| `search_memories(query=None, limit=10)` | substring filter on content, ordered by `updated_at` descending |
| `delete_memory(key)` | deletes |

`read_only=True` injects only the read-only tools; `namespace` defaults to
`("memories",)`.

## Behavior details

- The store is injected into tools via `ToolRuntime.store` and **never enters
  State** (live-object red line);
- When no store is passed, tool calls become error ToolMessages (explicitly
  indicating the missing store);
- The tool schema hides the runtime-injected parameters from the model.

## Pitfalls

- Memory entry values follow the convention `{"content": str}` (`read_memory`
  returns the content);
- For cross-process persistence use `SqliteStore` (provided by freegraph);
  mind its serialization-registration conventions;
- Long-term memory ≠ vector retrieval: wrap semantic retrieval yourself as an
  ordinary Tool (RAG is not built in, §1.4).

Related: [Persistence](../concepts/persistence.md) ·
[Tools](../concepts/tools.md)