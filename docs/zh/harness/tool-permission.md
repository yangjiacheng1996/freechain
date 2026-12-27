# 工具权限策略

**简体中文** · [English](../../en/harness/tool-permission.md)

> 0.1.4 起权限策略重构为 `action + resource + effect` 规则引擎；
> 旧 `ToolPermissionPolicyMiddleware` 已**删除**（无兼容层），迁移见文末对照表。

`PermissionPolicyMiddleware` 在工具真正执行前，先由 **analyzer** 把本次工具调用
评估为 `PermissionAssessment`（语义动作、资源、是否跨界、是否不可逆、是否可理解），
再由 `PermissionEngine` 依据有序规则 + 硬红线（guardrails）给出
`allow` / `ask` / `deny`；`ask` 经[通用交互协议](interaction-protocol.md)
（`kind="tool_approval"`）中断请求人类审批。

风险不再按「工具名静态分级」：同一个 `write_file` 写工作区文件与穿越路径，
或同一个 shell 工具执行 `echo` 与 `rm -rf`，风险评估可以完全不同。
策略内**没有 LLM 自动审批**，也**没有按工具名的整工具会话记忆**。

```python
from freegraph.persistence import MemorySaver
from freechain.agents import create_agent
from freechain.agents.middleware import (
    PermissionRule,
    PermissionPolicyMiddleware,
)

agent = create_agent(
    model,
    tools,
    middleware=[
        PermissionPolicyMiddleware(
            # 规则按声明顺序评估：后匹配者胜出（last-match-wins）
            rules=[
                "allow read /workspace/*",
                "deny write /workspace/.git/*",
                "ask write /workspace/*",
            ],
            # 硬红线最后执行，只能收紧（ask / deny），不能被规则覆盖
            guardrails=[
                PermissionRule("delete", "*", "deny"),
            ],
            default_effect="ask",  # 无规则命中：fail-closed 需审批
            # analyzers=None 时使用内置 Filesystem / Shell 适配器
            shell_analyzer=my_shell_analyzer,  # 可选：给 shell 命令分类
            allow_always=True,  # 允许「始终允许」（仅窄规则、可保存时）
            on_save_rules=persist_rules,  # 持久化交给应用
        )
    ],
    checkpointer=MemorySaver(),  # 需要 checkpointer + resume
)
```

## 评估模型

analyzer 产生 `PermissionAssessment`：

| 字段 | 含义 |
|---|---|
| `action` | 语义动作名（内置：`read` / `write` / `delete` / `move` / `shell`） |
| `resources` | 本次调用触及的资源元组（路径、命令、模式等；空则归一为 `("*",)`） |
| `boundary` | 是否越过能力边界（如路径穿越 `..` / `~`、pattern 穿越）；由规则 / 默认决定效果，无特殊分支 |
| `irreversible` | 是否不可逆（如删除、移动）；**只能 `ask` 或 `deny`**，永不自动放行，不提供「始终允许」 |
| `known` | 调用是否被理解（可解析）；`known=False` 默认 fail-closed `ask`，仅显式 `allow` 规则可放行 |
| `reason` | 评估说明（附到载荷与事件中） |
| `save_rules` | 可选的窄 `allow` 规则列表；`None` 自动按每资源派生，`[]` 禁用保存 |

## 规则引擎

```python
from freechain.agents.middleware import (
    PermissionAssessment,
    PermissionEngine,
    PermissionRule,
    evaluate_permission,
    match_pattern,
)

rule = PermissionRule("read", "/workspace/*", "allow")
assert rule.matches("read", "/workspace/a.txt")
assert PermissionRule.from_string("allow read /workspace/*") == rule
assert (
    PermissionRule.from_mapping({"action": "read", "resource": "/workspace/*", "effect": "allow"})
    == rule
)

decision = evaluate_permission(
    PermissionAssessment(action="read", resources=["/workspace/a.txt"]),
    rules=[rule],
)
assert decision.effect == "allow"
```

构造方式：`PermissionRule(action, resource, effect)`、
`PermissionRule.from_mapping({"action","resource","effect"})`、
`PermissionRule.from_string("effect action resource")`（如 `"allow read *"`）。
中间件与引擎的 `rules` / `guardrails` 也直接接受这三种写法。

**通配符**（`match_pattern(pattern, value)`，整值匹配、大小写敏感）：

- `*` 匹配任意字符序列（含 `/` 与换行）；
- `?` 匹配任意单个字符；
- 其余字符全部按字面匹配（`[ab]` 不是字符类，`\` 不是转义）。

**评估算法**（`evaluate_permission(assessment, rules, guardrails, default_effect)`）：

1. 逐资源取**最后一条**同时匹配 action 与 resource 的规则效果；无匹配用
   `default_effect`（默认 `ask`）；
2. 应用 `guardrails`：命中的红线取最紧效果（`deny > ask > allow`），
   只能收紧、不能放松；**allow 规则、保存规则、审批记忆与模型均不可绕过**；
3. `irreversible=True`：若不是 `deny`，强制改为 `ask`（`source="irreversible"`），
   且 `can_save=False`；
4. 多资源聚合：任一 `deny` → 整调用 `deny`；否则任一 `ask` → `ask`；否则 `allow`；
   `matched_resources` 记录导致最终效果的那些资源；
5. `known=False`（未知/不可解析）fail-closed：无显式规则匹配时至少为 `ask`
   （即使 `default_effect="allow"` 也不放行；`default_effect="deny"` 仍为 `deny`）；
   只有显式 `allow` 规则可放行，`deny` 规则直接拒绝；且未知调用永不提供 `always`。

`PermissionDecision` 含：`effect` / `reason` / `action` / `resources` /
`matched_resources` / `source`（`rule` `guardrail` `default` `irreversible`）/
`rule` / `can_save` / `save_rules`。`PermissionEngine(...).with_rules(extra)`
返回追加规则后的新引擎（后置规则覆盖在前规则），不可变安全。

## 保存窄规则（「始终允许」）

- `save_rules=None` 时自动派生「每资源一条 `allow` 规则」；
  **任一资源为 `*`（未知调用）时不派生**，避免整工具放行；
- analyzer 可用显式 `save_rules` 覆盖（`[]` 表示禁止保存）；保存规则必须是
  `effect="allow"` 且 `resource != "*"`，否则 `evaluate` 抛 `ValueError`；
- `can_save = 最终效果非 deny ∧ known=True ∧ 非 irreversible ∧ 无 guardrail 命中 ∧
  save_rules 非空`（未知 / 硬红线 / 不可逆调用不提供 `always`）；
- 只有 `allow_always=True` 且 `can_save=True` 时，审批选项才出现 `always`；
- 人类选择 `always`：把窄规则追加进该中间件的内存引擎（**后续同 action+resource
  调用自动放行**），随后调用 `on_save_rules(rules, assessment)`；回调异常包装为
  `ToolMiddlewareError`（保留 `__cause__`）向上传播；
- 保存的规则**不写入 State**；重启后恢复由应用把持久化规则重新传入 `rules`。

## Analyzer

`ToolAnalyzer = Callable[[ToolCallRequest], PermissionAssessment]`（可 async，
async agent 路径会 `await`；sync agent 遇 async analyzer 显式
`ToolMiddlewareError`）。`ShellAnalyzer = Callable[[str], PermissionAssessment]`
接受命令字符串并返回评估（可 async）。

`default_analyzers(shell_analyzer=None)` 返回的内置适配器：

| 工具 | action | resources | 备注 |
|---|---|---|---|
| `ls` | `read` | 归一化路径（默认 `/`） | |
| `read_file` | `read` | 路径 | 缺失/非法 path → `known=False`；穿越 → `boundary=True` |
| `glob_search` / `grep_search` | `read` | `[path, pattern]` | pattern 穿越 → `boundary=True` |
| `write_file` / `edit_file` | `write` | 路径 | 穿越 → `boundary=True` |
| `apply_patch` | `write` | 补丁内全部目标路径 | 解析失败/空补丁 → `known=False`、资源 `["*"]` |
| `delete_file` | `delete` | 路径 | **`irreversible=True`** |
| `move_file` | `move` | `[source, destination]` | **`irreversible=True`** |
| `run_command` / `run_background_command` | `shell` | `[command]` | 有 `shell_analyzer` 时由钩子分类；否则 `known=False` |
| `wait_background_command` | `shell` | `[command]` 或 `[command_id]` 或 `["*"]` | 仅在提供了 `command` 且有钩子时调用钩子；否则 `known=False` |

- 路径归一化为虚拟绝对路径（`"/" + path.lstrip("/")`），不改写根外语义；
- 无 analyzer / `fallback_analyzer` 缺失 → 评估
  `PermissionAssessment(action=tool_name, resources=("*",), known=False,
  reason="no analyzer configured")`，默认 `ask`（fail-closed）；
- analyzer 抛异常或返回非 `PermissionAssessment` → fail-closed 为未知评估
  （`reason` 只记录异常类型，不记录参数值）；
- 中间件 `analyzers=None` 使用内置默认（含 `shell_analyzer`）；显式传入
  `analyzers` 则完全替换默认，可与默认组合
  `{**default_analyzers(shell_analyzer=h), ...}`；同时给 `analyzers` 与
  `shell_analyzer` 抛 `ValueError`。

## 中间件配置

```python
PermissionPolicyMiddleware(
    rules=(),  # PermissionRule | mapping | "effect action resource" 序列
    *,
    guardrails=(),  # 只允许 ask / deny；否则构造期 ValueError
    default_effect="ask",  # allow | ask | deny
    analyzers=None,  # Mapping[tool_name, ToolAnalyzer]
    fallback_analyzer=None,  # 未映射工具的 analyzer
    shell_analyzer=None,  # 给内置 shell analyzer 分类命令
    allow_always=True,
    on_save_rules=None,  # Callable[[tuple[PermissionRule, ...], PermissionAssessment], None]
)
```

- `requires_checkpointer = True`（无条件，配置期即报错）、`per_call_tools = True`
  （同批多个工具调用逐个评估、独立中断）；无 `state_schema` 字段；
- `deny` 不执行工具，返回 error `ToolMessage`：
  `"Tool call rejected by permission policy: <reason>"`；
- `ask` 经通用交互协议发起 `kind="tool_approval"` 中断；
  `interaction_id = f"perm-{tool_call_id}"`（无 id 时用内容哈希）；
- 工具执行结果（含 `Command`）原样透传，中间件不额外追加 State 更新。

## 审批弹框与回答

单选问题 `decision` 的选项：

- `approve`（Allow once）/ `reject`（Reject）；
- `always`（Always allow ...）：**仅当 `allow_always and decision.can_save`**
  时出现（不可逆、命中 guardrail、未知调用资源 `*`、禁止保存时一律不提供）。

载荷 `metadata`：`tool_name` / `tool_call_id` / `action` / `resources` /
`boundary` / `irreversible` / `known` / `reason` / `allowed_decisions` /
`save_rules`（mapping 列表）。

回答处理：

- `approve` → 执行工具；
- `reject` → error `ToolMessage` `"Tool call rejected by the user."`；
- `always` → 保存窄规则并执行工具；
- 用户取消（`cancelled=True`）视为拒绝：
  `"Tool call approval was cancelled by the user."`；
- 非法回答（不在选项内 / 缺必填答案）→ `InteractionValidationError`。

恢复方式同 HITL：`Command(resume=response)`（`resume_with_interaction` 辅助构造）。

## 可观测

每次确定最终效果时（引擎 allow / deny，或人工审批结束）若存在
`runtime.stream_writer` 则发出自定义流事件：

```json
{
  "type": "tool_permission.decision",
  "tool": "edit_doc",
  "action": "write",
  "resources": ["/a.md"],
  "known": true,
  "boundary": false,
  "irreversible": false,
  "engine_effect": "ask",
  "effect": "allow",
  "source": "human",
  "reason": "always",
  "saved": true,
  "saved_rules": [{"action": "write", "resource": "/a.md", "effect": "allow"}]
}
```

- `engine_effect` 为引擎判定效果；`effect` 为最终结果（`allow` / `deny`）；
- `source`：`rule` / `guardrail` / `default` / `irreversible` / `human`；
- `saved_rules` 仅在 `saved=True` 时出现；事件写入异常被吞掉，不影响运行。

## 与 HITL 的并存 / 冲突

- 两者可独立使用；同一 Agent 同时配置时，`create_agent` 构图前做冲突检测：
  HITL `interrupt_on`（非 `False`）的工具名，若策略
  `probe_gates_tool(name)` 判定为可能拦截（用空参数合成调用跑 analyzer + 引擎，
  结果非 `allow`；async analyzer 保守视为拦截）→ **fail-fast `ValueError`**
  并列出冲突工具名；
- 不重叠时共存：例如 HITL 管某些工具、策略通过显式 allow 规则或 analyzer
  让这些工具放行；或 HITL `interrupt_on[name]=False`；或换用其他中间件。

## 0.1.3 → 0.1.4 迁移对照（breaking）

| 0.1.3 | 0.1.4 |
|---|---|
| `ToolPermissionPolicyMiddleware` | `PermissionPolicyMiddleware` |
| 导出 `DecisionCallback` / `RiskLevel` / `PermissionMode` / `ToolPermissionState` | 全部移除；改用 `PermissionAssessment` / `PermissionRule` / `Effect` 等 |
| `mode="strict"/"smart"/"loose"` | `default_effect` + `rules` / `guardrails`（无 `smart` 模式） |
| `risk_levels` / `default_risk` | analyzer 的 `action` / `resources` / 标志 + `rules` / `default_effect` |
| `decision_model` / `decision_callback`（LLM 自动审批） | **已删除**（禁止 LLM 自动审批）；仅允许规则或人工审批 |
| 状态字段 `tool_permission_memory` + `reset_session_memory()` | **已删除**（无整工具会话记忆）；`always` 只保存窄 allow 规则到内存引擎并回调 `on_save_rules`，持久化由应用负责 |
| 选项 `approve_session` / `reject_session` | 仅 `always`（窄规则、可保存时） |
| 载荷 `metadata.risk` / `metadata.mode` / `metadata.args` | `action` / `resources` / `boundary` / `irreversible` / `known` / `reason` / `allowed_decisions` / `save_rules` |
| 事件字段 `risk` / `decision` | `action` / `resources` / `known` / `boundary` / `irreversible` / `engine_effect` / `effect` / `source` / `reason` / `saved`（+`saved_rules`） |

## 坑

- 需要 checkpointer（`requires_checkpointer=True`），否则 `create_agent` 报错；
- 未配置 analyzer 的工具默认 `known=False` → 默认 `ask`（`default_effect="allow"`
  也**不会**放行未知调用）；要自动放行必须为它提供 analyzer（或
  `fallback_analyzer`）并命中显式 `allow` 规则；未知调用也不提供 `always`；
- `shell_analyzer` 不配置时 shell 调用永远 `known=False`（只有显式 allow 规则
  或人工审批才能执行）；不要在 analyzer 里读取环境变量或发起网络请求；
- `apply_patch` 解析失败会变为 `known=False`、资源 `["*"]`（不会误放行）；
- `delete_file` / `move_file` 是不可逆的：即使显式 `allow` 规则也会降级为
  `ask`，且永不出现 `always`；
- sync agent 不能配 async analyzer（会抛 `ToolMiddlewareError`），请使用 async
  工具或 async 中间件构建 async agent。

相关：[HITL](hitl.md) · [通用交互协议](interaction-protocol.md) ·
[Filesystem](filesystem.md) · [Shell](shell.md) · [工具](../concepts/tools.md)
