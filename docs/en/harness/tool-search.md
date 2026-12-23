# Tool search and selection

**English** · [简体中文](../../zh/harness/tool-search.md)

> Translated from the Chinese documentation of freechain 0.1.1.

When the tool catalog is too large to fit in the model context, there are two
client-side approaches:

## ToolSearchMiddleware (BM25 retrieval + lazy loading)

```python
from freechain.agents.middleware import ToolSearchMiddleware

agent = create_agent(
    model,
    [tool_a, tool_b, tool_c, ...],
    middleware=[ToolSearchMiddleware(searchable_tools=["tool_a", "tool_b"], max_results=5)],
)
```

- Initially only `tool_search` + the always-visible tools are bound;
- The model calls `tool_search(query)` → BM25 ranking (over tool names /
  descriptions / argument names); hit names are written into the State key
  `tool_search_loaded`, and **subsequent model calls automatically bind** those
  tools;
- `searchable_tools` specifies the searchable set; tools not listed are
  always visible; `always_loaded` makes tools explicitly always visible;
  missing / overlapping lists raise an explicit `ValueError`;
- Custom ranking: pass `retriever=` (implementing
  `retrieve(query, tools, runtime)`); the built-in `BM25ToolRetriever` is pure
  Python, with no embeddings / vector store (§1.4).

## LLMToolSelectorMiddleware (LLM selection)

```python
from freechain.agents.middleware import LLMToolSelectorMiddleware

agent = create_agent(
    model,
    many_tools,
    middleware=[LLMToolSelectorMiddleware(max_tools=8, always_include=["final_answer"])],
)
```

- Before every model call, a selector model (the main model by default;
  specify a smaller one with `model=`) picks relevant tools based on the latest
  user message;
- When the selector model declares structured-output capability, it uses
  structured output (enum schema); otherwise it falls back to JSON-prompt
  parsing (works offline with FakeChatModel too);
- `max_retries` / `on_parsing_failure` (error / none / all / name list /
  callable) control the behavior on malformed responses; invalid tool names
  raise an explicit `ValueError`.

## Pre-assembled factory

```python
from freechain.agents import create_harness_agent

agent = create_harness_agent(
    model,
    root_path="./workspace",  # file / search components are enabled only once this is provided
    skills_dirs=["./skills"],
    subagents=[...],
    memory_namespace=("app",),
    store=InMemoryStore(),
)
```

Assembles Todo / FileSearch / Filesystem / Skills / SubAgent / Memory according
to explicit options; user middleware is appended after them, and the remaining
kwargs are passed through to `create_agent`.

## Which one to use

| Scenario | Use |
|---|---|
| Large tool catalog, clear query terms | ToolSearch (zero extra model calls) |
| Complex tool semantics, willing to spend one selection call | LLMToolSelector |
| Stacking both | Fine (search first to narrow the catalog, then select) |

Related: [middleware mechanism](../concepts/middleware.md) ·
[tools](../concepts/tools.md)