# freechain

![freechain · 飞钱 标志](../assets/logo.svg)

> **freechain（飞钱）· 零账号 · 零 license key · 零主动出站 · 零 LangChain 依赖**
> —— 构建在 freegraph 图运行内核之上的 Agent 框架：把「会用工具、可被审批中断、
> 可持久化重放」的智能体，写成几十行 Python。
>
> **飞钱**：唐代「飞钱」是最早的汇兑凭证——此地存钱、凭券异地取钱，一条可验证
> 的凭据链跨越山河。freechain 亦然：智能体的每一步都是可验证、可中断、可回放
> 链条上的一环，而方向盘始终在人手里。

![freechain badges](../assets/badges.svg)

[English](../../README.md) · **简体中文** · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**状态**：M1–M4 与英文文档轮已完成；首个能力版本 **0.1.1** 已发布
（取代被 yank 的 0.1.0）。

> **独立实现声明**：freechain 为**完全独立实现**，非 LangChain Inc. 产品，与 LangChain Inc.
> 无任何关联、未获其背书。LangChain / LangSmith / LangGraph 等名称仅用于描述性对照
> （同名 API 便于迁移），概念对照与差异登记见 [`COMPAT.md`](../../COMPAT.md)。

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

## 特性一览（特性 – demo 证明 – 文档 一一对应）

> 每个特性三个入口：**插图**（看形）、**离线 demo 脚本**（跑之，知其然）、
> **文档章节**（究其所以然）。一键全跑：`uv run python examples/features/run_all.py`
> （24/24 离线、零密钥、零出网）。插图由零依赖生成器
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py) 产出。

| 插图 | 特性 | demo 证明 | 文档 |
|---|---|---|---|
| ![消息与归约](../assets/features/01_messages.svg) | **消息与归约** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../zh/concepts/messages.md) |
| ![工具系统](../assets/features/02_tools.svg) | **工具系统** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../zh/concepts/tools.md) |
| ![模型契约](../assets/features/03_models.svg) | **模型契约** | [`03_models.py`](../../examples/features/03_models.py) | [models](../zh/concepts/models.md) |
| ![结构化输出](../assets/features/04_structured_output.svg) | **结构化输出** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../zh/concepts/structured-output.md) |
| ![流式](../assets/features/05_streaming.svg) | **流式** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../zh/concepts/streaming.md) |
| ![Agent 与 ReAct 循环](../assets/features/06_agents.svg) | **Agent 与 ReAct 循环** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../zh/concepts/agents.md) |
| ![Goal 强制评审](../assets/features/07_goal.svg) | **Goal 强制评审** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../zh/concepts/goal.md) |
| ![Middleware 双轨](../assets/features/08_middleware.svg) | **Middleware 双轨** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../zh/concepts/middleware.md) |
| ![持久化 / 中断 / Store](../assets/features/09_persistence.svg) | **持久化 / 中断 / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../zh/concepts/persistence.md) |
| ![重试与回退](../assets/features/10_retry_fallback.svg) | **重试与回退** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [index](../zh/harness/index.md) |
| ![调用限额](../assets/features/11_call_limits.svg) | **调用限额** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [index](../zh/harness/index.md) |
| ![摘要与上下文编辑](../assets/features/12_context.svg) | **摘要与上下文编辑** | [`12_context.py`](../../examples/features/12_context.py) | [index](../zh/harness/index.md) |
| ![HITL 人工审批](../assets/features/13_hitl.svg) | **HITL 人工审批** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../zh/harness/hitl.md) |
| ![PII 脱敏](../assets/features/14_pii.svg) | **PII 脱敏** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../zh/harness/pii.md) |
| ![Todo 规划](../assets/features/15_todo.svg) | **Todo 规划** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../zh/harness/todo.md) |
| ![工具搜索与选择](../assets/features/16_tool_search.svg) | **工具搜索与选择** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../zh/harness/tool-search.md) |
| ![子智能体](../assets/features/17_subagent.svg) | **子智能体** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../zh/harness/subagent.md) |
| ![Skills 技能](../assets/features/18_skills.svg) | **Skills 技能** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../zh/harness/skills.md) |
| ![文件系统与文件搜索](../assets/features/19_filesystem.svg) | **文件系统与文件搜索** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../zh/harness/filesystem.md) |
| ![长期记忆](../assets/features/20_memory.svg) | **长期记忆** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../zh/harness/memory.md) |
| ![Shell 命令](../assets/features/21_shell.svg) | **Shell 命令** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../zh/harness/shell.md) |
| ![MCP 适配器](../assets/features/22_mcp.svg) | **MCP 适配器** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../zh/providers/mcp.md) |
| ![OpenAI-compatible provider](../assets/features/23_providers.svg) | **OpenAI-compatible provider** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../zh/providers/openai-compatible.md) |
| ![Harness 预装配工厂](../assets/features/24_harness_factory.svg) | **Harness 预装配工厂** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search.md#预装配工厂](../zh/harness/tool-search.md#预装配工厂) |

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

更多可运行示例：[`examples/middleware_tour.py`](../../examples/middleware_tour.py)
（PII / todo / tool search / HITL / 摘要 / 限额 离线巡演）。

## 加入成本有多低

- **安装**：Python ≥ 3.11；基础依赖仅 `freegraph` / `pydantic` / `httpx` / `anyio`
  （零厂商 SDK、零 LangChain 依赖）。PyPI 当前为 `0.0.1` 占位版；能力版本随
  `0.1.1` 发布（0.1.0 已 yank），`pip install freechain` 直接安装使用。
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

完整文档入口：**[`docs/index.md`](../zh/index.md)**（Overview + 全目录）。按你的身份选路径：

| 你是谁 | 路径 |
|---|---|
| 第一次听说 | [Quickstart](../zh/quickstart.md)（5 分钟离线 + 真实模型跑通） |
| 评估是否采用 | [设计理念](../zh/philosophy.md) → 本 README 特性地图 → [COMPAT.md](../../COMPAT.md) |
| 写代码查能力 | 概念篇 / Harness 篇 / Provider 篇（下面直达链接） |
| 从 LangChain 迁移 | [迁移指南](../zh/migration.md) |
| 写测试 / 排查 | [测试与离线验收](../zh/testing.md) |

**概念篇**：[消息](../zh/concepts/messages.md) · [工具](../zh/concepts/tools.md) ·
[模型契约](../zh/concepts/models.md) · [结构化输出](../zh/concepts/structured-output.md) ·
[流式](../zh/concepts/streaming.md) · [Agent 与 ReAct 循环](../zh/concepts/agents.md) ·
[Goal 强制评审](../zh/concepts/goal.md) · [Middleware 双轨](../zh/concepts/middleware.md) ·
[持久化/中断/Store](../zh/concepts/persistence.md)

**Harness 能力篇**：[总览与选型](../zh/harness/index.md) · [HITL 审批](../zh/harness/hitl.md) ·
[PII 脱敏](../zh/harness/pii.md) · [Todo 规划](../zh/harness/todo.md) · [子智能体](../zh/harness/subagent.md) ·
[Skills 技能](../zh/harness/skills.md) · [文件系统](../zh/harness/filesystem.md) ·
[长期记忆](../zh/harness/memory.md) · [Shell 命令](../zh/harness/shell.md) ·
[工具搜索与选择](../zh/harness/tool-search.md)

**Provider 与工程**：[OpenAI-compatible 适配器](../zh/providers/openai-compatible.md) ·
[MCP 适配器](../zh/providers/mcp.md) · [测试](../zh/testing.md) · [迁移](../zh/migration.md)

### 仓库其他文档

| 文件 | 内容 |
|---|---|
| [`AGENTS.md`](../../AGENTS.md) | 宪法级开发指南（100 问已确认决策与约束） |
| [`COMPAT.md`](../../COMPAT.md) | LangChain 概念对照（SAME / STRICTER / DIFF / DEFERRED）+ 差分测试基线 |
| [`CHANGELOG.md`](../../CHANGELOG.md) | 版本变更记录 |
| [`RELEASING.md`](../../RELEASING.md) | 发布手册（Releases 打包 → PyPI 自动发布） |
| [`harness/weekly/`](../../harness/weekly) | 进度周报 |
| [`examples/`](../../examples) | 可运行示例（离线） |

## 路线图

- **M1 ✅**：最小 ReAct 树干纵向切片；
- **M2 ✅**：provider 层与结构化输出（含 live 冒烟）；
- **M3 ✅**：中间件与 Harness 全套 + 真实环境 E2E；
- **M4 ✅**：兼容、文档与发布准备——公共契约冻结（已批准并声明于 COMPAT §0）、
  CHANGELOG、RELEASING 手册、16 语 README、24 个特性 demo；发布已执行
  （v0.1.1 为 PyPI 当前版本，0.1.0 已 yank）；英文文档轮次已完成
  （[`docs/en/`](../en/index.md)）。

**历史说明（Q94）**：PyPI 上的 `0.0.1` 是**发行名占位版**（name-reservation
placeholder，`import freechain` 仅返回版本号）。该能力现已具备；占位发布记录予以保留，
当前主分支能力以上文为准。

License: MIT

![freechain star history](../assets/star-history.svg)