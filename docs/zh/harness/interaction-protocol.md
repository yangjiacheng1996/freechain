# 通用用户交互协议

**简体中文** · [English](../../en/harness/interaction-protocol.md)

「暂停运行 → 让用户填选择题 / 表单 → 带结构化答案恢复」的通用协议与共享实现。
**不是中间件**，也不依赖、不修改冻结的 [HITL](hitl.md)：供
[工具权限策略](tool-permission.md)（`kind="tool_approval"`）与
[提问中间件](ask-user.md)（`kind="question"`）共同复用。

模块：`freechain.agents.middleware.interaction`（经 `freechain.agents.middleware` 导出）。

## 请求载荷（InteractionRequest，JSON 原生，进 checkpoint）

```json
{
  "version": 1,
  "kind": "tool_approval | question",
  "id": "int-<内容确定性哈希>（可显式覆盖）",
  "title": "弹框标题",
  "description": "说明",
  "questions": [
    {
      "id": "decision",
      "label": "问题文本",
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

## 回答载荷（InteractionResponse）

```json
{"version": 1, "id": "<与请求相同>", "cancelled": false,
 "answers": {"decision": "approve"}}
```

## 校验规则

- `version` 必须等于 `INTERACTION_PROTOCOL_VERSION`（当前 `1`）；不匹配明确报错；
- 请求：`kind ∈ {tool_approval, question}`；`id` / `title` 非空；`questions` 非空且题
  id 唯一；`type ∈ {single_select, multi_select, text, boolean}`；select 题至少一个
  选项且 value 唯一；`text` / `boolean` 不带 options；`allow_custom` / `required` 为
  bool；`default`（提供且非 null 时）必须通过该题的回答规则校验（选项值 /
  `allow_custom` / 类型 / 必填文本非空），`default: null` 归一化为无默认值；
- 回答：`id` 与请求一致；`cancelled=True` 时允许无 `answers`；否则 `answers` 为映射：
  缺必填题报错、未知题 id 报错、类型/选项不合法报错（`allow_custom=True` 允许选项外
  自定义值；多选不重复；必填文本非空）；
- 校验错误统一 `InteractionValidationError`（继承 `ToolMiddlewareError`）。

## 中断 / 恢复

- `request_interaction(request)`：校验 → `interrupt(payload)` → 校验回答 → 返回回答；
  在工具体或中间件包装器内调用，sync / async 路径通用；
- 恢复：`Command(resume=response)`（`resume_with_interaction(response)` 辅助构造）；
- `id` 默认是**内容确定性哈希**（`int-…`）：interrupt 恢复会从头重跑节点，同一请求
  必须重建出同 id；同内容需多次提问时由调用方显式传 `interaction_id`（两个中间件用
  `tool_call_id` 派生，保证一次调用一个唯一 id）；
- 需要 checkpointer（消费方中间件声明 `requires_checkpointer=True`）。

## 边界行为

| 场景 | 行为 |
|---|---|
| 用户取消（`cancelled=True`） | 不校验 answers 必填；语义由消费方定义（审批→拒绝；提问→回传 `{"cancelled": true}`）|
| 非法回答（恢复值不合 schema） | `InteractionValidationError` 明确报错（不静默忽略） |
| 重启后恢复 | 请求载荷在 checkpoint 中；`Command(resume=...)` 继续 |
| 版本不匹配 | 明确报错，不猜测 |

## 辅助函数一览

`INTERACTION_PROTOCOL_VERSION` / `make_interaction_request` /
`validate_interaction_request` / `make_interaction_response` /
`validate_interaction_response` / `answer_values`（按默认值补齐缺省可选答案）/
`request_interaction` / `resume_with_interaction`；错误族
`InteractionError(ToolMiddlewareError)` / `InteractionValidationError`。

相关：[工具权限策略](tool-permission.md) · [提问中间件](ask-user.md) · [HITL](hitl.md)
