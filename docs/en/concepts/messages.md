# Messages

**English** · [简体中文](../../concepts/messages.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Messages are the only state material of an Agent: the model sees the message
list, and tool results are also written back as messages. freechain messages are
based on Pydantic v2, and the reducer **reuses freegraph's `add_messages`**.

## Type quick reference

| Type | Purpose | Key fields |
|---|---|---|
| `SystemMessage` | System prompt | `content` |
| `HumanMessage` | User input | `content` |
| `AIMessage` | Model reply | `content` / `tool_calls` / `usage_metadata` |
| `AIMessageChunk` | Streaming chunk | Same as `AIMessage` + `tool_call_chunks` |
| `ToolMessage` | Tool result | `content` / `tool_call_id` / `status` (success/error) |
| `ToolMessageChunk` | Streaming chunk of a tool result | Same as above |
| `RemoveMessage` | Delete a message during reduction | `id` (or `REMOVE_ALL_MESSAGES` to clear) |

Every message has a stable `id`; `add_messages` appends / replaces / deletes by id
(append-only semantics).

## Minimal example

```python
from freechain.messages import AIMessage, HumanMessage, ToolMessage

messages = [
    HumanMessage("Weather in Beijing?"),
    AIMessage(
        content="",
        tool_calls=[
            {"id": "1", "name": "get_weather", "args": {"city": "Beijing"}, "type": "tool_call"}
        ],
    ),
    ToolMessage(content="Beijing: sunny", tool_call_id="1", status="success"),
    AIMessage(content="Beijing is sunny"),
]
```

## content and content_blocks

`content` is the physical storage (a string or a provider-style list);
`content_blocks` is the derived, standardized view (`text` / `reasoning` /
`image` / `audio` / `video` / `file` / `tool_call` / …). Conversion works in both
directions and round-trip serialization loses no information; for OpenAI parts
translation see [providers/openai-compatible](../../providers/openai-compatible.md#多模态)
*(Chinese for now)*.

## Normalization at the entry boundary (Q42)

The graph returned by `create_agent` normalizes message-like representations into
freechain message objects at the **entry boundary**: the `messages` accepted by
`invoke` / `ainvoke` / `stream` / `astream` include freechain messages,
role/content dicts, `(role, content)` tuples, and strings. Normalization happens
only at the boundary; the core reduction semantics (freegraph `add_messages`) do
not change. That is why the dict style in the README quickstart is equivalent to
the `HumanMessage` style.

## Utility functions

```python
from freechain.messages import convert_to_messages, trim_messages, filter_messages

convert_to_messages([{"role": "user", "content": "hi"}])  # dict/tuple normalization
trim_messages(messages, max_tokens=100)  # last strategy
filter_messages(messages, include_types=["human"])
```

## Pitfalls

- Message objects **are serializable and persist with State**; what stays out
  of persisted State are **live objects** — model / tool / middleware go
  through graph configuration or runtime injection.
- `ToolMessage.status="error"` is the standard shape of a tool failure (Q55);
  the model sees it and adjusts its strategy.
- For differences vs. LangChain (when ids are assigned, chunk keys, etc.) see
  [`COMPAT.md`](../../../COMPAT.md).

Related: [Tools](tools.md) · [Streaming](streaming.md) · [Persistence](persistence.md)