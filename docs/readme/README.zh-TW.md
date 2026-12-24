# freechain

![freechain · 飞钱 logo](../assets/logo.svg)

> **零帳號 · 零 license key · 零主動出站 · 零 LangChain 依賴**
> —— 構建在 freegraph 圖運行內核之上的 Agent 框架：把「會用工具、可被審批中斷、
> 可持久化重放」的智能體，寫成幾十行 Python。

![freechain badges](../assets/badges.svg)

**繁體中文** · [English](../../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [Русский](README.ru.md) · [Polski](README.pl.md) · [Nederlands](README.nl.md) · [Svenska](README.sv.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [فارسی](README.fa.md)

**狀態**：M1–M4 與英文文件輪已完成；首個能力版本 **0.1.1** 已發布（取代被 yank 的 0.1.0）。

> **獨立實現聲明**：freechain 為**完全獨立實現**，非 LangChain Inc. 產品，與 LangChain Inc.
> 無任何關聯、未獲其背書。LangChain / LangSmith / LangGraph 等名稱僅用於描述性對照
> （同名 API 便於遷移），概念對照與差異登記見 [`COMPAT.md`](../../COMPAT.md)。

```mermaid
flowchart LR
    U["你的程式碼 / AI 智能體"] --> CA["create_agent(model, tools, middleware)"]
    subgraph FC["freechain 框架層"]
        CA --> LOOP
        subgraph LOOP["ReAct Agent Loop"]
            M["模型節點"] -->|"tool_calls"| T["Tool Node 執行工具"]
            T -->|"ToolMessage 回填"| M
            M -->|"無 tool_calls"| G["Goal 評審（idle 邊界）"]
            G -->|"continue"| M
        end
        MW["Middleware 雙軌<br/>before/after agent·model（節點軌）<br/>wrap model/tool（包裝軌）"] -.橫切.-> LOOP
    end
    LOOP --> FG["freegraph 運行時<br/>State/Node/Edge · checkpoint · interrupt · stream · store"]
    M --> P["Provider<br/>OpenAI-compatible · 零廠商 SDK"]
```

## 你能用它做什麼

| 你想構建… | freechain 給你… |
|---|---|
| 編碼 / 運維 Agent（調工具、跑 shell、讀寫檔案） | `create_agent` + 開放 `Tool` 契約 + Shell / Filesystem / Skills 中間件 |
| 客服 / 內部助手 Agent（敏感操作審批、隱私脫敏、長對話摘要、跨會話記憶） | `HumanInTheLoop` / `PII` / `Summarization` / `Memory` 中間件 |
| 多步自動化 / RPA（失敗重試、模型回退、調用限額、中斷續跑） | `Retry` / `Fallback` / `CallLimit` 中間件 + freegraph interrupt / checkpoint |
| 工具很多的 Agent（幾百個工具塞不进模型上下文） | `ToolSearch`（BM25 懶加載）/ `LLMToolSelector`（LLM 挑選） |
| 多智能體協作（主 Agent 委派子 Agent） | `SubAgentMiddleware`（隔離子智能體 + 異步原生路徑） |
| 從 LangChain 遷移 | 同名同簽名核心 API + `COMPAT.md` 逐符號對照 + 39 個差分場景錨定行為 |

## 30 秒看懂：一張圖

上方主圖即全部架構：**你只面對 `create_agent`**；模型與工具在 ReAct 循環裡往復，
Goal 外掛在循環想收尾時強制評審「目標真的達成了嗎」；middleware 以六類鉤子橫切
注入；底下是 freegraph 提供狀態 / 路由 / 持久化 / 中斷 / 流式；右邊是零 SDK 的
OpenAI-compatible provider 適配。

## 特性一覽（特性 – demo 證明 – 文件 一一對應）

> 每個特性三個入口：**插圖**（看形）、**離線 demo 腳本**（跑之，知其然）、
> **文件章節**（究其所以然）。一鍵全跑：`uv run python examples/features/run_all.py`
> （24/24 離線、零密鑰、零出站）。插圖由零依賴產生器
> [`docs/assets/gen_feature_svgs.py`](../assets/gen_feature_svgs.py) 產出。
> 文件章節目前為簡體中文；英文版文件規劃中。

| 插圖 | 特性 | demo 證明 | 文件 |
|---|---|---|---|
| ![訊息與歸約](../assets/features/01_messages.svg) | **訊息與歸約** | [`01_messages.py`](../../examples/features/01_messages.py) | [messages](../en/concepts/messages.md) |
| ![工具系統](../assets/features/02_tools.svg) | **工具系統** | [`02_tools.py`](../../examples/features/02_tools.py) | [tools](../en/concepts/tools.md) |
| ![模型契約](../assets/features/03_models.svg) | **模型契約** | [`03_models.py`](../../examples/features/03_models.py) | [models](../en/concepts/models.md) |
| ![結構化輸出](../assets/features/04_structured_output.svg) | **結構化輸出** | [`04_structured_output.py`](../../examples/features/04_structured_output.py) | [structured-output](../en/concepts/structured-output.md) |
| ![串流](../assets/features/05_streaming.svg) | **串流** | [`05_streaming.py`](../../examples/features/05_streaming.py) | [streaming](../en/concepts/streaming.md) |
| ![Agent 與 ReAct 循環](../assets/features/06_agents.svg) | **Agent 與 ReAct 循環** | [`06_agents.py`](../../examples/features/06_agents.py) | [agents](../en/concepts/agents.md) |
| ![Goal 強制評審](../assets/features/07_goal.svg) | **Goal 強制評審** | [`07_goal.py`](../../examples/features/07_goal.py) | [goal](../en/concepts/goal.md) |
| ![Middleware 雙軌](../assets/features/08_middleware.svg) | **Middleware 雙軌** | [`08_middleware.py`](../../examples/features/08_middleware.py) | [middleware](../en/concepts/middleware.md) |
| ![持久化 / 中斷 / Store](../assets/features/09_persistence.svg) | **持久化 / 中斷 / Store** | [`09_persistence.py`](../../examples/features/09_persistence.py) | [persistence](../en/concepts/persistence.md) |
| ![重試與回退](../assets/features/10_retry_fallback.svg) | **重試與回退** | [`10_retry_fallback.py`](../../examples/features/10_retry_fallback.py) | [harness 總覽](../en/harness/index.md) |
| ![調用限額](../assets/features/11_call_limits.svg) | **調用限額** | [`11_call_limits.py`](../../examples/features/11_call_limits.py) | [harness 總覽](../en/harness/index.md) |
| ![摘要與上下文編輯](../assets/features/12_context.svg) | **摘要與上下文編輯** | [`12_context.py`](../../examples/features/12_context.py) | [harness 總覽](../en/harness/index.md) |
| ![HITL 人工審批](../assets/features/13_hitl.svg) | **HITL 人工審批** | [`13_hitl.py`](../../examples/features/13_hitl.py) | [hitl](../en/harness/hitl.md) |
| ![PII 脫敏](../assets/features/14_pii.svg) | **PII 脫敏** | [`14_pii.py`](../../examples/features/14_pii.py) | [pii](../en/harness/pii.md) |
| ![Todo 規劃](../assets/features/15_todo.svg) | **Todo 規劃** | [`15_todo.py`](../../examples/features/15_todo.py) | [todo](../en/harness/todo.md) |
| ![工具搜尋與挑選](../assets/features/16_tool_search.svg) | **工具搜尋與挑選** | [`16_tool_search.py`](../../examples/features/16_tool_search.py) | [tool-search](../en/harness/tool-search.md) |
| ![子智能體](../assets/features/17_subagent.svg) | **子智能體** | [`17_subagent.py`](../../examples/features/17_subagent.py) | [subagent](../en/harness/subagent.md) |
| ![Skills 技能](../assets/features/18_skills.svg) | **Skills 技能** | [`18_skills.py`](../../examples/features/18_skills.py) | [skills](../en/harness/skills.md) |
| ![檔案系統與檔案搜尋](../assets/features/19_filesystem.svg) | **檔案系統與檔案搜尋** | [`19_filesystem.py`](../../examples/features/19_filesystem.py) | [filesystem](../en/harness/filesystem.md) |
| ![長期記憶](../assets/features/20_memory.svg) | **長期記憶** | [`20_memory.py`](../../examples/features/20_memory.py) | [memory](../en/harness/memory.md) |
| ![Shell 命令](../assets/features/21_shell.svg) | **Shell 命令** | [`21_shell.py`](../../examples/features/21_shell.py) | [shell](../en/harness/shell.md) |
| ![MCP 適配器](../assets/features/22_mcp.svg) | **MCP 適配器** | [`22_mcp.py`](../../examples/features/22_mcp.py) | [mcp](../en/providers/mcp.md) |
| ![OpenAI-compatible provider](../assets/features/23_providers.svg) | **OpenAI-compatible provider** | [`23_providers.py`](../../examples/features/23_providers.py) | [openai-compatible](../en/providers/openai-compatible.md) |
| ![Harness 預組裝工廠](../assets/features/24_harness_factory.svg) | **Harness 預組裝工廠** | [`24_harness_factory.py`](../../examples/features/24_harness_factory.py) | [tool-search](../en/harness/tool-search.md#pre-assembled-factory) |

## ReAct 循環與 middleware 雙軌：鉤子長在哪

```mermaid
flowchart TB
    BA["before_agent（節點軌）"] --> BM["before_model（節點軌）"]
    BM --> WM["wrap_model_call（包裝軌，註冊序外→內嵌套）"]
    WM --> MO["模型調用"]
    MO --> AM["after_model（節點軌，逆序）"]
    AM -->|"有 tool_calls"| WT["wrap_tool_call → Tool Node 派發執行"]
    WT --> BM
    AM -->|"無 tool_calls"| GO["Goal 評審"]
    GO -->|"continue"| BM
    GO -->|"done"| AA["after_agent（節點軌）"]
```

- **節點軌**（before/after agent·model）：參與圖執行順序、可串流觀測、可持久化；
  適合改狀態 / 改寫歷史（如 `Summarization`、背景 shell 結果回填）。
- **包裝軌**（wrap model/tool）：不新增圖節點，嵌套包裹單次調用；適合重試 / 回退 /
  脫敏 / 攔截審批。
- 純包裝中間件**零圖節點**開銷；節點軌按需編譯（只編譯被覆蓋的鉤子）。

## 快速上手

離線零密鑰（CI / 本地驗證用，`FakeChatModel` 回放）：

```bash
uv sync && uv run python examples/quickstart.py
```

真實模型（憑據顯式傳入，絕不讀環境變數）：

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
print(agent.invoke({"messages": [{"role": "user", "content": "北京天氣？"}]}))
```

更多可執行範例：[`examples/middleware_tour.py`](../../examples/middleware_tour.py)
（PII / todo / tool search / HITL / 摘要 / 限額 離線巡演），以及
[`examples/features/`](../../examples/features) 下 24 個特性 demo。

## 加入成本有多低

- **安裝**：Python ≥ 3.11；基礎依賴僅 `freegraph` / `pydantic` / `httpx` / `anyio`
  （零廠商 SDK、零 LangChain 依賴）。PyPI 當前為 `0.0.1` 佔位版；能力版本隨
  `0.1.1` 發布（0.1.0 已 yank），以 `pip install freechain` 直接安裝使用。
- **上手路徑**：讀一個範例（10 行）→ 換真實模型 → 按需掛中間件；不讀原始碼也能
  完成（本 README + `COMPAT.md` + 範例即全部介面）。
- **AI 智能體輔助編程友好**：介面命名與 LangChain v1 對齊、單一入口
  `create_agent`、錯誤訊息自解釋；差分測試保證與上游重疊行為一致，AI 產生的
  LangChain 風格程式碼大概率直接可用。

## 紅線（CI 門禁化）

- 依賴閉包無 `langchain*` / `langgraph*` / `langsmith*` / `deepagents`
  （依賴閉包掃描 + 隔離 venv 匯入檢查）；
- 不讀任何環境變數、不主動出站、不內建 telemetry；危險能力顯式授權
  （零出站 socket 門禁 + 源碼靜態掃描）；
- 不承載外部（LangChain 系）訊息 / 工具物件；使用者外部物件須先轉換為 freechain 類型；
- 獨立實現、不使用 LangChain 系商標 / logo / 官方文案。

## 用戶文件（docs/）

完整文件入口：**[`docs/index.md`](../en/index.md)**（Overview + 全目錄）。按你的身分選路徑：

| 你是誰 | 路徑 |
|---|---|
| 第一次聽說 freechain | [Quickstart](../en/quickstart.md)（5 分鐘離線 + 真實模型跑通） |
| 評估是否採用 | [設計理念](../en/philosophy.md) → 本 README 特性地圖 → [COMPAT.md](../../COMPAT.md) |
| 寫程式碼查能力 | 概念篇 / Harness 篇 / Provider 篇（上表直達連結）；每個特性配離線 demo：[`examples/features/run_all.py`](../../examples/features/run_all.py) |
| 要從 LangChain 遷移 | [遷移指南](../en/migration.md) |
| 要寫測試 / 排查問題 | [測試與離線驗收](../en/testing.md) |

### 倉庫其他文件

| 檔案 | 內容 |
|---|---|
| [`docs/readme/`](.) | 多語言 README（含本檔） |
| [`AGENTS.md`](../../AGENTS.md) | 憲法級開發指南（100 問已確認決策與約束） |
| [`COMPAT.md`](../../COMPAT.md) | LangChain 概念對照（SAME / STRICTER / DIFF / DEFERRED）+ 差分測試基線 |
| [`CHANGELOG.md`](../../CHANGELOG.md) | 版本變更記錄 |
| [`RELEASING.md`](../../RELEASING.md) | 發布手冊（Releases 打包 → PyPI 自動發布） |
| [`harness/weekly/`](../../harness/weekly) | 進度週報 |
| [`examples/`](../../examples) | 可執行範例（離線） |

## 路線圖

- **M1 ✅**：最小 ReAct 主幹縱向切片；
- **M2 ✅**：provider 層與結構化輸出（含 live 冒煙）；
- **M3 ✅**：中間件與 Harness 全套 + 真實環境 E2E；
- **M4 ✅**：相容、文件與發布準備——公共契約凍結（已批准）、CHANGELOG、
  0.1.1 發布完成（0.1.0 已 yank）與門禁複核；英文文件輪已完成。

**歷史說明（Q94）**：PyPI 上的 `0.0.1` 是**發行名佔位版**（name-reservation
placeholder，`import freechain` 僅返回版本號）。該能力現已具備；佔位發布記錄予以保留，
當前主分支能力以上文為準。

License: MIT

![freechain star history](../assets/star-history.svg)
