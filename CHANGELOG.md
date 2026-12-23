# Changelog

本文件记录 freechain 的 noteworthy 变更。版本号遵循 SemVer 风格；0.x 阶段
API 可演进，但公开契约变更须提案并经发起者批准（AGENTS.md §0.5）。

PyPI 上的 `0.0.1` 为**发行名占位版**（name-reservation placeholder，
`import freechain` 仅返回版本号）；该占位记录予以保留（Q94），实际能力
以下方条目为准。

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