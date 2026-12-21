# freechain

> **零账号 · 零 license key · 零主动出站 · 零 LangChain 依赖**
> —— 构建在 freegraph 图运行内核之上的 Framework 层，LangChain 式接口的完全独立实现。

**English:** freechain is a fully independent, account-free replacement for
LangChain-style agent development — no LangSmith account, no license keys, no
LangChain dependency — built as the Framework layer on top of the freegraph
graph runtime.

## 状态（2026-12-21 · M1 完成）

框架层最小闭环已落地并通过离线验收（`examples/quickstart.py` 可直接运行）：

- **messages**：现代核心消息集（Pydantic v2）、`content` / `content_blocks` 双视图、
  复用 freegraph 的 `add_messages` / `MessagesState` / `RemoveMessage` 单一归约器、
  序列化转换与实用工具（trim / filter / merge / 流式聚合）；
- **tools**：`@tool` 装饰器 + 轻量 `Tool` 契约、Pydantic 参数 schema、显式注入
  （`ToolRuntime` / `Injected*`）、单工具协议节点、错误结构化回填与严格模式；
- **chat_models**：provider 无关的 `BaseChatModel` 最小契约
  （`invoke` / `ainvoke` / `stream` / `astream` / `bind_tools`）与离线 `FakeChatModel` 夹具；
- **agents**：`create_agent`（ReAct 树干 + **强制 Goal 评审**（缺省模型评审）+
  Middleware 双轨 + freegraph 图映射 + HITL 基础 interrupt/恢复）；
- **persistence**：消息 `TypeCodec` 显式登记 + freegraph `SqliteSaver` /
  `AsyncSqliteSaver`（checkpoint / 跨轮记忆 / time-travel 已回归）。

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
- **M2**：provider 适配器（零 SDK 通用 OpenAI-compatible HTTP + 按需薄原生适配器）、
  `init_chat_model`、structured output（`response_format` / 双策略）、完整能力声明；
- **M3**：完整 HITL 中间件、Subagent / FileSearch / ToolSearch、MCP / Skills 适配器；
- 差分测试随 M1 基线（`COMPAT.md` §7）持续扩展。

## 许可证

[MIT](LICENSE)