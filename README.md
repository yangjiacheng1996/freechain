# freechain

> **零账号 · 零 license key · 零主动出站 · 零 LangChain 依赖**
> —— 构建在 freegraph 图运行内核之上的 Framework 层，LangChain 式接口的完全独立实现。

**English:** freechain is a fully independent, account-free replacement for
LangChain-style agent development — no LangSmith account, no license keys, no
LangChain dependency — built as the Framework layer on top of the freegraph
graph runtime.

## 状态（2026-12-23 · M1 完成；M2 完成；M3 完成）

**M1（框架层最小闭环，已完成）**：现代消息体系 / 工具系统 / `BaseChatModel` 最小契约与
离线 `FakeChatModel` / `create_agent`（ReAct 树干 + 强制 Goal 评审 + Middleware 双轨）/
SQLite checkpoint 持久化；离线示例见 `examples/quickstart.py`。

**M2（provider 层与结构化输出，主体已落地）**：

- `ModelProfile` 能力声明（provider / model / context_window / tools·streaming·vision·reasoning /
  `structured_output_methods`）+ 统一模型错误族（认证 / 限流 / 超时 / 上下文超限 / 内容拒绝 /
  工具调用 / 服务端 / 未知 / 结构化输出，保留 status / body / raw_response / `__cause__`）；
- 零 SDK 通用 **OpenAI-compatible HTTP 适配器** `OpenAIChatModel`（`httpx` + `anyio`，
  invoke / ainvoke / SSE stream / astream、tool_calls 解析、`response_format` 透传、原始响应保留）；
- `init_chat_model`（`provider:model` / `model_provider=`）+ 显式注册表 `register_chat_model` +
  内置小型预设（`openai` / `deepseek` / `minimax` 的默认 base_url 与已知结构化策略）；
- 结构化输出 `with_structured_output`（provider 原生 `json_schema` / `json_object` 与
  `tool_calling` 双策略、流式 `stream`/`astream`、`StructuredOutputError`、重试与 `retry_hook`）+
  `create_agent(response_format=...)`（`structured_response` 状态键）；
- `configurable_fields` 运行期可配（`ConfigurableChatModel`）、适配器契约与 conformance 套件
  （`CONTRACT_VERSION` / `AdapterDeclaration` / `check_model_conformance`）、
  deepseek / minimax 真实端点 live 冒烟（`tests/live/`，环境变量 opt-in，默认 CI skip）；
- **多模态翻译**：内容块 ↔ OpenAI parts 双向翻译（`text` / `image_url` / `input_audio` / `file`；
  `video` 不支持，与 OpenAI chat completions 一致），请求侧 `convert_to_openai_messages`、
  响应侧 `openai_content_to_blocks`（适配器已接入）；
- **`batch` / `abatch`**：批量入口（顺序默认实现；`return_exceptions` 可选收集异常；适配器可覆盖）；
- **显式探测端点**：`OpenAIChatModel.list_models()`（`GET /models`）与 `test_connection()`
  （`ConnectionResult`，provider 错误不抛出而上报）——均为 Q68 显式出网入口；
- **provider 插件发现**：`discover_providers(allow=…, deny=…)` 从 `freechain.providers`
  entry-point 组**显式**加载（绝不隐式发现），`allow` 限定可信发行包白名单；
- **预设模型元数据**：`PROVIDER_PRESETS` 携带 provider 级 context_window / vision / reasoning
  默认值（deepseek / minimax 取自厂商文档；openai 保守留空），均可经 `profile=` 覆盖。

**B 类收尾说明**：原生协议薄适配器（Anthropic / Gemini 等）**不做**——发起者裁定统一使用
OpenAI 格式；其余 B 类（list models / test connection、provider 插件发现、预设模型元数据、
多模态翻译、`batch` / `abatch`）均已完成（2026-12-22）。

**M3（中间件与 Harness，已完成 · 含后续增量与真实环境 E2E）**：

- 中间件引擎支持按需节点编译（仅编译被覆盖的节点轨钩子；纯包装中间件零节点）；
  `ModelRequest` 携带 `model` / `tools` 与 `override()`，支撑回退与后续工具选择；
  `jump_to="end"` 路由与工具节点「未应答 pending tool calls」分派；
- P1 内置中间件：`ModelRetryMiddleware` / `ToolRetryMiddleware`、
  `ModelFallbackMiddleware`、`ModelCallLimitMiddleware` / `ToolCallLimitMiddleware`、
  `SummarizationMiddleware`、`ContextEditingMiddleware` + `ClearToolUsesEdit`
  （全部含同步/异步与契约 + conformance 测试；经 `freechain.agents.middleware` 导出）；
- P2 内置中间件：`HumanInTheLoopMiddleware`（wrap_tool_call + freegraph `interrupt`，
  approve / edit / reject，需 checkpointer）、`TodoListMiddleware`（`write_todos` 工具 +
  `todos` 状态 + 并发写保护）、`PIIMiddleware`（email / credit_card / ip / mac_address / url
  检测，redact / mask / hash / block，输入 / 输出 / 工具结果脱敏）；
- P3 内置中间件：`LLMToolSelectorMiddleware`（LLM 工具选择，结构化输出优先 / JSON 回退还退，
  `max_tools` / `always_include` / `on_parsing_failure`）、`FilesystemFileSearchMiddleware`
  （`glob_search` / `grep_search` 工具，根目录隔离与 symlink 防护；grep 默认 ripgrep、可回退纯 Python）；
- P4 Harness 中间件：`SubAgentMiddleware`（`task` 工具 + 隔离子代理）、`SkillsMiddleware`
  （技能目录热重载 + `load_skill` 渐进披露）、`FilesystemMiddleware`（根目录隔离的
  ls/read/write/edit 工具）、`MemoryMiddleware`（freegraph `Store` 长期记忆工具）；
- P5 工具搜索与适配器：`ToolSearchMiddleware`（BM25 工具检索 + 懒加载，可插拔 retriever）、
  `MCPToolAdapter`（原生 JSON-RPC MCP 客户端，stdio / HTTP 传输，零 SDK 依赖）、
  `SkillsAdapter`（技能目录 → 工具契约）、`create_harness_agent`（可选预装配 harness 工厂）。
- M3 后续增量（发起者要求）：`ShellToolMiddleware`（短命令阻塞 + 长命令后台 + 空闲边界同 id
  回填 + `allowed_prefixes` 白名单）、`FilesystemFileSearchMiddleware` ripgrep 支持、
  `Tool.afunc` 原生异步路径（子智能体在异步 agent 中不再同步阻塞）；
- 真实环境 E2E：官方 MCP Python SDK stdio 服务器端到端（`tests/live/test_live_mcp_server.py`，
  `e2e` 测试期依赖组）+ 真实模型 M3 中间件冒烟（`tests/live/test_live_m3_e2e.py`：MCP 工具 /
  shell / 子智能体 / HITL 中断恢复 / 摘要，deepseek 与 minimax 各 5 项全过；未设凭证时 skip）；
- 差分基线扩展至 39 场景（M3 中间件 14 个，`tests/differential/test_diff_m3.py`）。

**历史说明（Q94）**：PyPI 上的 `0.0.1` 是**发行名占位版**（name-reservation
placeholder，`import freechain` 仅返回版本号）。该能力现已具备；占位发布记录予以保留，
当前主分支能力以上文为准。

> 本项目为**完全独立实现**，非 LangChain Inc. 产品，与 LangChain Inc. 无任何关联、
> 未获其背书。LangChain / LangSmith / LangGraph 等名称仅用于描述性对照，
> 概念对照与差异登记见 [`COMPAT.md`](COMPAT.md)。

## 快速体验（离线、零密钥）

```bash
uv sync
uv run python examples/quickstart.py
```

示例演示 Q6 验收闭环：用户输入 → 模型 `tool_calls` → 工具执行 → `ToolMessage`
回填 → 模型最终回答，含 middleware 钩子、强制 Goal 评审与 checkpoint 跨轮记忆。

## 与 freegraph 的关系

freechain 是 **freegraph** 的姊妹项目：

| 层 | 项目 | 职责 |
|---|---|---|
| Runtime | **freegraph** | State / Node / Edge 图运行时、checkpoint / store / interrupt / stream / 可观测 / 渲染 |
| Framework | **freechain** | messages / tools / model 抽象、ReAct Agent Loop、middleware、结构化输出（M2）、配置与上下文映射 |

- 契约基线：freegraph **C1–C24 + C26–C27** active 清单（AGENTS.md Q26；C25 作废不复用），
  权威来源 `freegraph/harness/reports/Q8-图运行时最小契约.md` §3.4，编号以该表为准；
- 版本基线：`freegraph>=0.0.7,<0.1`；能力缺失一律回 freegraph 补齐，freechain 不绕行（Q27）；
- freechain 只导入 freegraph 公开面（`graph` / `contracts` / `persistence` /
  `observability` / `rendering`），不触碰内部模块。

## 红线（CI 门禁化）

- 依赖闭包无 `langchain*` / `langgraph*` / `langsmith*` / `deepagents`
  （依赖闭包扫描 + 隔离 venv 导入检查）；
- 不读任何环境变量、不主动出站、不内置 telemetry；危险能力显式授权
  （零出站 socket 门禁 + 源码静态扫描）；
- 不承载外部（LangChain 系）消息 / 工具对象；用户外部对象须先转换为 freechain 类型；
- 独立实现、不使用 LangChain 系商标 / logo / 官方文案。

## 文档导航

| 文件 | 内容 |
|---|---|
| [`AGENTS.md`](AGENTS.md) | 宪法级开发指南（100 问已确认决策与约束） |
| [`COMPAT.md`](COMPAT.md) | LangChain 概念对照（SAME / STRICTER / DIFF / DEFERRED）+ 差分测试基线 |
| [`harness/weekly/`](harness/weekly/) | 进度周报 |
| `examples/` | 可运行示例（离线） |

## 路线图

- **M1 ✅**：最小 ReAct 树干纵向切片（上文能力 + 测试 / CI 门禁）；
- **M2 ✅**：`ModelProfile`、统一模型错误族、零 SDK 通用 OpenAI-compatible HTTP 适配器、
  `init_chat_model`（含 `configurable_fields` 运行期可配）+ 显式注册表 / 预设、结构化输出双策略
  （含流式 `stream`/`astream`）+ `create_agent(response_format=...)`、适配器契约与 conformance 套件、
  真实厂商 live 冒烟（`tests/live/`；deepseek / minimax 实测通过，环境变量 opt-in）；
- **M3 ✅**：中间件与 Harness 全套（重试/回退/限额/摘要/上下文编辑、HITL、Todo/PII、工具选择、文件搜索/工具搜索、SubAgent/Skills/Filesystem/Memory、MCP / Skills 适配器、可选预装配 harness 工厂）；
- 差分测试随基线（`COMPAT.md` §7）持续扩展。

## 许可证

[MIT](LICENSE)