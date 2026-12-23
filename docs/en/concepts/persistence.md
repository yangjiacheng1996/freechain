# Persistence / interrupts / Store

**English** · [简体中文](../../concepts/persistence.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Runtime capabilities belong to freegraph; freechain only handles configuration
mapping and message-serialization registration.

## Checkpoint (short-term memory)

```python
from freegraph.persistence import MemorySaver
from freechain.persistence import register_message_types
from freegraph.persistence import SqliteSaver
import sqlite3

agent = create_agent(model, tools, checkpointer=MemorySaver())
cfg = {"configurable": {"thread_id": "session-1"}}
agent.invoke({"messages": [...]}, config=cfg)  # continuing the same thread = cross-turn memory
```

- `MemorySaver` is an in-process deepcopy; `SqliteSaver` / `AsyncSqliteSaver`
  persist to disk and work across processes;
- **Persisting Pydantic messages requires type registration**:
  `register_message_types(SqliteSaver(conn))` (stable `type_id` like
  `freechain.message.v1.HumanMessage`; unregistered writes fail explicitly
  with `TypeError`, reads with `ValueError` — controlled deserialization,
  never imports by path);
- `get_state` / `get_state_history` / time-travel branching work out of the
  box.

## Interrupts and resume (HITL foundation)

```python
from freegraph.contracts import Command

agent.invoke({"messages": [...]}, config=cfg)  # suspended at the interrupt
state = agent.get_state(cfg)  # state.interrupts[0].value holds the payload
agent.invoke(Command(resume={"type": "approve"}), config=cfg)  # resume
```

- `interrupt(payload)` inside a node suspends and persists;
  `Command(resume=value)` resumes;
- `HumanInTheLoopMiddleware` is built on this (see
  [harness/hitl](../../harness/hitl.md) *(Chinese for now)*);
- Without a checkpointer, the HITL middleware errors explicitly at
  `create_agent`.

## Store (long-term memory)

```python
from freegraph.persistence import InMemoryStore

agent = create_agent(model, tools, store=InMemoryStore())
# tools / nodes read and write namespaced key-values via runtime.store (see harness/memory.md)
```

Short-term memory = State + messages + checkpointer; long-term memory =
pass-through freegraph Store; freechain builds no storage backend of its own.

## Pitfalls

- `thread_id` accepts both the top-level spelling and
  `configurable["thread_id"]`;
- Live objects (models / tools / middleware) must not enter State, or the
  checkpoint fails;
- Resume values for interrupts are targeted by interrupt id (use a resume map
  for multiple interrupts).

Related: [Agent](agents.md) · [HITL](../../harness/hitl.md) *(Chinese for
now)* · [Memory](../../harness/memory.md) *(Chinese for now)*