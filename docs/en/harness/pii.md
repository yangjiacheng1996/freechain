# PII redaction

**English** · [简体中文](../../zh/harness/pii.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Detects and handles personally identifiable information in text at three
boundaries: input (user messages), model output, and tool results.

## Usage

```python
from freechain.agents.middleware import PIIMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[
        PIIMiddleware("email", strategy="redact"),
        PIIMiddleware("credit_card", strategy="mask"),
        PIIMiddleware("employee_id", strategy="redact", detector=r"EMP-\d{4}"),
    ],
)
```

## Built-in detectors and strategies

| Detector | Notes |
|---|---|
| `email` / `credit_card` (Luhn check) / `ip` (ipaddress check) / `mac_address` / `url` | built-in |
| Custom | pass a regex string or callable to `detector=` (returns a list of `PIIMatch`) |

| Strategy | Behavior |
|---|---|
| `redact` | replace with `[REDACTED_<TYPE>]` |
| `mask` | partial masking (e.g. `a@****.com`, `****-****-****-1234`) |
| `hash` | deterministic hash `<type_hash:xxxxxxxx>` |
| `block` | raise `PIIDetectionError` (inherits `ModelError`; no retry by default) |

## Scope boundaries

| Parameter | Boundary | Default |
|---|---|---|
| `apply_to_input` | user messages (`before_model` writes back to State + request-side fallback) | True |
| `apply_to_output` | model replies (before writing to State) | False |
| `apply_to_tool_results` | tool results / Command messages (before writing to State) | False |

For content-block messages only the `text` field is processed; binary
attachments are not extracted.

## Pitfalls

- Built-in detectors are **format matching**; they can miss or produce false
  positives — don't use them as your only line of defense;
- With the `block` strategy the blocked message still stays in the checkpoint
  State (same as LangChain); use `update_state` to replace or delete it before
  continuing;
- The agent pipeline's `astream` path is regression-tested to have **zero
  leaks** (state updates are emitted only after redaction); for raw model
  streams / text outside the pipeline, redact chunk by chunk with
  `PIIMiddleware.redact_text(chunk)` (spans split across chunks are
  best-effort).

Related: [HITL](hitl.md) · [middleware](../concepts/middleware.md)