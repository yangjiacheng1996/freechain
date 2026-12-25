# 用户提问（AskUserQuestionMiddleware）

**简体中文** · [English](../../en/harness/ask-user.md)

`AskUserQuestionMiddleware` 给智能体一个主动向用户提问的工具（默认
`ask_user_question`）：单选、多选、自由文本、布尔、允许自定义输入、多题同时提交；
经[通用交互协议](interaction-protocol.md)中断等待回答，恢复后把结构化答案回给模型
继续推理。

```python
from freegraph.persistence import MemorySaver
from freechain.agents import create_agent
from freechain.agents.middleware import AskUserQuestionMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[AskUserQuestionMiddleware(tool_name="ask_user_question")],
    checkpointer=MemorySaver(),  # 必需
)
```

## 工具参数（`ask_user_question`）

`questions: list[QuestionSpec]`（至少 1 题）。每题字段：

- `id` — 回答键；`label` — 题面；
- `type` — `single_select` | `multi_select` | `text` | `boolean`；
- `options` — `{value, label, description?}` 列表（select 题必填，value 唯一）；
- `allow_custom` / `required`（默认 true）/ `default`。

返回：JSON 文本 `{"answers": {"<id>": <value>, ...}}`；用户取消 →
`{"cancelled": true}`。答案校验规则同通用协议；非法恢复值 →
`InteractionValidationError`（明确报错）。

## 并发规则

- `per_call_tools = True`：同一批 tool_calls 逐调用单步执行 → **任何时刻仅一个待答
  交互**；批量里的多次提问严格按顺序先后弹框（先答完第一题才出现第二题）；
- 每次提问 `interaction_id = ask-<tool_call_id>`，保证唯一；
- 权衡：`per_call_tools=True` 会让该 Agent 的所有工具调用按单调用步骤执行；但
  freechain 的 tool node 本来就把同一批调用**顺序**执行（无批内并发），所以实际并行度
  损失可忽略，多出的是每调用一个图步的开销。

## 边界

- 需要 checkpointer（`requires_checkpointer=True`），否则 `create_agent` 报错；
- 模型传入非法问题（空列表 / 重复 id）→ 转 error ToolMessage（模型可自行修正），
  不崩运行；
- 等待期间用户取消、进程重启后恢复走 checkpointer；非法回答明确报错；
- 载荷/答案只进 checkpoint 与流事件，不写日志、不泄露额外敏感信息。

## 离线示例

见仓库 `examples/interaction_demo.py`（FakeChatModel + MemorySaver，离线可跑：
提问中断 → 恢复 → 结构化答案；另含权限策略审批）。

相关：[通用交互协议](interaction-protocol.md) · [工具权限策略](tool-permission.md) ·
[HITL](hitl.md)
