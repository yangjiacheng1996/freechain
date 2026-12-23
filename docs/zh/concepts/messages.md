# 消息（Messages）

**简体中文** · [English](../../en/concepts/messages.md)

消息是 Agent 的唯一状态材料：模型 sees 消息列表，工具结果也回填为消息。
freechain 的消息基于 Pydantic v2，归约器**复用 freegraph 的 `add_messages`**。

## 类型速查

| 类型 | 用途 | 关键字段 |
|---|---|---|
| `SystemMessage` | 系统提示 | `content` |
| `HumanMessage` | 用户输入 | `content` |
| `AIMessage` | 模型回复 | `content` / `tool_calls` / `usage_metadata` |
| `AIMessageChunk` | 流式分片 | 同 `AIMessage` + `tool_call_chunks` |
| `ToolMessage` | 工具结果 | `content` / `tool_call_id` / `status`（success/error） |
| `ToolMessageChunk` | 工具结果流式分片 | 同上 |
| `RemoveMessage` | 归约时删除消息 | `id`（或 `REMOVE_ALL_MESSAGES` 清空） |

所有消息都有稳定 `id`；`add_messages` 按 id 追加 / 替换 / 删除（append-only 语义）。

## 最小示例

```python
from freechain.messages import AIMessage, HumanMessage, ToolMessage

messages = [
    HumanMessage("北京天气？"),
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

## content 与 content_blocks

`content` 是物理存储（字符串或 provider 风格列表）；`content_blocks` 是派生的
标准化视图（`text` / `reasoning` / `image` / `audio` / `video` / `file` /
`tool_call` / …）。两方向可互转，往返序列化不丢信息；OpenAI parts 翻译见
[providers/openai-compatible](../providers/openai-compatible.md#多模态)。

## 入口边界归一化（Q42）

`create_agent` 返回的图在**入口边界**把消息样表示归一化为 freechain 消息对象：
`invoke` / `ainvoke` / `stream` / `astream` 的 `messages` 接受 freechain 消息、
role/content dict、`(role, content)` 元组与字符串；归一化只发生在边界，核心归约
语义（freegraph `add_messages`）不变。因此 README  quickstart 的 dict 写法与
`HumanMessage` 写法等价。

## 工具函数

```python
from freechain.messages import convert_to_messages, trim_messages, filter_messages

convert_to_messages([{"role": "user", "content": "hi"}])  # dict/tuple 归一化
trim_messages(messages, max_tokens=100)  # last 策略
filter_messages(messages, include_types=["human"])
```

## 坑

- 消息对象**可序列化、随 State 持久化**；**不**进持久化 State 的是活对象——模型 /
  工具 / middleware 走图配置或运行时注入。
- `ToolMessage.status="error"` 是工具失败的标准形态（Q55）；模型会看到它并调整策略。
- 与 LangChain 的差异（id 分配时机、chunk 键等）见 [`COMPAT.md`](../../../COMPAT.md)。

相关：[工具](tools.md) · [流式](streaming.md) · [持久化](persistence.md)