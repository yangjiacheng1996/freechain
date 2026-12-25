# Agent questions (AskUserQuestionMiddleware)

**English** · [简体中文](../../zh/harness/ask-user.md)

> Translated from the Chinese documentation of freechain 0.1.2.

`AskUserQuestionMiddleware` gives the agent a tool to ask the user questions on
its own initiative (default name `ask_user_question`): single select, multi
select, free text, boolean, optional custom input, and multiple questions in
one call.  It pauses through the
[generic interaction protocol](interaction-protocol.md), waits for the answers
and returns them to the model as structured JSON.

```python
from freegraph.persistence import MemorySaver
from freechain.agents import create_agent
from freechain.agents.middleware import AskUserQuestionMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[AskUserQuestionMiddleware(tool_name="ask_user_question")],
    checkpointer=MemorySaver(),  # required
)
```

## Tool arguments (`ask_user_question`)

`questions: list[QuestionSpec]` (at least one question).  Per question:

- `id` — answer key; `label` — question text;
- `type` — `single_select` | `multi_select` | `text` | `boolean`;
- `options` — list of `{value, label, description?}` (required for select
  questions; values unique);
- `allow_custom` / `required` (default true) / `default`.

Returns a JSON string `{"answers": {"<id>": <value>, ...}}`; when the user
cancels: `{"cancelled": true}`.  Answer validation follows the generic
protocol; an invalid resumed value raises `InteractionValidationError`.

## Concurrency

- `per_call_tools = True`: batched tool calls execute one call per graph step
  → **at most one pending interaction at any time**; multiple asks in one batch
  appear strictly in sequence (the second dialog only after the first answer);
- each ask derives `interaction_id = ask-<tool_call_id>` for uniqueness;
- trade-off: `per_call_tools=True` makes every tool call in this agent run as
  its own graph step; freechain's tool node executes a batch **sequentially**
  anyway (no in-batch parallelism), so the actual parallelism loss is
  negligible — the only extra cost is one graph step per call.

## Edge behaviour

- Requires a checkpointer (`requires_checkpointer=True`); `create_agent` raises
  otherwise;
- invalid model-supplied questions (empty list / duplicate ids) become an error
  ToolMessage the model can fix — the run does not crash;
- user cancellation and resume-after-restart go through the checkpointer; an
  invalid answer raises loudly;
- payloads and answers live only in the checkpoint and stream events — no log
  writing, no extra sensitive data exposed.

## Offline example

See `examples/interaction_demo.py` in the repository (FakeChatModel +
MemorySaver, runs offline: question interrupt → resume → structured answers;
plus a permission-policy approval flow).

Related: [interaction protocol](interaction-protocol.md) ·
[tool permission policy](tool-permission.md) · [HITL](hitl.md)
