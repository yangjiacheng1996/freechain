# Shell commands

**English** · [简体中文](../../zh/harness/shell.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Dual-mode command execution, short and long (an OpenCode-style interaction
model): short commands block the loop; long commands run in the background and
write their results back into the history when idle.

## Usage

```python
from freechain.agents.middleware import ShellToolMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[ShellToolMiddleware(allowed_prefixes=["echo", "ls", "git"])],
)
```

Injected tools:

| Tool | Mode | Behavior |
|---|---|---|
| `run_command(command, timeout=None)` | short | **blocks the Tool Node** until completion; on timeout kills the process and reports partial output + exit code |
| `run_background_command(command, timeout=None)` | long | runs in a background thread (600s timeout by default), returns a placeholder message immediately |
| `wait_background_command(command_id / command, timeout)` | long | blocks waiting by id or command prefix and returns the output |

Once a background command finishes, `before_model` (idle boundary) writes the
real output back into the message history via **same-id replacement**
(`add_messages` reducer), so the model naturally sees the result on its next
turn.

## Security (Q90)

- Mounting this middleware is itself the explicit grant of the shell
  capability; `allowed_prefixes` further restricts commands to an allowlist of
  prefixes (violations become error ToolMessages);
- For dangerous operations, layering [HITL](hitl.md) approval on top is
  recommended;
- Commands are dispatched and executed in the **Tool Node**; the middleware
  only handles lifecycle / write-back / policy.

## Pitfalls

- Until the result is written back, a background command's placeholder message
  is "started" text; wait with the wait tool or wait for the idle write-back;
- `max_background` limits the number of concurrent background commands
  (default 16);
- Differences from LangChain's `ShellToolMiddleware` (persistent sessions +
  before/after_agent hooks) are registered in `COMPAT.md`: the freechain
  version has no persistent session, but natively supports long-running
  background commands.

Related: [Tools](../concepts/tools.md) · [HITL](hitl.md) ·
[Filesystem](filesystem.md)