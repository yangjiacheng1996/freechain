# Todo planning

**English** · [简体中文](../../zh/harness/todo.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Gives the model a **structured task-list** tool (`write_todos`); state is
stored in the `todos` key — suitable for process tracking and user visibility
on multi-step tasks.

## Usage

```python
from freechain.agents.middleware import TodoListMiddleware

agent = create_agent(model, tools, middleware=[TodoListMiddleware()])
result = agent.invoke({"messages": [...]})
result["todos"]  # [{"content": "...", "status": "pending|in_progress|completed"}, ...]
```

- Injects the `write_todos` tool (Pydantic validates `content` + three-state
  `status`);
- `dynamic_prompt` injects planning-guidance system prompts (customize with
  `TodoListMiddleware(system_prompt=..., tool_description=...)`);
- **Concurrent-write protection**: when a single model turn emits multiple
  `write_todos` calls, all of them become error ToolMessages (the list has
  whole-replacement semantics; concurrent updates would be ambiguous).

## Node cost

+1 node-track node (`after_model` guard) + 1 tool; no checkpointer dependency.

## Pitfalls

- `todos` is an ordinary State key (custom `state_schema` fields are merged
  automatically; conflicts raise an explicit error);
- Don't force the model to use todos for simple tasks (the system prompt
  already steers it toward "just do it directly for few-step tasks").

Related: [middleware](../concepts/middleware.md) · [SubAgent](subagent.md)