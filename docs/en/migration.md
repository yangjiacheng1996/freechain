# Migrating from LangChain

**English** · [简体中文](../zh/migration.md)

> Translated from the Chinese documentation of freechain 0.1.1.

At runtime freechain has **nothing whatsoever to do with LangChain** (zero
dependency; it carries no LangChain objects), but within the v1 scope public
symbols are kept same-named and same-signed wherever possible, with equivalent
key behavior — migration is mostly "change the imports + swap the model
initialization".

## Migration cheat sheet

| LangChain | freechain | Notes |
|---|---|---|
| `from langchain.agents import create_agent` | `from freechain.agents import create_agent` | core parameters aligned with v1 |
| `from langchain_core.tools import tool` | `from freechain.tools import tool` | same derivation rules |
| `from langchain.chat_models import init_chat_model` | `from freechain.chat_models import init_chat_model` | explicit provider / api_key required |
| `from langchain_core.messages import ...` | `from freechain.messages import ...` | reducer reuses freegraph |
| `from langchain.agents.middleware import ...` | `from freechain.agents.middleware import ...` | built-in middleware mostly same names and parameters |
| LangGraph checkpointer | freegraph `MemorySaver` / `SqliteSaver` | `config={"configurable": {"thread_id": ...}}` |
| `interrupt()` / `Command(resume=)` | `freegraph.graph.interrupt` / `freegraph.contracts.Command` | HITL middleware shares the name |

## What does not migrate directly

- **LangChain objects are not carried**: external messages / tools must be
  converted first (`convert_to_messages` / adapters normalize to `Tool`);
- Old concepts do not exist: Chain API / LCEL / `Runnable` / prompt-template
  families / Memory classes / Output Parsers / RAG abstractions (explicitly not
  done, §2.3 / §1.4); replace the corresponding capabilities with combinations
  of middleware / tools / nodes;
- Vendor SDK adapters are not built in: use the OpenAI-compatible adapter or an
  external adapter to normalize to the contract;
- Behavioral differences follow `COMPAT.md` (SAME / STRICTER / DIFF registered
  per symbol; where freegraph and upstream differ, the freegraph contract wins).

## Verifying the migration

1. Check the verdicts for the symbols you use against
   [`COMPAT.md`](../../COMPAT.md);
2. Run the differential scenarios to confirm the overlapping behavior
   (`uv run pytest tests/differential`);
3. Use `FakeChatModel` to replay your existing test response sequences and
   verify the Agent Loop behavior.

## Tips for AI-assisted migration

Interface naming aligned with LangChain v1 + a single entry point
`create_agent` + self-explanatory error messages mean that AI-generated
LangChain-style code will most likely work as-is; where freechain differs (its
mandatory Goal review, middleware compiled to nodes on demand, etc.), the error
messages or the docs say so explicitly.

Related: [index](index.md) · [`COMPAT.md`](../../COMPAT.md)