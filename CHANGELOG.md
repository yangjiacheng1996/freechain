# Changelog

本文件记录 freechain 的 noteworthy 变更。版本号遵循 SemVer 风格；0.x 阶段
API 可演进，但公开契约变更须提案并经发起者批准（AGENTS.md §0.5）。

PyPI 上的 `0.0.1` 为**发行名占位版**（name-reservation placeholder，
`import freechain` 仅返回版本号）；该占位记录予以保留（Q94），实际能力
以下方条目为准。

## [0.1.4] — 2026-12-27 — 工具权限策略重构：规则引擎 + analyzer + 硬红线（breaking）

- **破坏性变更：移除旧 `ToolPermissionPolicyMiddleware`**（无兼容层）：删除
  `freechain.agents.middleware.tool_permission` 模块与导出 `ToolPermissionPolicyMiddleware` /
  `DecisionCallback` / `RiskLevel` / `PermissionMode` / `ToolPermissionState`；
  删除 `tool_permission_memory` state 字段、`reset_session_memory()`、
  `approve_session` / `reject_session` 选项、`strict/smart/loose` 模式、
  `decision_model` / `decision_callback`（**禁止 LLM 自动审批**）与按工具名整工具会话记忆。
  完整旧→新对照与迁移说明见 `docs/zh/harness/tool-permission.md` /
  `docs/en/harness/tool-permission.md` 与 `COMPAT.md` §8。
- **新规则引擎**（`permission.py`）：`PermissionRule(action, resource, effect)`（构造 /
  `from_mapping` / `from_string("effect action resource")` / `to_mapping`）、
  `PermissionAssessment(action, resources, boundary, irreversible, known, reason, save_rules)`、
  `PermissionDecision`、`PermissionEngine`、`evaluate_permission`、`match_pattern`。
  语义：规则声明顺序评估、**后匹配者胜出**；通配 `*`/`?` 整值字号敏感（其余字面）；
  多资源 `deny > ask > allow`；无匹配默认 `ask`；`guardrails` 仅 `ask`/`deny`、
  最后执行、只能收紧、不可被 allow 规则 / 保存规则 / 审批绕过；`irreversible=True`
  只能 `ask`/`deny` 且不可保存；`known=False` fail-closed：无显式规则匹配时至少
  `ask`（`default_effect="allow"` 不适用于未知调用，`default_effect="deny"` 仍为
  `deny`），仅显式 allow 规则可放行且不可保存（永不提供 `always`）；
  `boundary=True` 由规则/默认决定。
- **插件化 analyzer**（`permission_analyzers.py`）：`ToolAnalyzer` / `ShellAnalyzer`
  协议（sync / async；async 在 async agent 路径 await，sync agent 显式
  `ToolMiddlewareError`）；`default_analyzers(shell_analyzer=None)` 内置
  Filesystem（`ls`/`read_file`/`glob_search`/`grep_search`/`write_file`/`edit_file`/
  `apply_patch`/`delete_file`/`move_file`）与 Shell（`run_command`/
  `run_background_command`/`wait_background_command`）适配器。`delete_file` /
  `move_file` 标记 `irreversible=True`；路径/模式遍历 `boundary=True`；
  `apply_patch` 解析失败与缺失参数 `known=False`；无 `shell_analyzer` 时 shell 调用
  `known=False`（无静态高危标签）；analyzer 异常/非法返回 fail-closed 为未知评估
  （reason 仅记录异常类型，不记录参数值）。支持 `fallback_analyzer`。
- **新中间件**（`permission_policy.py`）：`PermissionPolicyMiddleware(rules=(), *,
  guardrails=(), default_effect="ask", analyzers=None, fallback_analyzer=None,
  shell_analyzer=None, allow_always=True, on_save_rules=None)`；
  `requires_checkpointer=True`（无条件配置期 fail-fast）、`per_call_tools=True`、
  无 state 字段。`allow` 直接执行；`deny` 返回 error `ToolMessage`（不执行工具）；
  `ask` 经通用交互协议 `kind="tool_approval"` 中断（`interaction_id="perm-<tool_call_id>"`）：
  选项 `approve` / `reject` + `always`（仅 `allow_always and can_save`：known=True、
  非不可逆、无 guardrail 命中、窄规则非空）；`always` 把窄 `allow` 规则追加进内存引擎（后置
  生效）并调用 `on_save_rules(rules, assessment)`（异常包装为 `ToolMiddlewareError`
  传播）；保存规则不写 State；`cancelled=True` 视为拒绝；非法回答
  `InteractionValidationError`。载荷 `metadata` 含 `tool_name/tool_call_id/action/
  resources/boundary/irreversible/known/reason/allowed_decisions/save_rules`。
- **可观测事件**：`tool_permission.decision` 自定义流事件更新为
  `tool/action/resources/known/boundary/irreversible/engine_effect/effect/source/
  reason/saved`（`saved_rules` 仅在保存时出现）；writer 异常被吞掉不影响运行。
- **HITL 冲突检测适配**：`create_agent` 用 `probe_gates_tool(name)`（空参数合成
  analyzer + 引擎，async analyzer 保守视为拦截）与 HITL `interrupt_on`（非 `False`）
  求交集 → fail-fast `ValueError` 列出冲突工具名；规则显式 allow / HITL 豁免 /
  不重叠时允许共存。`HumanInTheLoopMiddleware` 保持冻结零改动；通用交互协议
  schema（`INTERACTION_PROTOCOL_VERSION=1`）不变（仅 `metadata` 示例更新）。
- **示例与文档**：`examples/interaction_demo.py` 改用新中间件 + analyzer；重写
  `docs/zh|en/harness/tool-permission.md`（含 0.1.3→0.1.4 迁移对照表），更新
  `docs/zh|en/harness/index.md` 选型表与 `interaction-protocol` 载荷示例；
  `COMPAT.md` 新增 §8 破坏性变更登记（移出符号 / 旧→新映射 / 冻结面说明）；
  README 16 语无权限策略引用，无需改动。
- 测试：新增 `tests/test_permission_engine.py`、`tests/test_permission_analyzers.py`、
  `tests/test_permission_policy.py`；删除旧 `tests/test_tool_permission.py`；
  既有 HITL / interaction / ask_user 测试全量回归。

## [0.1.3] — 2026-12-25 — 文件操作扩展 · 通用交互协议 · 权限策略 · 提问中间件

- **`FilesystemMiddleware` 扩展**：新增 `delete_file`（仅单个普通文件，拒绝目录与
  symlink）、`move_file`（根内移动/重命名，自动建父目录，`overwrite` 显式开关）、
  `apply_patch`（严格统一 diff 子集：`---`/`+++` + `@@` hunk、按声明行号精确匹配、
  不支持项明确报错；先全量校验后逐文件临时文件 + `os.replace` 原子替换）；
  `read_only=True` 仍只注入 `ls` / `read_file`。
- **通用用户交互协议**（`freechain.agents.middleware.interaction`，经
  `freechain.agents.middleware` 导出）：版本化 InteractionRequest/Response
  （`version` / `kind` / `id` / `title` / `description` / `questions`[单选/多选/
  文本/布尔/allow_custom/required/default] / `metadata`）；`request_interaction` +
  `resume_with_interaction` 共享中断恢复；默认 id 为内容确定性哈希（跨恢复重跑稳定，
  可显式覆盖）；完整校验 + `InteractionError` / `InteractionValidationError`。
- **`ToolPermissionPolicyMiddleware`**：风险分级（`read`/`write`/`high`，精确名 +
  fnmatch 通配，未配置默认 `high` fail-closed）；三模式（`strict` 每次审批 / `smart`
  决策模型或回调、解析失败与异常 fail-closed 转人工 / `loose` 全放行）；会话记忆
  （state 字段 `tool_permission_memory`，按线程隔离、可持久化、`reset_session_memory`
  清理）；决策自定义流事件；与 HITL 同工具重叠在 `create_agent` 阶段 fail-fast。
- **`AskUserQuestionMiddleware`**：`ask_user_question` 工具（单选/多选/文本/布尔、
  多题、allow_custom）；经通用协议中断/恢复并回传 JSON 答案；同批多提问串行
  （`per_call_tools`）；非法问题转 error ToolMessage；离线示例
  `examples/interaction_demo.py`。
- **`HumanInTheLoopMiddleware` 保持冻结**：API / 载荷 / 行为 / 既有测试零改动。
- 测试：新增 `tests/test_filesystem_ops.py`、`tests/test_interaction_protocol.py`、
  `tests/test_tool_permission.py`、`tests/test_ask_user.py`；文档 docs/zh + docs/en
  新增 `tool-permission` / `ask-user` / `interaction-protocol` 三章，更新
  `filesystem` 与 `harness/index` 选型表。
- 验收观察跟进：`apply_patch` 升级为两阶段提交（先全部暂存临时文件再逐个
  `os.replace`；replace 中途 I/O 失败时用内存原文回滚已替换文件并清理临时文件，
  回滚尽力而为）；协议 `default` 字段在请求校验期按回答规则校验（非 null 时；
  `default: null` 归一化为无默认值）；文档补充「权限策略 checkpointer 无条件要求」
  与「`per_call_tools` 权衡（tool node 本就顺序执行批内调用）」说明。

## [0.1.2] — 2026-12-24 — 品牌定稿 + Goal 评审前缀对齐

- **Goal 评审前缀对齐（perf）**：`ModelGoalReviewer` 复用与主循环相同的
  system 前缀发起评审调用 → 厂商前缀 KV cache 命中，评审边际成本降到
  后缀 prefill + 评审响应 decode（旧实现前缀第 0 token 分叉、缓存全 miss）；
  回归测试断言前缀对齐（`FakeChatModel.review_calls`）。
- **飞钱品牌定稿**：logo（圆形方孔钱 + 双翅 + 居中 U 型气浪线）、badges
  （Python ≥3.11 / release / license）、star 图；零依赖生成器
  `docs/assets/gen_brand_svgs.py`；根 README + 15 翻译全量铺开。

- **英文文档轮完成**：新增 `docs/en/` 英文镜像 26 章（入口 5 + concepts 9 +
  harness 10 + providers 2）；术语对齐 COMPAT.md；代码块与中文源结构逐字节
  一致（仅译中文注释、中文示例对话换英文）；样板章经发起者过目定调后批量铺开。
- **文档结构重组（发起者决策）**：中英文用户文档统一为 `docs/zh/` + `docs/en/`
  对称结构；`docs/` 根目录仅余 assets / zh / en / readme；26 章中文 `git mv`
  迁移（rename 保留历史）；全树相对链接统一重算（544 重写 + 489 旧路径映射 +
  38 深度修正），3649 链接 0 断链。
- **README 链接方向定稿**：中文 README → 中文文档；14 个非中文 README 与根
  README → 英文文档（特性表 + 用户文档节）；锚点随迁英文 slug（如
  `#pre-assembled-factory`）；README 家族终审计 1730 链接、0 断链、0 锚点问题。
- **顺带修正**：`docs/concepts/messages.md` 中文源一句歧义（英文版同步）；
  quickstart PyPI 状态更新（0.1.1 当前可用、0.1.0 已 yank）；26 个中文页加
  语言切换条。
- **CI 备注**：#22–#24 的 macOS 格为 runner 池高峰排队超时（基础设施问题，
  非代码问题）；本次提交触发的 CI 按发起者要求 rerun 保证全绿。

## [0.1.1] — 修复发布（取代被 yank 的 0.1.0）

- **修复（Q42 入口边界归一化）**：`create_agent` 返回的图此前把输入直透 freegraph，
  dict / `(role, content)` 元组 / 字符串消息样表示被 `add_messages` 拒绝
  （`'freechain' is not a package` 之外的另一类入口报错）。现新增 `AgentGraph`
  门面：`invoke` / `ainvoke` / `stream` / `astream` 入口先把消息样表示归一化为
  freechain 消息（Q42 宪法要求），核心归约语义不变；回归测试 ×3。
- 0.1.0 在 PyPI 上 **yank**（新安装不再解析到它）；0.1.1 为含修复的取代版本。

## [0.1.0] — 已被 0.1.1 取代（PyPI yank）

- 修复：`SubAgentMiddleware` 含异步工具的子智能体在同步编译父图（含同步编译图上的
  `ainvoke`）下委托失败的问题——`task` 同步路径改为独立线程 + 新事件循环驱动子智能体
  `ainvoke`，三种父图模式全可用（回归测试 ×3）。
- 新增：`PIIMiddleware.redact_text` 逐块脱敏原语（原始模型流 / 管线外文本）；
  `astream` 零泄漏回归测试。

### M3 — Middleware 与 Harness（已完成）

- 中间件引擎：按需节点编译（纯包装中间件零图节点）、`ModelRequest.model/tools`
  与 `override()`、`jump_to="end"` 路由、工具节点「未应答 pending tool calls」分派。
- 内置中间件：`ModelRetryMiddleware`、`ToolRetryMiddleware`、`ModelFallbackMiddleware`、
  `ModelCallLimitMiddleware`、`ToolCallLimitMiddleware`、`SummarizationMiddleware`、
  `ContextEditingMiddleware`（`ClearToolUsesEdit`）、`HumanInTheLoopMiddleware`、
  `TodoListMiddleware`、`PIIMiddleware`、`LLMToolSelectorMiddleware`、
  `FilesystemFileSearchMiddleware`（grep 默认 ripgrep、可回退纯 Python）、
  `ToolSearchMiddleware`（BM25 + 懒加载）、`SubAgentMiddleware`、`SkillsMiddleware`、
  `FilesystemMiddleware`、`MemoryMiddleware`、`ShellToolMiddleware`（短命令阻塞 +
  长命令后台 + 空闲边界同 id 回填）。
- 适配器与工厂：`MCPToolAdapter`（原生 JSON-RPC，stdio / HTTP，零 SDK）、
  `SkillsAdapter`、`create_harness_agent`（可选预装配 Harness 工厂）。
- 测试：每组件契约 + conformance（sync/async）；差分基线扩至 39 场景
  （M3 中间件 14 个）；真实 MCP stdio 服务器 E2E；真实模型 M3 冒烟
  （deepseek / minimax 各 5 项，env-gated）。
- 示例：`examples/middleware_tour.py`（离线，门禁化）。

### M2 — Provider 与结构化输出（已完成）

- `ModelProfile` / `model_profile`、统一模型错误族、`OpenAIChatModel`
  （零 SDK，httpx + anyio，SSE 流式、tool_calls、response_format、原始响应保留）、
  `init_chat_model` + 注册表 + 预设、`with_structured_output` 双策略（含流式）、
  `create_agent(response_format=...)`、`ConfigurableChatModel`、适配器契约 +
  conformance 套件、多模态 ↔ OpenAI parts 翻译、`batch` / `abatch`、
  `list_models` / `test_connection`、provider 插件发现、预设模型元数据。

### M1 — 最小 ReAct 主干（已完成）

- 消息体系（Pydantic v2 + freegraph reducer 复用）、工具系统（`@tool` / 注入 /
  错误归一）、`BaseChatModel` 最小契约 + `FakeChatModel`、`create_agent`
  （ReAct 树干 + 强制 Goal + Middleware 双轨 + freegraph 映射）、SQLite
  checkpoint + `TypeCodec` 登记、Q93 CI 门禁套件（零出站 / 源码策略 /
  依赖闭包 / 打包纯度 / 隔离导入）、差分基线首批、`examples/quickstart.py`。

## [0.0.1] — 占位发布

- 发行名占位（name-reservation placeholder）：仅保留包名，`import freechain`
  返回版本号；无实际能力。