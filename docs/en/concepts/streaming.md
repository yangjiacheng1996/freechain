# Streaming

**English** · [简体中文](../../zh/concepts/streaming.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Streaming has two layers: the **model layer** (chunk deltas) and the
**agent-graph layer** (freegraph's stream modes).

## Model layer

```python
chunks = list(model.stream(messages))  # Iterator[AIMessageChunk]
full = aggregate_message_chunks(chunks)  # aggregate into a single AIMessage
```

- `AIMessageChunk` carries `content` deltas and `tool_call_chunks` (streamed
  fragments of tool-call arguments);
- `aggregate_message_chunks` groups and concatenates by index/id, assembling
  complete `tool_calls` / `invalid_tool_calls`, and merges metadata / usage;
- For structured-output streaming, see
  [structured-output](structured-output.md#streaming).

## Agent-graph layer

`create_agent` returns a freegraph compiled graph and reuses its streaming
capabilities directly:

```python
for mode_chunk in agent.stream({"messages": [...]}, stream_mode="updates"):
    ...
# common modes: values / updates / messages / custom / debug … (provided by freegraph)
```

Streaming events and middleware do not conflict: wrapper-track middleware sits
outside a single model call and does not affect the stream projection.

## Pitfalls

- When using synchronous `invoke` and streaming in a mutually exclusive way,
  note FakeChatModel's chunk-sequence responses (stream yields chunks one by
  one; invoke aggregates automatically);
- Use `astream` for background / async streaming (async graphs are triggered
  by async tools or purely async middleware);
- Differences from LangChain's streaming event formats are registered in
  [`COMPAT.md`](../../../COMPAT.md).

Related: [Messages](messages.md) · [Models](models.md)