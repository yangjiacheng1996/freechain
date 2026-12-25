# Tool permission policy

**English** · [简体中文](../../zh/harness/tool-permission.md)

> Translated from the Chinese documentation of freechain 0.1.2.

`ToolPermissionPolicyMiddleware` decides, before a tool runs, whether to allow,
deny or interrupt for human approval (through the
[generic interaction protocol](interaction-protocol.md)) based on **risk tier +
approval mode + session memory**.  It coexists with [HITL](hitl.md) as an
independent middleware: HITL keeps the LangChain-compatible simple approval
(frozen contract); complex policies use this middleware.

```python
from freegraph.persistence import MemorySaver
from freechain.agents import create_agent
from freechain.agents.middleware import ToolPermissionPolicyMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[
        ToolPermissionPolicyMiddleware(
            mode="strict",  # strict | smart | loose
            risk_levels={"read_*": "read", "edit_*": "write", "rm_*": "high"},
            default_risk="high",  # unconfigured tools: fail-closed, ask
            # smart mode needs one of:
            # decision_model=... or decision_callback=lambda request, risk: "APPROVE ..."
            remember_choices=True,  # offer "always allow / always reject" in session
        )
    ],
    checkpointer=MemorySaver(),  # checkpointer + resume required
)
```

## Risk tiers (`read` / `write` / `high`)

- `risk_levels` takes **exact tool names** and **fnmatch globs** (`*` `?` `[`):
  exact names win, then globs in mapping order, then `default_risk` (default
  `high` — **fail-closed, approval required**);
- `read` runs automatically; `write` / `high` follow the approval mode.

## Approval modes

| Mode | read | write / high |
|---|---|---|
| `strict` | auto-allow | **every call** interrupts for human approval (unless session memory answers) |
| `smart` | auto-allow | ask the decision callback / model: `APPROVE ...` allows, `REJECT ...` rejects (error ToolMessage); `ask`, unparseable output or errors → **fail-closed to human approval** |
| `loose` | auto-allow | auto-allow (no interrupts ever) |

`smart` decision contract: `decision_callback(tool_call_request, risk) -> str | None`,
or `decision_model` replying with a line starting `APPROVE` / `REJECT` (anything
else is treated as uncertain → escalate to a human).

## Approval dialog and answers

Human escalation interrupts via the [generic interaction protocol](interaction-protocol.md)
with `kind="tool_approval"` (single-select question `decision`):

- `approve` (this call) / `approve_session` (always allow this tool in this
  session) / `reject` (this call) / `reject_session` (always reject this tool in
  this session);
- `remember_choices=False` offers only `approve` / `reject`;
- a user cancellation (`cancelled=True`) counts as reject;
- payload `metadata` carries `tool_name` / `tool_call_id` / `args` / `risk` /
  `mode` / `reason`;
- rejection returns an error `ToolMessage` (model-visible); resuming is the same
  as HITL: `Command(resume=response)` (`resume_with_interaction` helper).

## Remembering choices within a session

- Remembered choices live in the agent state field `tool_permission_memory`
  (`{tool_name: "allow" | "deny"}`): persisted by the checkpointer, **scoped to
  the thread** (no cross-session leakage) and restored after a checkpoint resume;
- a remembered choice short-circuits the dialog: `allow` runs directly, `deny`
  returns an error ToolMessage;
- clearing: `middleware.reset_session_memory()` builds a state update; apply it
  with `agent.update_state(config, update)` to clear the thread's memory (pass
  `tool=` with the current state to clear a single tool).

## Coexistence / conflicts with HITL

- They work independently; when both are configured on one agent, `create_agent`
  runs a **conflict check** before building the graph: if HITL's `interrupt_on`
  (non-`False`) intersects the tools the policy gates (write/high, non-loose) →
  **fail-fast `ValueError`** listing the conflicting names (no double interrupts
  or conflicting decisions);
- non-overlapping setups coexist (e.g. HITL handles a few tools, the policy the
  rest; or `interrupt_on[name]=False` opts HITL out; or policy `loose` / tool
  tier `read`).

## Observability

Every policy decision (memory hit / smart model or callback / human approval)
emits a custom stream event when a stream writer is available:
`{"type": "tool_permission.decision", "tool", "risk", "decision", "source",
"reason"}`.

## Pitfalls

- Requires a checkpointer (`requires_checkpointer=True`), otherwise
  `create_agent` raises; the requirement is unconditional (including `loose`
  mode) so misconfiguration fails at construction time rather than at the
  first interrupt;
- unconfigured tools default to `high` → strict asks for everything; mark
  read-only tools as `read` explicitly;
- `smart` mode requires `decision_model` or `decision_callback`, else
  construction raises;
- works on sync and async agents (the async path awaits `ainvoke` on the
  decision model).

Related: [HITL](hitl.md) · [interaction protocol](interaction-protocol.md) ·
[Tools](../concepts/tools.md)
