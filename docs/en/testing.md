# Testing and offline acceptance

**English** · [简体中文](../zh/testing.md)

> Translated from the Chinese documentation of freechain 0.1.1.

freechain's testing philosophy: **offline-first, fake/mock contracts, gates
protecting promises**.

## Offline model fixture

```python
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage

model = FakeChatModel(
    [
        AIMessage(content="", tool_calls=[{"id": "1", "name": "add", "args": {"a": 1, "b": 2}}]),
        AIMessage(content="3"),
        ValueError("transient"),  # exceptions can be replayed too
    ],
    review_response=AIMessage(content="DONE"),  # Goal review channel (does not consume the main queue)
)
model.calls  # record of every call (messages / kwargs / stream), for assertions
```

- Replays message sequences / chunk sequences / exceptions; `invoke` aggregates
  chunks automatically, `stream` yields them chunk by chunk;
- Goal review requests carry `GOAL_REVIEW_MARKER` and do not consume the main
  response queue;
- Customize model capabilities: `capabilities=` / `profile=` (for testing
  structured-output paths).

## Test layers (mapped to CI gates)

| Layer | Contents |
|---|---|
| unit / contract | messages, tools, schemas, middleware / Goal state machine, serialization |
| conformance | sync / async parity for every built-in middleware; adapter contract suite (`freechain.chat_models.conformance`) |
| differential | 39 scenarios of overlapping behavior vs. LangChain 1.7.1 (`tests/differential/`; skipped wholesale when upstream is not installed) |
| integration / live | real-provider smoke tests (`tests/live/`, env-gated; forbidden in core CI) |
| gates | zero-egress socket gate, source policy scans (env reads / typing ceiling / network imports), dependency closure + license, package purity, isolated venv import |

## Live smoke (explicitly enabled)

```bash
export FREECHAIN_LIVE_DEEPSEEK_API_KEY=sk-...
export FREECHAIN_LIVE_MINIMAX_API_KEY=sk-...
uv run pytest tests/live -v
```

Without credentials the whole batch is skipped; credentials are read from the
environment **into that test process only** and are never written to disk.

## For middleware authors

- A new middleware must ship with: contract tests + sync/async conformance
  cases (the `tests/test_middleware_conformance.py` pattern);
- Node-track hooks: mind the on-demand compilation semantics and the ordering
  (before forward / after reverse / wrap outside-in);
- Control-flow signals (`GraphInterrupt` / `ParentCommand` /
  `ToolMiddlewareError`) must not be swallowed.

## Running the full suite

```bash
uv run pytest            # 565+ passed (live tests skip without credentials)
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Related: [Quickstart](quickstart.md) · [Philosophy](philosophy.md)