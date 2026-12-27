# Generic user-interaction protocol

**English** · [简体中文](../../zh/harness/interaction-protocol.md)

> Translated from the Chinese documentation of freechain 0.1.2.

A generic protocol and shared implementation for "pause the run → let the user
fill in choice questions / a form → resume with structured answers".  It is
**not** a middleware and does not depend on or modify the frozen
[HITL](hitl.md): the
[tool permission policy](tool-permission.md) (`kind="tool_approval"`) and the
[question middleware](ask-user.md) (`kind="question"`) share it.

Module: `freechain.agents.middleware.interaction` (exported via
`freechain.agents.middleware`).

## Request payload (InteractionRequest, JSON-native, stored in checkpoints)

```json
{
  "version": 1,
  "kind": "tool_approval | question",
  "id": "int-<deterministic content hash> (overridable)",
  "title": "Dialog title",
  "description": "Explanation",
  "questions": [
    {
      "id": "decision",
      "label": "Question text",
      "type": "single_select | multi_select | text | boolean",
      "options": [{"value": "approve", "label": "Approve", "description": ""}],
      "allow_custom": false,
      "required": true,
      "default": null
    }
  ],
  "metadata": {"tool_name": "...", "action": "write", "resources": ["/a.md"]}
}
```

## Response payload (InteractionResponse)

```json
{"version": 1, "id": "<same as the request>", "cancelled": false,
 "answers": {"decision": "approve"}}
```

## Validation rules

- `version` must equal `INTERACTION_PROTOCOL_VERSION` (currently `1`); anything
  else fails loudly;
- request: `kind ∈ {tool_approval, question}`; non-empty `id` / `title`;
  non-empty `questions` with unique ids; `type ∈ {single_select, multi_select,
  text, boolean}`; select questions need at least one option with unique
  values; `text` / `boolean` take no options; `allow_custom` / `required` are
  booleans; `default` (when provided and non-null) must pass the question's
  answer rules (option value / `allow_custom` / type / non-empty for required
  text), and `default: null` is normalized to "no default";
- response: `id` must match the request; when `cancelled=True`, `answers` may
  be absent; otherwise `answers` is a mapping — missing required answers,
  unknown question ids and invalid types / option values are rejected
  (`allow_custom=True` permits values outside the options; multi-select values
  must be unique; required text must be non-empty);
- validation failures raise `InteractionValidationError` (a
  `ToolMiddlewareError` subclass).

## Interrupt / resume

- `request_interaction(request)`: validate → `interrupt(payload)` → validate the
  answer → return it; call it from a tool body or a middleware wrapper; works
  for sync and async paths;
- resume with `Command(resume=response)` (`resume_with_interaction(response)`
  builds it);
- the default `id` is a **deterministic content hash** (`int-…`): interrupt
  resume re-executes the node from the top, so the same request must rebuild
  the same id; to ask identical content twice, pass an explicit
  `interaction_id` (both middleware derive it from `tool_call_id`, making it
  unique per call);
- requires a checkpointer (consuming middleware declare
  `requires_checkpointer=True`).

## Edge behaviour

| Case | Behaviour |
|---|---|
| user cancels (`cancelled=True`) | `answers` required-ness is not checked; semantics belong to the consumer (approval → reject; questions → `{"cancelled": true}`) |
| invalid answer (resumed value fails the schema) | explicit `InteractionValidationError` (never ignored silently) |
| resume after a restart | the request payload lives in the checkpoint; resume with `Command(resume=...)` |
| version mismatch | explicit error, never guessed |

## Helpers

`INTERACTION_PROTOCOL_VERSION` / `make_interaction_request` /
`validate_interaction_request` / `make_interaction_response` /
`validate_interaction_response` / `answer_values` (fills defaults for absent
optional answers) / `request_interaction` / `resume_with_interaction`; error
family `InteractionError(ToolMiddlewareError)` / `InteractionValidationError`.

Related: [Tool permission policy](tool-permission.md) ·
[Question middleware](ask-user.md) · [HITL](hitl.md)
