# Agents and the ReAct loop

**English** · [简体中文](../../zh/concepts/agents.md)

> Translated from the Chinese documentation of freechain 0.1.1.

`create_agent` is the single assembly entry point: it assembles the model, tools,
middleware, persistence, and other configuration into a compiled freegraph graph
and returns an executable object you can `invoke` / `stream`.

## Topology

```
START → before_agent* → before_model* → model → after_model*
          → (tool_calls? → tools → before_model | after_agent*) → END
```

(`*` = the node is compiled only when a middleware overrides the corresponding
hook; pure wrapper middleware adds zero nodes.)
When the model produces no `tool_calls`, the run enters **Goal review** (the idle
boundary): on `continue`, a continuation message is injected and the loop resumes;
otherwise it wraps up at `after_agent*` → END.

## Parameter quick reference

| Parameter | Description |
|---|---|
| `model` | `BaseChatModel` instance (a string requires `init_chat_model`) |
| `tools` | Sequence of tools; middleware can also inject tools |
| `system_prompt` | Static system prompt (`str` / `SystemMessage`) |
| `middleware` | Sequence of middleware instances (order determines hook nesting) |
| `response_format` | Structured output schema (see [Structured output](structured-output.md)) |
| `goal_reviewer` / `objective` / `max_rounds` | Goal reviewer / objective / continuation guardrails |
| `strict_tool_errors` | Propagate tool exceptions instead of converting them to error ToolMessages |
| `state_schema` / `context_schema` | State / runtime context schemas |
| `checkpointer` / `store` | Persistence / long-term memory (see [Persistence](persistence.md)) |
| `interrupt_before` / `interrupt_after` | Static breakpoints |

## Execution and state

```python
agent = create_agent(model, [get_weather])
result = agent.invoke({"messages": [HumanMessage("Weather in Beijing?")]})
result["messages"]  # full history after add_messages reduction
```

- State holds only **serializable** data (messages / structured_response / todo /
  custom keys);
- Live model / tool / middleware objects never enter State;
- With a custom `state_schema`, fields declared by middleware are merged
  automatically (conflicts raise an explicit error).

## Relationship to freegraph

The compiled graph is just a freegraph graph: checkpoint / interrupt /
time-travel / stream / subgraph reuse all work out of the box. freechain does not
rewrite the runtime.

Related: [Goal](goal.md) · [middleware](middleware.md) · [Persistence](persistence.md)