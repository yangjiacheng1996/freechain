# Tools

**English** · [简体中文](../../concepts/tools.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Tools are the capability units a model can call. freechain uses **lightweight
`Tool` objects + the `@tool` decorator** with no `BaseTool` class hierarchy;
external sources (MCP / Skills / vendor schemas) are normalized to the same
contract via adapters.

## Defining a tool

```python
from freechain.tools import tool


@tool
def get_weather(city: str) -> str:
    """Return the weather for a city."""  # the docstring is the model-visible description
    return f"{city}: sunny"
```

- name / description are derived from the function name and docstring;
  override them explicitly with `@tool("name")` /
  `@tool(name=..., description=..., args_schema=..., return_direct=...)`;
- The argument schema is derived from type annotations + Pydantic (runtime
  validation before the call; failures become structured errors);
- `async def` tools automatically take the async graph path.

## Injecting runtime values (kept out of the model-visible schema)

```python
from typing import Annotated
from freechain.tools import InjectedToolCallId, ToolRuntime


@tool
def audit(msg: str, runtime: ToolRuntime, tool_call_id: Annotated[str, InjectedToolCallId]) -> str:
    """Audit a message."""
    ...  # runtime.state / context / store / tool_call_id are all available
```

## Return-value shapes

| Return | Behavior |
|---|---|
| `str` / JSON object | serialized into `ToolMessage.content` |
| `ToolMessage` | passed through (`tool_call_id` rebound to the dispatched call) |
| `Command(update=..., goto=...)` | update merged into state, goto participates in routing |
| raised exception / `ToolException` | by default converted into a `ToolMessage` with `status="error"` for the model; propagated when `strict_tool_errors=True` |
| `return_direct=True` | the tool result is the final answer; no further model call |

## Where tools execute

Tools are **always dispatched and executed by the Tool Node** (it reads the
unanswered tool_calls from the last `AIMessage` and dispatches by name);
middleware's `wrap_tool_call` wraps every call from the outside (retries /
approvals / redaction all hook in here). "Middleware-injected tools" such as
Shell / files / memory also go through the Tool Node.

## Pitfalls

- Tool names must be unique within an agent (checked at graph-construction
  time);
- Argument-validation failure is a **model-visible error**, not a crash (Q55);
- External message / tool objects are not carried directly: convert them
  first with `convert_to_messages` / adapters.

Related: [Messages](messages.md) · [middleware](middleware.md) ·
[MCP adapter](../../providers/mcp.md) *(Chinese for now)*