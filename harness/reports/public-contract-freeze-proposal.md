# 公共契约冻结提案（M4 · 待发起者批准 · 2026-12-23 更新版）

> 依据 AGENTS.md §0.5：「仅对外暴露给用户/外部适配器/跨仓库的契约需冻结；
> 冻结时机为首次公开发布或被外部依赖前；变更须提案、更新 `COMPAT.md` 与回归
> 测试，并经发起者（人类）批准。」本提案即该流程的第一份正式提案。
>
> **更新说明**：初版写于 M3 收尾前；本版纳入 M3 后续增量后的完整公共面
> （middleware 契约、`Tool.afunc`、内置中间件构造签名、MCP 适配器、provider
> conformance 套件），并明确「不冻结面」。

## 1. 拟冻结的公共契约面

| # | 契约面 | 范围（公开符号 / 行为锚点） | 现有回归保护 |
|---|---|---|---|
| 1 | 消息类型 | `SystemMessage` / `HumanMessage` / `AIMessage` / `AIMessageChunk` / `ToolMessage` / `ToolMessageChunk` / `RemoveMessage` 字段与 `type` 判别值；`add_messages` 归约语义；`content` ↔ `content_blocks` 往返；`convert_to_messages` / `trim_messages` / `filter_messages` | `tests/test_messages.py`；差分 `test_diff_messages.py`（8 场景） |
| 2 | Tool 契约 | `Tool`（name / description / args_schema / func / **afunc** / return_direct）、`@tool` 推导规则、注入参数（Q52）、`ToolCallRequest`、工具节点错误归一（Q55）、pending tool calls 分派语义 | `tests/test_tools.py`；差分 `test_diff_tools.py`（8 场景） |
| 3 | Model 契约 | `BaseChatModel`（invoke / ainvoke / stream / astream / bind_tools / batch / abatch / with_structured_output）、`ModelProfile` / `model_profile`、统一错误族、结构化输出双策略（含流式） | `tests/test_chat_models.py`、`test_structured_output.py`、`test_structured_streaming.py`、`test_conformance.py`；差分 `test_diff_chat_models.py` / `test_diff_m2.py` |
| 4 | Agent / Goal 行为 | `create_agent` 参数与默认拓扑、强制 Goal 评审语义（Verdict / max_rounds / continuation / goal_reviewer 可替换）、`response_format` 接线、`create_harness_agent` 参数名（组合语义见 §2 不冻结） | `tests/test_agents.py`、`test_goal.py`、`test_examples.py` |
| 5 | **Middleware 契约** | `AgentMiddleware` 六钩子双轨（before/after agent·model 节点轨 + wrap model/tool 包装轨）+ `dynamic_prompt` / `state_schema` / `tools` / `filter_tools` 能力；顺序与短路语义（before 正序 / after 逆序 / wrap 外→内）；按需节点编译；`ModelRequest` / `ToolCallRequest` 字段与 `override()`；控制流信号不吞（`GraphInterrupt` / `ParentCommand` / `ToolMiddlewareError`）；内置中间件构造签名与消息文案锚点 | `tests/test_middleware*.py`、`test_middleware_conformance.py`、`test_middleware_shell.py`；差分 `test_diff_m3.py`（14 场景） |
| 6 | freegraph 接口映射 | `freegraph>=0.0.7,<0.1` 版本基线（Q28 基线 0.0.6 经 M1 增量提升）；checkpointer / store / interrupt / stream / Runtime 注入映射；`TypeCodec` 消息登记（稳定 type_id） | `tests/test_persistence.py`、`test_agents.py` 图映射断言、conformance |
| 7 | 配置映射 | `RunConfig` 九字段对齐、`configurable` / `thread_id` 兼容写法、context 一等公民（Q31–Q33） | `tests/test_agents.py`、`test_persistence.py` |
| 8 | **Provider 适配器契约** | `OpenAIChatModel` 协议面（构造参数语义 / 错误映射 / raw 保留 / 多模态翻译）、`init_chat_model` 解析语义、`AdapterDeclaration` + conformance 套件（契约版本）、预设元数据语义 | `tests/test_openai_compatible.py`、`test_conformance.py`、`test_registry.py`；差分 `test_diff_m2.py` |
| 9 | **MCP 适配器契约** | `MCPToolAdapter` / `McpClient` / `StdioTransport` / `HttpMcpTransport` 构造签名、`tools()` / `refresh()` / `close()` 语义、JSON-RPC 错误族（`McpError`）、`isError` → `ToolException` 映射 | `tests/live/test_live_mcp_server.py`（真实 SDK 服务器 E2E）、`tests/test_middleware_p5.py` |

## 2. 明确不冻结的面

| 面 | 理由 |
|---|---|
| MCP OAuth / 资源订阅、ProviderToolSearch、ToolEmulator、Rubric | 后置 / 不做（发起者裁定 2026-12-23：等有真实需求再做） |
| `create_harness_agent` 的组合语义（挂哪些中间件、顺序） | 便利封装层，内部组合允许演进；仅其参数名随 `create_agent` 冻结（面 #4） |
| 内置中间件的**内部实现**（`freechain.agents.middleware` 私有模块） | 只冻结构造签名与可观测行为（面 #5），实现允许重构 |
| 实验性 / 私有符号（`_` 前缀模块、`harness/` 内部） | 非公共面 |

## 3. 冻结声明（拟写入 COMPAT.md 顶部）

> **冻结声明（M4）**：上表九个契约面自首次公开发布（`0.1.0`）或首个外部依赖方
> 接入起冻结。冻结后的不兼容变更必须：① 本文件式提案 → 发起者批准；② 更新
> `COMPAT.md` 与 `CHANGELOG.md`；③ 补回归 / 差分测试后再合入。兼容新增
> （additive）不受限，但须登记 COMPAT 对应行。

## 4. 冻结后变更流程

1. 提案：在本目录新增 `contract-change-<topic>.md`（动机 / 影响面 / 迁移方案 / 回归计划）；
2. 发起者批准（AGENTS.md §0.1 / §0.3 审批流）；
3. 实现 + 回归 + 差分复跑；`COMPAT.md` / `CHANGELOG.md` 同步；
4. 版本号按 SemVer 风格递增（0.x 阶段不兼容变更递增 minor 并在 CHANGELOG 标注 BREAKING）。

## 5. 裁定记录

- **版本目标**：发起者已确认 **`0.1.0`**（2026-12-23）；PyPI 发布时机另行裁定。
- **冻结批准**：发起者已批准（2026-12-23）；冻结声明已写入 `COMPAT.md` §0。
  版本号已提升至 `0.1.0`（pyproject / `__version__` / conformance 范围同步）。