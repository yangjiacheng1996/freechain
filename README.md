# freechain

> **零账号 · 零 license key · 零主动出站 · 零 LangChain 依赖**
> —— 构建在 freegraph 图运行内核之上的 Agent 框架：把「会用工具、可被审批中断、
> 可持久化重放」的智能体，写成几十行 Python。

**状态**：M1（主干）/ M2（provider 与结构化输出）/ M3（中间件与 Harness）已完成；
首个能力版本 **0.1.0**（版本号已提升，待发布）。

> **独立实现声明**：freechain 为**完全独立实现**，非 LangChain Inc. 产品，与 LangChain Inc.
> 无任何关联、未获其背书。LangChain / LangSmith / LangGraph 等名称仅用于描述性对照
> （同名 API 便于迁移），概念对照与差异登记见 [`COMPAT.md`](COMPAT.md)。

```mermaid
flowchart LR
    U["你的代码 / AI 智能体"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["freechain 框架层"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["模型节点"] -->|"tool_calls"| T["Tool Node 执行工具"]
            T -->|"ToolMessage 回填"| M
            M -->|"无 tool_calls"| G["Goal 评审（idle 边界）"]
            G -->|"continue"| M
        end
        MW["Middleware 双轨<br/>before/after agent·model（节点轨）<br/>wrap model/tool（包装轨）"] -.横切.-> LOOP
    end
    LOOP --> FG["freegraph 运行时<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>OpenAI-compatible · 零厂商 SDK"]
```

## 你能用它做什么

| 你想构建… | freechain 给你… |
|---|---|
| 编码 / 运维 Agent（调工具、跑 shell、读写文件） | `create_agent` + 开放 `Tool` 契约 + Shell / Filesystem / Skills 中间件 |
| 客服 / 内部助手 Agent（敏感操作审批、隐私脱敏、长对话摘要、跨会话记忆） | `HumanInTheLoop` / `PII` / `Summarization` / `Memory` 中间件 |
| 多步自动化 / RPA（失败重试、模型回退、调用限额、中断续跑、断点恢复） | `Retry` / `Fallback` / `CallLimit` 中间件 + freegraph interrupt / checkpoint |
| 工具很多的 Agent（几百个工具塞不进模型上下文） | `ToolSearch`（BM25 懒加载）/ `LLMToolSelector`（LLM 挑选） |
| 多智能体协作（主 Agent 委派子 Agent） | `SubAgentMiddleware`（隔离子代理 + 异步原生路径） |
| 从 LangChain 迁移 | 同名同签名核心 API + `COMPAT.md` 逐符号对照 + 39 个差分场景锚定行为 |

## 30 秒看懂：一张图

上方主图即全部架构：**你只面对 `create_agent`**；模型与工具在 ReAct 循环里往复，
Goal 插件在循环想收尾时强制评审「目标真的完成了吗」；middleware 以六类钩子横切
注入；底下是 freegraph 提供状态 / 路由 / 持久化 / 中断 / 流式；右边是零 SDK 的
OpenAI-compatible provider 适配。

## 5 分钟看懂：特性地图

| 分组 | 能力（每项一句话价值） |
|---|---|
| **核心循环** | 消息体系（Pydantic v2 + 单 reducer）；`@tool` 零样板定义工具；`BaseChatModel` 最小契约 + 离线 `FakeChatModel`；`create_agent` 一键装配 ReAct 图；强制 Goal 评审防「假完成」 |
| **可靠性中间件** | `ModelRetry` / `ToolRetry`（指数退避）；`ModelFallback`（主模型挂了自动换备胎）；`ModelCallLimit` / `ToolCallLimit`（防失控循环）；`Summarization`（长对话自动压缩）；`ContextEditing`（清理旧工具输出省 token） |
| **安全与治理** | `HumanInTheLoop`（工具执行前中断审批，approve/edit/reject）；`PII`（邮箱/卡号/IP/MAC/URL 检测，redact/mask/hash/block）；Shell `allowed_prefixes` 白名单 |
| **Harness 组件** | `TodoList`（任务规划工具）；`ToolSearch` / `LLMToolSelector`（大工具目录懒加载）；`SubAgent`（委派）；`Skills`（技能目录热重载渐进披露）；`Filesystem`（根目录隔离读写）；`Memory`（Store 长期记忆）；`Shell`（短命令阻塞 + 长命令后台回填） |
| **Provider 层** | 零厂商 SDK 的 OpenAI-compatible HTTP 适配器（流式 / tool_calls / 原始响应保留）；`init_chat_model` 注册表 + 预设；结构化输出双策略（json_schema / json_object / tool_calling，含流式）；多模态 ↔ OpenAI parts 翻译；统一错误族 |
| **可信度** | 564 测试 + 40 skip（live opt-in）；每组件契约 + sync/async conformance；对 LangChain 1.7.1 差分 39 场景；真实 MCP stdio 服务器 E2E；真实模型（deepseek / minimax）冒烟；零出站 / 源码策略 / 依赖闭包 / 打包纯度门禁 |

## ReAct 循环与 middleware 双轨：钩子长在哪

```mermaid
flowchart TB
    BA["before_agent（节点轨）"] --> BM["before_model（节点轨）"]
    BM --> WM["wrap_model_call（包装轨，注册序外→内嵌套）"]
    WM --> MO["模型调用"]
    MO --> AM["after_model（节点轨，逆序）"]
    AM -->|"有 tool_calls"| WT["wrap_tool_call → Tool Node 派发执行"]
    WT --> BM
    AM -->|"无 tool_calls"| GO["Goal 评审"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent（节点轨）"]
```

- **节点轨**（before/after agent·model）：参与图执行顺序、可流式观测、可持久化；
  适合改状态 / 改写历史（如 `Summarization`、后台 shell 结果回填）。
- **包装轨**（wrap model/tool）：不新增图节点，嵌套包裹单次调用；适合重试 / 回退 /
  脱敏 / 拦截审批。
- 纯包装中间件**零图节点**开销；节点轨按需编译（只编译被覆盖的钩子）。

## 快速上手

离线零密钥（CI / 本地验证用，`FakeChatModel` 回放）：

```bash
uv sync && uv run python examples/quickstart.py
```

真实模型（凭据显式传入，绝不读环境变量）：

```python
from freechain.agents import create_agent
from freechain.chat_models import init_chat_model
from freechain.tools import tool


@tool
def get_weather(city: str) -> str:
    """Return the weather for a city."""
    return f"{city}: sunny"


model = init_chat_model("deepseek:deepseek-flash", api_key="sk-...")
agent = create_agent(model, [get_weather])
print(agent.invoke({"messages": [{"role": "user", "content": "北京天气？"}]}))
```

更多可运行示例：[`examples/middleware_tour.py`](examples/middleware_tour.py)
（PII / todo / tool search / HITL / 摘要 / 限额 离线巡演）。

## 加入成本有多低

- **安装**：Python ≥ 3.11；基础依赖仅 `freegraph` / `pydantic` / `httpx` / `anyio`
  （零厂商 SDK、零 LangChain 依赖）。PyPI 当前为 `0.0.1` 占位版；能力版本随
  `0.1.0` 发布，当前可从仓库直接安装使用。
- **上手路径**：读一个示例（10 行）→ 换真实模型 → 按需挂中间件；不读源码也能
  完成（本 README + `COMPAT.md` + 示例即全部接口面）。
- **AI 智能体辅助编程友好**：接口命名与 LangChain v1 对齐、单一入口
  `create_agent`、错误信息自解释；差分测试保证与上游重叠行为一致，AI 生成的
  LangChain 风格代码大概率直接可用。

## 红线（CI 门禁化）

- 依赖闭包无 `langchain*` / `langgraph*` / `langsmith*` / `deepagents`
  （依赖闭包扫描 + 隔离 venv 导入检查）；
- 不读任何环境变量、不主动出站、不内置 telemetry；危险能力显式授权
  （零出站 socket 门禁 + 源码静态扫描）；
- 不承载外部（LangChain 系）消息 / 工具对象；用户外部对象须先转换为 freechain 类型；
- 独立实现、不使用 LangChain 系商标 / logo / 官方文案。

## 用户文档（docs/）

完整文档入口：**[`docs/index.md`](docs/index.md)**（Overview + 全目录）。按你的身份选路径：

| 你是谁 | 路径 |
|---|---|
| 第一次听说 | [Quickstart](docs/quickstart.md)（5 分钟离线 + 真实模型跑通） |
| 评估是否采用 | [设计理念](docs/philosophy.md) → 本 README 特性地图 → [COMPAT.md](COMPAT.md) |
| 写代码查能力 | 概念篇 / Harness 篇 / Provider 篇（下面直达链接） |
| 从 LangChain 迁移 | [迁移指南](docs/migration.md) |
| 写测试 / 排查 | [测试与离线验收](docs/testing.md) |

**概念篇**：[消息](docs/concepts/messages.md) · [工具](docs/concepts/tools.md) ·
[模型契约](docs/concepts/models.md) · [结构化输出](docs/concepts/structured-output.md) ·
[流式](docs/concepts/streaming.md) · [Agent 与 ReAct 循环](docs/concepts/agents.md) ·
[Goal 强制评审](docs/concepts/goal.md) · [Middleware 双轨](docs/concepts/middleware.md) ·
[持久化/中断/Store](docs/concepts/persistence.md)

**Harness 能力篇**：[总览与选型](docs/harness/index.md) · [HITL 审批](docs/harness/hitl.md) ·
[PII 脱敏](docs/harness/pii.md) · [Todo 规划](docs/harness/todo.md) · [子智能体](docs/harness/subagent.md) ·
[Skills 技能](docs/harness/skills.md) · [文件系统](docs/harness/filesystem.md) ·
[长期记忆](docs/harness/memory.md) · [Shell 命令](docs/harness/shell.md) ·
[工具搜索与选择](docs/harness/tool-search.md)

**Provider 与工程**：[OpenAI-compatible 适配器](docs/providers/openai-compatible.md) ·
[MCP 适配器](docs/providers/mcp.md) · [测试](docs/testing.md) · [迁移](docs/migration.md)

### 仓库其他文档

| 文件 | 内容 |
|---|---|
| [`AGENTS.md`](AGENTS.md) | 宪法级开发指南（100 问已确认决策与约束） |
| [`COMPAT.md`](COMPAT.md) | LangChain 概念对照（SAME / STRICTER / DIFF / DEFERRED）+ 差分测试基线 |
| [`CHANGELOG.md`](CHANGELOG.md) | 版本变更记录 |
| [`RELEASING.md`](RELEASING.md) | 发布手册（Releases 打包 → PyPI 自动发布） |
| [`harness/weekly/`](harness/weekly/) | 进度周报 |
| [`examples/`](examples/) | 可运行示例（离线） |

## 路线图

- **M1 ✅**：最小 ReAct 树干纵向切片；
- **M2 ✅**：provider 层与结构化输出（含 live 冒烟）；
- **M3 ✅**：中间件与 Harness 全套 + 真实环境 E2E；
- **M4（进行中）**：兼容、文档与发布准备——公共契约冻结提案（见
  `harness/reports/public-contract-freeze-proposal.md`）、CHANGELOG、
  0.1.0 发布准备与门禁复核。

**历史说明（Q94）**：PyPI 上的 `0.0.1` 是**发行名占位版**（name-reservation
placeholder，`import freechain` 仅返回版本号）。该能力现已具备；占位发布记录予以保留，
当前主分支能力以上文为准。