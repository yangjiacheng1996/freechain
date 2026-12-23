# freechain User Documentation

**English** · [简体中文](../zh/index.md)

> An agent framework with **zero accounts, zero license keys, zero active
> egress, zero LangChain dependency**, built on the [freegraph](https://github.com/yangjiacheng1996/freegraph)
> graph runtime.

> Translated from the Chinese documentation of freechain 0.1.1. The English
> mirror is filled in chapter by chapter; links to chapters that are not yet
> translated point to the Chinese originals.

## How to read these docs

| Who you are | Suggested path |
|---|---|
| Hearing about freechain for the first time | [Overview (this page)](index.md) → [Quickstart](quickstart.md) |
| Evaluating whether to adopt it | [Philosophy](philosophy.md) → [Feature map (README)](../../README.md#features-at-a-glance-feature--demo--docs-one-to-one) → [Differences vs. LangChain](../../COMPAT.md) |
| Already writing code | Look up chapters by feature: Concepts → [concepts/](concepts); middleware capabilities → [harness/](harness); model integration → [providers/](providers) |
| Migrating from LangChain | [Migrating from LangChain](migration.md) |
| Writing tests for freechain / troubleshooting | [Testing and offline acceptance](testing.md) |

## freechain in one minute

- **One entry point**: `create_agent(model, tools, middleware=...)` returns a
  compilable, executable ReAct agent graph;
- **Minimal primitives**: messages, tools, the model contract, middleware;
- **Mandatory Goal review**: when the loop tries to wrap up, a reviewer checks
  "is the goal actually done?" — preventing the model from faking completion;
- **Middleware dual-track**: node track (before/after agent·model) + wrapper
  track (wrap model/tool); retry / fallback / call limits / approval /
  redaction / summarization all mount as middleware;
- **The runtime belongs to freegraph**: state / routing / checkpoint /
  interrupt / stream / store are not reinvented inside freechain;
- **Four promises**: zero accounts, zero license keys, zero active egress,
  zero LangChain dependency.

## Documentation map

**Getting started**

- [Quickstart](quickstart.md) — offline and real-model paths in five minutes
- [Philosophy](philosophy.md) — trunk-first / minimal primitives / offline-first / compatible naming

**Concepts (concepts/)**

- [Messages](concepts/messages.md)
- [Tools](concepts/tools.md)
- [Models](concepts/models.md)
- [Structured output](concepts/structured-output.md)
- [Streaming](concepts/streaming.md)
- [Agents and the ReAct loop](concepts/agents.md)
- [Mandatory Goal review](concepts/goal.md)
- [Middleware dual-track mechanism](concepts/middleware.md)
- [Persistence / interrupts / Store](concepts/persistence.md)

**Harness capabilities (harness/)**

- [Overview & selection](harness/index.md)
- [HITL human approval](harness/hitl.md)
- [PII redaction](harness/pii.md)
- [Todo planning](harness/todo.md)
- [SubAgent](harness/subagent.md)
- [Skills](harness/skills.md)
- [Filesystem](harness/filesystem.md)
- [Long-term memory](harness/memory.md)
- [Shell commands](harness/shell.md)
- [Tool search and selection](harness/tool-search.md)

**Providers & adapters (providers/)**

- [OpenAI-compatible adapter](providers/openai-compatible.md)
- [MCP adapter](providers/mcp.md)

**Engineering practice**

- [Testing and offline acceptance](testing.md)
- [Migrating from LangChain](migration.md)

> Concept mapping and the difference registry (SAME / STRICTER / DIFF): see
> [`COMPAT.md`](../../COMPAT.md) at the repo root; version history: see
> [`CHANGELOG.md`](../../CHANGELOG.md).