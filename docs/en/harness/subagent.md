# SubAgent

**English** · [简体中文](../../zh/harness/subagent.md)

> Translated from the Chinese documentation of freechain 0.1.1.

The main agent delegates self-contained tasks to **isolated subagents**
(independent message state, independent model / tools / middleware) via the
`task` tool — suitable for context isolation and splitting responsibilities
in parallel.

## Usage

```python
from freechain.agents.middleware import SubAgentMiddleware, SubAgentSpec

sub = SubAgentSpec(
    name="researcher",
    description="Retrieve and summarize materials",
    model=init_chat_model("deepseek:deepseek-flash", api_key="sk-..."),
    tools=[web_search],
    system_prompt="You are a research assistant.",
    max_rounds=6,
)
agent = create_agent(
    main_model,
    main_tools,
    middleware=[SubAgentMiddleware([sub])],
)
```

The model calls `task(description="...", subagent_type="researcher")`; when
the subagent finishes, its final assistant text is returned as the tool
result.

## Behavioral details

- **Isolation**: the subagent starts with a fresh message state and does not
  inherit the parent conversation history; parent / child models and tools are
  declared explicitly and never inherited automatically;
- **Lazy compilation**: the subagent graph is compiled at the first delegation;
- **Async-native**: the `task` tool's sync path uniformly drives the subagent's
  `ainvoke` on a separate thread + new event loop; the async graph path goes
  through `atask` (`Tool.afunc`) — subagents containing async tools work in all
  three parent-graph modes (sync `invoke` / `ainvoke` on a sync-compiled graph
  / async graph);
- With a single subagent, `subagent_type` can be omitted; with multiple
  subagents, a missing or wrong name → error ToolMessage;
- Duplicate / empty names / empty descriptions raise an explicit `ValueError`
  at construction time.

## Selection tips

- If you need to **share the parent context**, use tools / middleware instead
  of spawning a subagent;
- Subagents still run the mandatory Goal review internally (replaceable via
  `goal_reviewer=`);
- Subagent persistence is independent (pass `checkpointer=` separately); it
  does not share the parent's thread.

Related: [middleware](../concepts/middleware.md) ·
[Persistence](../concepts/persistence.md)