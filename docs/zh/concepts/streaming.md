# 流式（Streaming）

**简体中文** · [English](../../en/concepts/streaming.md)

流式有两层：**模型层**（chunk 增量）与 **Agent 图层**（freegraph 的 stream 模式）。

## 模型层

```python
chunks = list(model.stream(messages))  # Iterator[AIMessageChunk]
full = aggregate_message_chunks(chunks)  # 拼接为单个 AIMessage
```

- `AIMessageChunk` 携带 `content` 增量与 `tool_call_chunks`（工具调用参数分片）；
- `aggregate_message_chunks` 按 index/id 分组拼接，解析出完整 `tool_calls` /
  `invalid_tool_calls`，合并 metadata / usage；
- 结构化输出的流式见 [structured-output](structured-output.md#流式)。

## Agent 图层

`create_agent` 返回 freegraph 编译图，直接复用其流式能力：

```python
for mode_chunk in agent.stream({"messages": [...]}, stream_mode="updates"):
    ...
# 常用模式：values / updates / messages / custom / debug …（freegraph 提供）
```

流式事件与 middleware 无冲突：包装轨中间件在单次模型调用外层，不影响流投影。

## 坑

- 同步 `invoke` 与流式互斥使用时，注意 FakeChatModel 的块序列响应（stream 逐块、
  invoke 自动聚合）；
- 后台 / 异步流式用 `astream`（异步图由异步工具或纯异步中间件触发）；
- 与 LangChain 流式事件格式的差异登记在 [`COMPAT.md`](../../../COMPAT.md)。

相关：[消息](messages.md) · [模型契约](models.md)