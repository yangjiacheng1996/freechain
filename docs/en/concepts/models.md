# Models

**English** · [简体中文](../../concepts/models.md)

> Translated from the Chinese documentation of freechain 0.1.1.

`BaseChatModel` is a provider-agnostic minimal callable abstraction: the
agent loop and your code depend only on public methods, and vendor
differences are hidden inside adapters.

## Public methods

`invoke` / `ainvoke` · `stream` / `astream` · `bind_tools` · `batch` / `abatch` ·
`with_structured_output` · `model_name` / `capabilities` / `model_profile`.

Models can be used **independently of the agent**; `bind_tools` returns a
wrapper object that forwards OpenAI-style function schemas to the underlying
generation hook via the `tools` keyword.

## Capability declaration

```python
from freechain.chat_models import ModelProfile

model.model_profile            # active profile (explicit profile wins, else derived from capabilities)
ModelProfile(provider=..., model_name=..., context_window=..., supports_tools=...,
             structured_output_methods=("json_schema", "tool_calling"), ...)
```

Metadata such as `context_window` is used by `SummarizationMiddleware`'s
fraction trigger.

## Unified error family

All provider failures map into the `ModelError` family: auth / rate limit /
timeout / connection / context overflow / content refusal / tool call /
server / unknown / structured output; `status_code` / `body` / `raw_response`
and `__cause__` are preserved. The retry middleware by default retries only
transient errors (rate limit / timeout / connection / server).

## Offline test model

```python
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage

model = FakeChatModel(
    [AIMessage(content="ok"), ValueError("transient"), AIMessage(content="again")],
    review_response=AIMessage(content="DONE"),  # Goal review channel (does not consume the main queue)
)
```

Replays response sequences / chunk sequences / exceptions; records every call
(`model.calls`) for assertions. See [Testing and offline
acceptance](../../testing.md) *(Chinese for now)*.

## Pitfalls

- Credentials travel only through explicit parameters; without an `api_key`
  the adapter never makes implicit network calls;
- Model instances **never enter the persisted State** (graph configuration /
  dependency injection);
- Differences from LangChain's `BaseChatModel` (callbacks / caching /
  serialization are not copied over): see
  [`COMPAT.md`](../../../COMPAT.md).

Related: [Structured output](structured-output.md) ·
[providers/openai-compatible](../../providers/openai-compatible.md)
*(Chinese for now)*