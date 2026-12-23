# OpenAI-compatible adapter

**English** · [简体中文](../../zh/providers/openai-compatible.md)

> Translated from the Chinese documentation of freechain 0.1.1.

A zero-vendor-SDK, general-purpose OpenAI-compatible HTTP adapter (`httpx` +
`anyio`), used together with the `init_chat_model` registry and presets.

## Initialization and presets

```python
from freechain.chat_models import init_chat_model, register_chat_model

model = init_chat_model("deepseek:deepseek-flash", api_key="sk-...")
model = init_chat_model("openai:gpt-4o", api_key="sk-...", base_url="https://...")
model = init_chat_model("openai:gpt-4o", api_key="sk-...", temperature=0)  # default request parameters
```

- Built-in presets: `openai` / `deepseek` / `minimax` (default base_url + known
  structured-output strategies + provider-level metadata context_window /
  vision / reasoning);
- `register_chat_model(name, factory)` explicitly registers a custom provider;
  `discover_providers(allow=..., deny=...)` loads from entry-point groups only
  when explicitly called (never implicitly discovered);
- `configurable_fields=[...]` returns a `ConfigurableChatModel`, overriding
  construction fields per call via `config={"configurable": {...}}`.

## Capabilities

- `invoke` / `ainvoke` / `stream` (SSE) / `astream` / `batch` / `abatch`;
- `tool_calls` parsing (invalid arguments → `invalid_tool_calls`);
  `response_format` pass-through;
- The raw response is preserved in `response_metadata["raw"]`; vendor-specific
  fields are never dropped;
- Streaming `reasoning_content` and the like are preserved in
  `response_metadata`;
- Multimodal: two-way translation between content blocks ↔ OpenAI parts
  (text / image / audio / file; video unsupported, consistent with OpenAI);
  `text_format="block"` preserves parts;
- Explicit probing: `list_models()` / `test_connection()` (network egress only
  when called, Q68).

## Errors

Provider failures map to a unified error family (authentication / rate
limiting / timeout / connection / context limit exceeded / refusal / tool call
/ server-side / unknown), preserving `status_code` / `body` / `raw_response` /
`__cause__`. A wrong key → `ModelAuthenticationError` (covered by live smoke
tests).

## Soft-prompt endpoints

When an endpoint treats `json_object` / `json_schema` as soft hints (e.g.
MiniMax-M4), freechain automatically prepends a `SystemMessage` explaining the
schema to guarantee structured-output reliability; the minimax preset does not
advertise `json_schema` (keeping the empirically reliable `json_object` +
`tool_calling`).

## Red lines

Credentials / base_url / headers are passed explicitly; **environment variables
are never read**; zero network egress during construction; no implicit
redirects leaking credentials.

Related: [Model contract](../concepts/models.md) ·
[Structured output](../concepts/structured-output.md) ·
[MCP](mcp.md)