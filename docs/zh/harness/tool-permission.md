# 工具权限策略

**简体中文** · [English](../../en/harness/tool-permission.md)

`ToolPermissionPolicyMiddleware` 在工具真正执行前按「风险分级 + 审批模式 + 会话内记忆」
决定放行、拒绝或经[通用交互协议](interaction-protocol.md)中断请求人类审批。
它与 [HITL](hitl.md) 是**并存的独立中间件**：HITL 保持 LangChain 兼容的简单审批
（冻结契约）；复杂策略用本中间件。

```python
from freegraph.persistence import MemorySaver
from freechain.agents import create_agent
from freechain.agents.middleware import ToolPermissionPolicyMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[
        ToolPermissionPolicyMiddleware(
            mode="strict",  # strict | smart | loose
            risk_levels={"read_*": "read", "edit_*": "write", "rm_*": "high"},
            default_risk="high",  # 未配置工具：fail-closed 需审批
            # smart 模式二选一：
            # decision_model=... 或 decision_callback=lambda request, risk: "APPROVE ..."
            remember_choices=True,  # 允许「本会话始终允许 / 始终拒绝」
        )
    ],
    checkpointer=MemorySaver(),  # 需要 checkpointer + resume
)
```

## 风险分级（`read` / `write` / `high`）

- 映射支持**精确工具名**与 **fnmatch 通配**（`*` `?` `[`）：精确名优先，其次按映射
  顺序匹配通配；未命中用 `default_risk`（默认 `high` —— **fail-closed，需要审批**）；
- `read` 自动放行；`write` / `high` 按审批模式处理。

## 审批模式

| 模式 | read | write / high |
|---|---|---|
| `strict` | 自动放行 | **每次**中断等待人类审批（会话记忆命中除外） |
| `smart` | 自动放行 | 先问决策：`APPROVE ...` 放行、`REJECT ...` 拒绝（error ToolMessage）、返回 `ask` / 无法解析 / 异常 → **fail-closed 转人工审批** |
| `loose` | 自动放行 | 自动放行（不产生任何中断） |

`smart` 决策契约：`decision_callback(tool_call_request, risk) -> str | None`，或
`decision_model` 返回以 `APPROVE` / `REJECT` 开头的一行文本（其余一律视为不确定 →
转人工）。

## 审批弹框与回答

转人工时经[通用交互协议](interaction-protocol.md)发起 `kind="tool_approval"` 中断
（单题单选 `decision`）：

- `approve`（本次允许）/ `approve_session`（本会话始终允许该工具）/
  `reject`（本次拒绝）/ `reject_session`（本会话始终拒绝该工具）；
- `remember_choices=False` 时只提供 `approve` / `reject`；
- 用户取消（`cancelled=True`）视为拒绝；
- 载荷 `metadata` 含 `tool_name` / `tool_call_id` / `args` / `risk` / `mode` / `reason`；
- 拒绝返回 error `ToolMessage`（模型可见并据此调整）；恢复同 HITL：
  `Command(resume=response)`（`resume_with_interaction` 辅助构造）。

## 会话内记住选择

- 记住的选择写入 agent state 字段 `tool_permission_memory`
  （`{工具名: "allow" | "deny"}`）：随 checkpointer 持久化、**按线程隔离**
  （不跨会话泄露），断点恢复后仍生效；
- 命中记忆不再弹框：`allow` 直接放行、`deny` 直接回 error ToolMessage；
- 清理：`middleware.reset_session_memory()` 返回 state update，用
  `agent.update_state(config, update)` 应用清除本线程全部记忆（`tool=` 参数需配合
  当前 state 只清单个工具）。

## 与 HITL 的并存 / 冲突

- 两者可独立使用；同一 Agent 同时配置时，`create_agent` 在构图前做**冲突检测**：
  HITL `interrupt_on`（非 `False`）与 Policy 需审批的工具（write/high 且非 loose）
  有交集 → **fail-fast `ValueError`**（列出冲突工具名），避免双重中断与决策冲突；
- 不重叠时允许共存（例如 HITL 管个别工具、Policy 管其余；或 HITL
  `interrupt_on[name]=False` 显式豁免；或 Policy 设 `loose` / 该工具风险标 `read`）。

## 可观测

每次策略决策（记忆命中 / smart 模型或回调 / 人工审批）在有 stream writer 时发出
自定义流事件：`{"type": "tool_permission.decision", "tool", "risk", "decision",
"source", "reason"}`。

## 坑

- 需要 checkpointer（`requires_checkpointer=True`），否则 `create_agent` 报错；
  该要求是无条件的（含 `loose` 模式）——保证配置期即明确报错，而不是运行到中断点
  才失败；
- 未配置工具默认 `high` → strict 下全部要审批；只读工具请显式标 `read`；
- smart 模式必须有 `decision_model` 或 `decision_callback`，否则构造报错；
- sync / async Agent 均支持（async 路径用 `ainvoke` 问决策模型）。

相关：[HITL](hitl.md) · [通用交互协议](interaction-protocol.md) · [工具](../concepts/tools.md)
