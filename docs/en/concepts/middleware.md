# Middleware dual-track mechanism

**English** · [简体中文](../../concepts/middleware.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Middleware is freechain's cross-cutting plugin abstraction: reliability,
governance, and context management all hang off it, keeping the core loop thin.

## Two tracks, six hooks

| Hook | Track | Semantics |
|---|---|---|
| `before_agent` / `after_agent` | Node track | Once before / after the entire run |
| `before_model` / `after_model` | Node track | Before / after every model call; can read/write State and rewrite messages |
| `wrap_model_call` / `wrap_tool_call` | Wrapper track | Wrap a single call; retry / fallback / redaction / intercept for approval |
| `dynamic_prompt` | Capability | Contributes a dynamic system prompt on every model call |

- **Node track**: compiled into explicit graph steps; participates in execution
  order, streaming observation, and persistence;
- **Wrapper track**: adds no graph nodes; nested outer → inner in registration
  order (first registered = outermost);
- Ordering: `before_*` in order, `after_*` in reverse; short-circuiting / retry /
  result replacement go through explicit control signals;
- **Compiled on demand**: only overridden hook nodes are compiled; pure wrapper
  middleware has zero node overhead.

## What else can middleware do

```python
class MyMiddleware(AgentMiddleware):
    state_schema = MyState  # declare state fields (auto-merged into the agent state)
    tools = (my_tool,)  # inject tools

    def filter_tools(self, tools): ...  # filter / reorder tools
    def dynamic_prompt(self, state, runtime): ...  # dynamic system prompt
    def wrap_model_call(self, request, handler): ...  # wrap the model call
    def wrap_tool_call(self, request, handler): ...  # wrap the tool call
```

- `ModelRequest` carries `messages` / `state` / `runtime` / `model` / `tools`;
  `request.override(...)` returns a copy;
- Control-flow signals such as tool exceptions and interrupts (`GraphInterrupt` /
  `ParentCommand` / `ToolMiddlewareError`) are not swallowed by the wrapper track.

## Async

Async tools or purely async middleware trigger the async graph. A synchronous
`wrap_*` override in an async agent must also implement the async counterpart
hook, otherwise `create_agent` raises an explicit error (no silent bypass).

## Minimal example of a custom middleware

```python
from freechain.agents import AgentMiddleware


class CountCalls(AgentMiddleware):
    def __init__(self):
        self.calls = 0

    def wrap_model_call(self, request, handler):
        self.calls += 1
        return handler(request)
```

For the list of built-in middleware and how to choose between them, see
[harness/index](../../harness/index.md) *(Chinese for now)*.

Related: [Agent](agents.md) · [Goal](goal.md) · [Persistence](persistence.md)