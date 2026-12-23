# HITL human approval

**English** · [简体中文](../../zh/harness/hitl.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Suspends **the entire run** before sensitive tools execute, waiting for a human
to approve / edit arguments / reject before continuing. Built on freegraph's
`interrupt` / `Command(resume=)` (see [persistence](../concepts/persistence.md)).

## Usage

```python
from freegraph.contracts import Command
from freegraph.persistence import MemorySaver
from freechain.agents import create_agent
from freechain.agents.middleware import HumanInTheLoopMiddleware

agent = create_agent(
    model,
    [delete_file],
    middleware=[HumanInTheLoopMiddleware({"delete_file": True})],
    checkpointer=MemorySaver(),  # required
)
cfg = {"configurable": {"thread_id": "t1"}}
agent.invoke({"messages": [HumanMessage("Delete report.txt")]}, config=cfg)

state = agent.get_state(cfg)
payload = state.interrupts[0].value
# {"type": "tool_approval", "tool_call_id": ..., "name": "delete_file",
#  "args": {"path": "report.txt"}, "allowed_decisions": [...], "description": ...}

agent.invoke(Command(resume={"type": "approve"}), config=cfg)
# or run with edited args: Command(resume={"type": "edit", "args": {"path": "draft.txt"}})
# or reject:               Command(resume={"type": "reject", "message": "keep the report"})
```

## Decision shapes

| Decision | Behavior |
|---|---|
| `approve` | run with the original arguments |
| `edit` | replace `args` then run; an edit notice is prepended to the result |
| `reject` | don't run; return a ToolMessage with `status="error"` (with message / reason) |

The decision can be passed as a bare string (`"approve"`), a mapping, or the
LangChain-style `{"decisions": [d]}`.

## Configuration

```python
HumanInTheLoopMiddleware(
    {
        "delete_file": True,  # all decisions allowed
        "send_email": {"allowed_decisions": ["approve", "reject"]},
        "rm": {"when": lambda req: req.tool_call["args"].get("path", "").startswith("/etc")},
    },
    description_prefix="Tool execution requires approval",
    edit_notice="...",  # None disables the edit notice
)
```

- Tools not listed are automatically allowed through; the `when` predicate can
  decide dynamically whether to intercept;
- **Multiple gated calls pause one by one** (the Tool Node steps call by call);
  approved calls are not re-executed on resume;
- Without a checkpointer, `create_agent` raises an explicit `ValueError`.

## Pitfalls

- The resume value must match that interrupt (with multiple interrupts, use a
  resume map keyed by id to target the right one);
- Rejection is a normal path: after the model sees the error ToolMessage it
  adjusts its strategy — not a crash.

Related: [Persistence](../concepts/persistence.md) · [PII](pii.md) ·
[middleware](../concepts/middleware.md)