# LangChain 生态全景（pip 依赖 / 架构 / 功能特性）

> 调研问题：LangChain v1 的安装依赖、包架构、核心功能特性、provider 附属包生态，以及它对 freechain 的边界与稳定性启示。
> 调研日期：**2026-12-19**（所有版本、依赖与发布节奏均为该日快照，以 PyPI 与官方文档为准）。
> 实跑环境：全新 `uv venv`（Python 3.12.3）安装 `langchain==1.7.0`；源码取证基于该 venv 的 `site-packages`。
> 联网来源：`pypi.org/pypi/<pkg>/json`、`docs.langchain.com`（官方文档支持在 URL 后加 `.md` 直接抓取 Markdown）。

---

## 1. 摘要 TL;DR

1. **`pip install langchain` 不是「只装一个轻核心」**：在全新环境装 `langchain 1.7.0`，实际解析出 **39 个发行包、约 59 MB**，包括 `langchain-core`、`langgraph` 全家、`langsmith`、`pydantic`、`httpx`、`requests` 等。
2. **依赖链上的硬耦合**：
   - `langchain 1.7.0` 硬依赖 `langchain-core<2.0.0,>=1.9.4`、`langgraph<1.4.0,>=1.3.2`、`pydantic>=2.7.4`；
   - `langchain-core 1.9.5` 硬依赖 `langsmith<1.0.0,>=0.16.12`、`langchain-protocol>=0.0.22`、`pydantic`、`httpx`、`pyyaml` 等；
   - `langgraph` 又依赖 `langchain-core`、`langgraph-checkpoint`、`langgraph-prebuilt`、`langgraph-sdk`。
   → **只要依赖 `langchain` / `langchain-core`，依赖树里就必然出现 `langsmith` 与 `langgraph`**，这与 freechain 的零 LangChain 依赖 / 基于 freegraph 的路线直接冲突。
3. **provider 是外置附属包，不是核心的一部分**：`langchain` 提供 **19 个 extras**（18 个 provider/集成包 + `mcp`），base 安装**不装任何 provider SDK**；`init_chat_model` 只是按 provider 名**懒加载**对应包（`importlib.import_module`），未安装时抛带 `pip install` 提示的 `ImportError`。
4. **provider 包更新极快**：2026-12-19 前 90 天，`langchain-openai` 发布 22 次、`langchain-anthropic` 14 次、`langchain-aws` 13 次、`langchain-core` 30 次；前 12 个月 `langchain-core` 94 次、`langsmith` 145 次。它们还与 `langchain-core` 的最低版本、厂商 SDK 版本互相牵引。
5. **用户提到的名字要区分**：PyPI 上**不存在** `langchain-minimax`、`langchain-claude`（本次查询均为 HTTP 404）；Claude 的官方包是 `langchain-anthropic`，DeepSeek 的官方包是 `langchain-deepseek`（且它依赖 `langchain-openai`）。这不排除第三方另行发布同名/同类包。
6. **架构是分层多包**：
   - `langchain`：薄门面（44 个 `.py` / 19,181 行），聚焦 `agents` / `messages` / `tools` / `chat_models` / `embeddings` / `mcp` / `rate_limiters`；
   - `langchain-core`：庞大的基础抽象层（188 个 `.py` / 72,447 行），含 `runnables`、消息、模型、工具、prompt、output parser、documents、vectorstores、retrievers、callbacks/tracers 等；
   - `langchain-protocol`：跨包协议类型定义（2 个 `.py` / 642 行，以 TypedDict 描述 content blocks、tool calls、run events 等）；
   - `langchain-classic`：v0 遗留的 chains / retrievers / indexes / hub / 部分 embeddings；
   - `langgraph`：真正的图运行时；`langsmith`：tracing/SDK 依赖。
7. **`create_agent` 不是自研运行时**：源码实测它内部构造 `langgraph.graph.StateGraph` 并 `compile()`；实测返回值类型是 `langgraph.graph.state.CompiledStateGraph`，图节点为 `__start__ / model / tools / __end__`。这与 freegraph/freechain 的分工（Runtime vs Framework）完全同构。
8. **功能面以「Agent = Model + Harness」为中心**：
   - 模型：统一 `BaseChatModel` / `init_chat_model`，支持 invoke/stream/batch、tool calling、structured output、多模态、reasoning、token usage、rate limiting、configurable models 等；
   - 工具：`@tool`、`BaseTool`、参数 schema、状态/上下文/Store/流写入器注入、工具返回值类型、错误处理、动态选择、MCP、server-side tools 等；
   - 消息：System/Human/AI/Tool 消息、标准 `content_blocks`、多模态块、工具调用块、usage metadata、序列化与裁剪等；
   - Agent：`create_agent` + 中间件（before/after/wrap 模型与工具调用等钩子）+ 结构化输出 + checkpointer/Store/context + HITL + 内置中间件（摘要压缩、PII、限流、重试、回退、工具检索等）。
9. **默认静默、但底层带 LangSmith 代码**：清空 `LANGSMITH_*` / `LANGCHAIN_*` 并用 socket guard 阻断外网后，fake 模型 + 真实 `create_agent` 仍可完成 `invoke`（`blocked: []`）；但 `import langchain` 后再构建 agent，`sys.modules` 中加载了 **242 个 `langsmith` 模块**。此外源码存在 `LANGSMITH_GATEWAY_*`、`LANGCHAIN_TRACING*` 等环境变量读取路径。
10. **对 freechain 的直接结论**：
    - freechain 不能复用 `langchain` / `langchain-core` 的任何包，否则红线（无 `langsmith` / `langchain*` / `langgraph*`）必破；
    - **核心只定义稳定的 provider 契约与注册/解析机制，不复刻、不内置、不跟随 provider 附属包矩阵**；
    - `create_agent` 等价能力应构建在 **freegraph** 的 `StateGraph` 与契约之上，而不是再造一套运行时；
    - 是否需要 `pydantic`、是否做 embeddings / legacy classic / middleware 全家桶，应由发起者按 freechain 立项范围拍板（见 §7/§8）。

---

## 2. 调研方法与证据

### 2.1 实跑取证清单

| # | 实验 | 方法 | 关键结果 |
|---|---|---|---|
| E1 | base 安装闭包 | `uv venv` + `uv pip install langchain==1.7.0` | **39 个发行包、约 59 MB**；实际解析版本：`langchain 1.7.0`、`langchain-core 1.9.5`、`langgraph 1.3.4`、`langsmith 0.17.0`、`langchain-protocol 0.0.22`、`pydantic 2.14.4` |
| E2 | 元数据 `Requires-Dist` | `importlib.metadata` 读取 | 确认 `langchain` / `langchain-core` / `langgraph` / `langsmith` 的直接依赖（见 §3） |
| E3 | PyPI 元数据与版本节奏 | `https://pypi.org/pypi/<pkg>/json`，统计各版本上传时间 | 获取最新版本、Python 要求、许可证、12 个月 / 90 天发布次数与中位发布间隔（见 §6） |
| E4 | 源码规模与模块地图 | 统计 venv 内 `*.py` 文件数与行数 | `langchain` 44 文件 / 19,181 行；`langchain-core` 188 / 72,447；`langgraph` 104 / 41,032；`langsmith` 552 / 127,882；`langchain-protocol` 2 / 642 |
| E5 | 源码行为检查 | 阅读 `create_agent` / `init_chat_model` / middleware / gateway 源码 | `create_agent` 在 `langchain/agents/factory.py:1258` 构造 `StateGraph`；`_BUILTIN_PROVIDERS` 有 30 个 provider key（`base.py:55`）；`init_chat_model` 懒加载 |
| E6 | 隔离运行探针（fake 模型） | 清空 `LANGSMITH_*` / `LANGCHAIN_*` / `LANGGRAPH_*`，socket guard 阻断非本地连接；fake `BaseChatModel` + `@tool` + `create_agent` | `agent` 类型为 `langgraph.graph.state.CompiledStateGraph`；图节点 `['__start__','model','tools','__end__']`；`invoke` 成功；`blocked: []`；**加载 242 个 `langsmith` 模块** |
| E7 | 缺失 provider 行为 | 在 base venv 调 `init_chat_model('gpt-4o-mini', model_provider='openai')` | `ImportError: Initializing ChatOpenAI requires the langchain-openai package. Please install it with \`pip install langchain-openai\`` |
| E8 | provider 包查询 | 逐一查询 PyPI JSON | `langchain-openai 1.8.11` / `langchain-anthropic 1.9.1` / `langchain-google-genai 4.6.0` / `langchain-deepseek 1.2.1` / `langchain-aws 1.10.4` 等；`langchain-minimax`、`langchain-claude` 返回 404 |

### 2.2 来源清单

| # | 来源 | 类型 |
|---|---|---|
| S1 | PyPI JSON API（`langchain`、`langchain-core`、`langchain-classic`、`langchain-protocol`、`langgraph`、`langsmith` 及各 provider 包） | 官方元数据一手 |
| S2 | `/tmp/opencode/lcvenv`（全新安装的 `langchain 1.7.0` 环境）`site-packages` 源码与 `dist-info/METADATA` | 源码/元数据一手 |
| S3 | 官方文档：`docs.langchain.com/oss/python/langchain/overview.md` | 官方文档（2026-12-19 抓取） |
| S4 | 官方文档：`docs.langchain.com/oss/python/langchain/component-architecture.md` | 同上 |
| S5 | 官方文档：`docs.langchain.com/oss/python/migrate/langchain-v1.md` | 同上 |
| S6 | 官方文档：`docs.langchain.com/oss/python/releases/langchain-v1.md` | 同上 |
| S7 | 官方文档：`docs.langchain.com/oss/python/langchain/middleware/overview.md` 与 `middleware/built-in.md` | 同上 |
| S8 | 官方文档：`docs.langchain.com/oss/python/langchain/models.md` / `tools.md` / `messages.md` / `short-term-memory.md` / `structured-output.md` / `mcp.md` | 同上 |
| S9 | 官方文档：`docs.langchain.com/oss/python/integrations/providers/overview.md` | 同上 |

### 2.3 限制

- 只实际安装了 `langchain` 基础包，**没有安装/逐个运行 provider 包**；provider 的依赖、版本与发布节奏来自 PyPI 元数据，功能描述来自官方文档，未对其运行期行为逐个实测。
- 未调用真实模型（无真实 API key）；E6 使用 fake 模型验证架构与默认无外呼。
- 文档可能略领先于已发布 wheel：例如 `middleware/built-in.md` 提到 filesystem / subagent / rubric 等中间件，但 `langchain 1.7.0` wheel 的 `langchain/agents/middleware/__init__.py` 未导出这三个类（它们可能与 Deep Agents 或后续版本相关）；本报告以已安装 wheel 的源码/导出为准，文档作为功能背景。
- 版本节奏统计包含预发布版本（如 dev / a / rc），用于说明「更新频率量级」，不是精确的稳定版发布 SLA。

---

## 3. `pip install langchain` 的依赖全景

### 3.1 基础安装实际装了什么（E1/E2）

`langchain 1.7.0` 的元数据：

```text
Requires-Python: >=3.11.0,<4.0.0
License: MIT
Requires-Dist:
  langchain-core<2.0.0,>=1.9.4
  langgraph<1.4.0,>=1.3.2
  pydantic>=2.7.4
```

核心依赖链（版本区间来自各包元数据；括号内为 E1 实际解析到的版本）：

```text
langchain 1.7.0
├─ langchain-core 1.9.5
│  ├─ langchain-protocol >=0.0.22（0.0.22）
│  ├─ langsmith <1.0.0,>=0.16.12（0.17.0；PyPI 最新 0.18.0）
│  ├─ pydantic <3.0.0,>=2.7.4（2.14.4）
│  ├─ httpx >=0.23.0
│  ├─ jsonpatch / jsonpointer / pyyaml / tenacity / packaging
│  ├─ typing-extensions / uuid-utils / certifi
│  └─ （langsmith 自身又带 anyio / httpx2 / requests / requests-toolbelt /
│      sniffio / websockets / xxhash / zstandard / distro / meteorjson ...）
├─ langgraph 1.3.2+（1.3.4；PyPI 最新 1.3.5）
│  ├─ langchain-core<2,>=1.4.7
│  ├─ langgraph-checkpoint<5,>=4.4.1（4.4.1）
│  ├─ langgraph-prebuilt<1.2,>=1.1.3（1.1.3）
│  ├─ langgraph-sdk<0.5,>=0.4.16（0.4.17）
│  └─ pydantic / xxhash
└─ pydantic>=2.7.4
```

补充事实：

- `langgraph-checkpoint 4.4.1` 依赖 `langchain-core>=0.2.38` + `ormsgpack>=1.12.0`；
- `langgraph-sdk 0.4.17` 依赖 `httpx`、`langchain-core`、`langchain-protocol`、`meteorjson`、`websockets`；
- **`langsmith` 本身已不再依赖 `langchain-core`**（`0.17.0` / `0.18.0` 的 `Requires-Dist` 只有 anyio / distro / httpx2 / meteorjson / packaging / pydantic / requests / requests-toolbelt / sniffio / typing-extensions / uuid-utils / websockets / xxhash / zstandard 等），但它仍是 `langchain-core` 的**硬依赖**；
- 基础安装没有任何 provider SDK（没有 `openai` / `anthropic` / `google-genai` 等），但已经有 `langgraph` 与 `langsmith` 的完整运行时代码；
- `langchain-protocol 0.0.22` 是独立小包（2 个源码文件、642 行、`Requires-Python >=3.10`），核心是 `protocol.py` 里的跨包 TypedDict 协议（ContentBlock / ToolCall / ToolCallChunk / ServerTool* / RunStart / state/checkpoint 相关请求等）。

### 3.2 extras：provider 不在基础安装里

`langchain 1.7.0` 的 `Provides-Extra` 共 **19 个**：

| extra | 拉入的包 / 额外依赖 | 说明 |
|---|---|---|
| `openai` | `langchain-openai` | 官方 OpenAI/Azure OpenAI 适配器 |
| `anthropic` | `langchain-anthropic` | Claude（Anthropic）适配器 |
| `google-genai` | `langchain-google-genai` | Gemini / Google GenAI |
| `google-vertexai` | `langchain-google-vertexai` | Google Vertex AI |
| `aws` | `langchain-aws` | Bedrock / AWS |
| `azure-ai` | `langchain-azure-ai` | Azure AI |
| `deepseek` | `langchain-deepseek` | DeepSeek 官方包 |
| `ollama` | `langchain-ollama` | 本地 Ollama |
| `groq` | `langchain-groq` | Groq |
| `mistralai` | `langchain-mistralai` | Mistral |
| `xai` | `langchain-xai` | xAI |
| `fireworks` / `together` / `perplexity` / `huggingface` / `baseten` / `meta` | 对应 `langchain-*` 包 | 其他官方 provider extras |
| `community` | `langchain-community` | 社区集成大包（依赖 `langchain-classic` 与 `langsmith` 等） |
| `mcp` | `fastmcp>=4.0.11` | MCP 适配（`langchain.mcp`，beta） |

实际 provider 包的依赖示例（PyPI 元数据，2026-12-19）：

| 包 | 最新版本 / 日期 | 非 extra 直接依赖（摘录） |
|---|---|---|
| `langchain-openai` | `1.8.11` / 2026-12-17 | `openai>=2.45.0`、`tiktoken>=0.7.0`、`langchain-core<2,>=1.9.4`、`certifi` |
| `langchain-anthropic` | `1.9.1` / 2026-12-11 | `anthropic>=0.120.0`、`langchain-core<2,>=1.9.4`、`pydantic` |
| `langchain-google-genai` | `4.6.0` / 2026-12-08 | `google-genai>=3.7.0`、`filetype>=1.2.0`、`langchain-core<2,>=1.9.2`、`pydantic` |
| `langchain-google-vertexai` | `3.3.0` / 2026-11-13 | `google-cloud-aiplatform>=1.97.0`、`bottleneck`、`numexpr`、`httpx`、`langchain-core<2,>=1.8.0` 等 |
| `langchain-aws` | `1.10.4` / 2026-12-16 | `boto3>=1.44.4`、`numpy>=1.0.0`、`pydantic>=2.10.6`、`langchain-core>=1.9.1` |
| `langchain-deepseek` | `1.2.1` / 2026-11-18 | `langchain-core<2,>=1.8.2`、`langchain-openai<2,>=1.8.2` |
| `langchain-ollama` | `1.2.0` / 2026-11-23 | `ollama>=0.6.3`、`langchain-core<2,>=1.4.7` |
| `langchain-groq` | `1.2.1` / 2026-11-18 | `groq>=0.30.0`、`langchain-core<2,>=1.8.2` |
| `langchain-mistralai` | `1.2.1` / 2026-12-11 | `httpx`、`httpx-sse`、`langchain-core<2,>=1.9.4`、`tokenizers>=0.15.1`、`pydantic` |
| `langchain-xai` | `1.4.1` / 2026-11-18 | `aiohttp`、`langchain-core<2,>=1.8.2`、`langchain-openai<2,>=1.8.2`、`requests` |
| `langchain-community` | `0.4.2` / 2026-05-22 | `langchain-classic>=1.0.7`、`langchain-core<2,>=1.4.0`、`langsmith<1,>=0.1.125`、`aiohttp`、`numpy` 等 |

**名称核实（E8）**：

- `langchain-minimax`：PyPI JSON 返回 **HTTP 404**（本次未找到该发行名）；
- `langchain-claude`：PyPI JSON 返回 **HTTP 404**；
- Claude 的官方路径是 `langchain-anthropic`；DeepSeek 的官方路径是 `langchain-deepseek`；
- 这仅说明上述两个名字在 PyPI 上当前不存在，不代表社区没有其他命名或私有适配器。

### 3.3 `init_chat_model` 的 provider 发现机制

源码位置：`langchain/chat_models/base.py:55-101`（`_BUILTIN_PROVIDERS`，30 个 key），`:196-640`（`init_chat_model` 重载与实现）。

- 映射形式：`provider -> (module_path, class_name, creator_func)`；
- 支持模型字符串前缀（如 `openai:gpt-...`）解析 provider，也支持 `model_provider=` 显式指定；
- 真正实例化时才 `importlib.import_module(module)`；
- 内置 30 个 provider key 覆盖 openai / anthropic / google_genai / google_vertexai / deepseek / ollama / groq / xai / aws / mistralai / cohere / ibm / nvidia / openrouter / together / perplexity / litellm / upstage / huggingface / meta / baseten / fireworks / azure_* / bedrock* / langsmith 等；**部分 key 对应的包并不在 `langchain` 的 extras 列表里**（如 `cohere`、`ibm`、`litellm`、`nvidia`、`openrouter`、`upstage`），说明「注册表」与「extras 推荐安装集合」不是同一份清单；
- `langsmith` provider 使用 `langchain_openai.ChatOpenAI` 并走 LangChain Gateway：`langchain/chat_models/base.py:24-35` 定义了 `LANGSMITH_GATEWAY_DEFAULT_BASE = "https://gateway.smith.langchain.com/v1"` 与 `LANGSMITH_GATEWAY_API_KEY` / `LANGSMITH_API_KEY`；`langchain_core/utils/_gateway.py:38-41,220,313,318` 会读取 `LANGSMITH_GATEWAY*` 环境变量；
- E7 实测：base 环境调用 `init_chat_model(..., model_provider='openai')` 抛 `ImportError`，提示安装 `langchain-openai`；**不会自动安装，也不会自动联网**。

---

## 4. 架构全景

### 4.1 包分层

| 层 / 包 | 本报告版本 | 定位 | 源码规模（E4） | 主要内容 |
|---|---|---|---|---|
| `langchain` | `1.7.0` | Framework 门面 / agent harness | 44 文件 / 19,181 行 | `agents`（`create_agent`、`AgentState`、middleware、structured output、subagent transformer）、`chat_models`、`embeddings`、`messages`、`tools`、`mcp`、`rate_limiters` |
| `langchain-core` | `1.9.5` | 基础抽象与接口 | 188 文件 / 72,447 行 | `runnables`、`language_models`、`messages`（含 content blocks）、`tools`、`prompts`、`output_parsers`、`documents`、`vectorstores`、`retrievers`、`embeddings`、`callbacks`/`tracers`、`caches`、`load`、`indexing`、安全策略等 |
| `langchain-protocol` | `0.0.22` | 跨包协议类型 | 2 文件 / 642 行 | TypedDict 协议：`ContentBlock`、`ToolCall`、`ToolCallChunk`、`ServerTool*`、`RunStart`、状态/checkpoint 事件等 |
| `langchain-classic` | `1.1.0` | v0 遗留功能的容器 | — | legacy chains、retrievers、indexing、hub、部分 embeddings / output parsers / community re-exports |
| `langgraph` | `1.3.5`（安装解析 1.3.4） | 图运行时（Runtime） | 104 文件 / 41,032 行 | `StateGraph`、checkpoint、store、运行循环、流式、HITL 等；被 `langchain` 硬依赖 |
| `langsmith` | `0.18.0`（安装解析 0.17.0） | tracing / SaaS SDK | 552 文件 / 127,882 行 | `traceable`、tracing context、run tree、HTTP SDK；被 `langchain-core` 硬依赖 |
| provider 包（`langchain-*`） | 各自独立版本 | 厂商适配器 | 未安装 | 继承 `langchain-core` 的 `BaseChatModel` 等接口，桥接厂商 SDK；版本与核心解耦 |

> 说明：源码行数统计为 venv 内 `site-packages` 的 `.py` 文件行数（含注释/空行），用于展示体量级，不是精确代码复杂度指标。

### 4.2 v1 命名空间收缩（官方迁移指南 S5）

| 模块 | v1 后的归属 | 说明 |
|---|---|---|
| `langchain.agents` | `langchain` 主包 | `create_agent`、`AgentState`、middleware、structured output |
| `langchain.messages` | 从 `langchain-core` 重导出 | 消息类型、content blocks、`trim_messages` |
| `langchain.tools` | 从 `langchain-core` 重导出 + 注入辅助 | `@tool`、`BaseTool`、`ToolRuntime` 等 |
| `langchain.chat_models` | `langchain` 主包 | `init_chat_model`、`BaseChatModel` |
| `langchain.embeddings` | `langchain` 主包 | `init_embeddings`、`Embeddings` |
| chains / retrievers / indexes / hub / 旧 embeddings / community re-exports | **迁移到 `langchain-classic`** | 不再属于 v1 主包核心 |

官方迁移指南同时列出的 v1 关键变化：`create_react_agent` → `create_agent`（`prompt=` → `system_prompt=`）；hooks 改为 middleware；结构化输出使用 `ToolStrategy` / `ProviderStrategy`；流式节点名 `agent` → `model`；运行时静态上下文改用 `context=` / `context_schema=`；推荐 `message.content_blocks` 作为 provider 无关内容视图。

### 4.3 `create_agent` 的内部结构（源码 + 实跑）

签名（`langchain/agents/factory.py:838-925`，精简）：

```python
def create_agent(
    model: str | BaseChatModel,
    tools: Sequence[BaseTool | Callable | dict] | None = None,
    *,
    system_prompt: str | SystemMessage | None = None,
    middleware: Sequence[AgentMiddleware] = (),
    response_format: ResponseFormat | type | dict | None = None,
    state_schema: type[AgentState] | None = None,
    context_schema: type[ContextT] | None = None,
    checkpointer: Checkpointer | None = None,
    store: BaseStore | None = None,
    interrupt_before: list[str] | None = None,
    interrupt_after: list[str] | None = None,
    debug: bool = False,
    name: str | None = None,
    cache: BaseCache | None = None,
    transformers: Sequence[TransformerFactory] | None = None,
) -> CompiledStateGraph[...]:
```

内部机制：

1. `langchain/agents/factory.py:1258` 创建 `StateGraph(state_schema=resolved_state_schema, input_schema=..., output_schema=..., context_schema=context_schema)`；
2. 节点图中实测（E6）为 `__start__` → `model` → `__end__`，以及 `model` ↔ `tools` 循环；
3. **middleware 不是独立运行时**：官方文档明确说 hooks 运行在 `create_agent` 返回的编译图内（S7）；middleware 的 `state_schema` 合并进图状态，钩子围绕 model / tool 节点注入；
4. 返回值是 `CompiledStateGraph`（E6 实测 `type(agent).__module__ == 'langgraph.graph.state'`），因此可以像普通 LangGraph 子图/节点一样继续嵌进更大的 `StateGraph`；
5. `response_format` 的两种策略（`ProviderStrategy` / `ToolStrategy`）在 `_handle_model_output` 中处理，失败有结构化输出错误类型与重试策略；
6. `HumanInTheLoopMiddleware`、`SummarizationMiddleware` 等通过图状态、`interrupt`、checkpointer 实现 HITL 与持久化。

### 4.4 中间件体系（Middleware）

基类：`AgentMiddleware`（`langchain/agents/middleware/types.py`），钩子（官方 S6/S7）：

| 钩子 | 运行时机 | 典型用途 |
|---|---|---|
| `before_agent` | agent 开始前 | 加载记忆、校验输入 |
| `before_model` | 每次模型调用前 | 更新 prompt、裁剪消息 |
| `wrap_model_call` | 模型调用前后包裹 | 改请求/响应、换模型、换工具 |
| `wrap_tool_call` | 工具调用前后包裹 | 改工具执行、错误捕获、审批 |
| `after_model` | 每次模型响应后 | 校验输出、护栏 |
| `after_agent` | agent 完成后 | 保存结果、清理 |

`langchain 1.7.0` wheel 中导出的内置中间件（`langchain/agents/middleware/__init__.py` 实测）：

- 可靠性与调用控制：`ModelRetryMiddleware`、`ModelFallbackMiddleware`、`ModelRefusalMiddleware`、`ModelCallLimitMiddleware`、`ToolCallLimitMiddleware`、`ToolRetryMiddleware`、`ToolErrorMiddleware`；
- 上下文与工具治理：`SummarizationMiddleware`、`ContextEditingMiddleware`、`ToolSelection` 相关（`LLMToolSelectorMiddleware`）、`ToolSearchMiddleware`（含 BM25 / Embedding 检索器）、`ProviderToolSearchMiddleware`、`TodoListMiddleware`；
- 安全与人工介入：`PIIMiddleware`、`HumanInTheLoopMiddleware`；
- 执行/模型路由：`ShellToolMiddleware`（含 Host / Docker / CodexSandbox 执行策略）、`AutoModeMiddleware`、`ModelRouterMiddleware`、`LLMToolEmulator`、`FilesystemFileSearchMiddleware`；
- 钩子装饰器/工具：`before_agent`、`before_model`、`after_model`、`after_agent`、`wrap_model_call`、`wrap_tool_call`、`dynamic_prompt`、`hook_config`、`omit_payload`、`configure_trace_policy`。

> 官方 `middleware/built-in.md` 还介绍了 filesystem / subagent / rubric grading 等中间件，但本次安装的 `langchain 1.7.0` wheel 未导出这些类；它们更可能属于 Deep Agents 层或尚未进入该 wheel 的版本。freechain 不应把文档中所有中间件都视为 v1 核心必须项。

---

## 5. 功能特性矩阵

### 5.1 模型（Models / Chat Models）

| 能力 | 说明 | 来源 |
|---|---|---|
| 统一初始化 | `init_chat_model` 支持模型字符串/Provider 参数；`model` 也可直接传 `BaseChatModel` 实例 | S2/S3 |
| 调用方式 | `invoke` / `stream` / `batch`（及异步版本） | S3/S8 |
| 工具调用 | 模型可绑定工具、生成 `tool_calls`；消息中携带 `ToolCall` / `ToolCallChunk` | S8 |
| 结构化输出 | `response_format=` + `ProviderStrategy` / `ToolStrategy`；支持 schema 校验、错误处理、拒绝（refusal） | S8 |
| 多模态 | 文本 / 图片 / 音频 / 视频 / 文件 content blocks | S8 |
| 推理与缓存 | reasoning content blocks、prompt caching、server-side tool use、log probabilities、token usage | S8 |
| 模型属性与配置 | model profiles（上下文窗口/多模态/工具能力等）、configurable models、dynamic model selection | S8 |
| 连接与稳定性 | base URL / proxy 设置、模型异常族、rate limiting、本地模型支持 | S8/S2 |
| 可观测 | token usage、finish reason、streaming chunks、callbacks/tracers | S2/S8 |

### 5.2 消息与内容块（Messages）

- 基础角色消息：`SystemMessage`、`HumanMessage`、`AIMessage`（及 chunk）、`ToolMessage`、`ChatMessage`、`FunctionMessage`、`RemoveMessage` 等（`langchain_core/messages` 导出实测）；
- 标准内容块：`TextContentBlock`、`ReasoningContentBlock`、`ImageContentBlock`、`VideoContentBlock`、`AudioContentBlock`、`FileContentBlock`、`ToolCall`、`ToolCallChunk`、`ServerToolCall*`、`ToolMessage` 结果块、`RefusalContentBlock`、`InvalidToolCall`、`Citation`/`Annotation` 等；
- 元数据：message id、usage metadata（输入/输出/总 token 及细节）、finish reason、response metadata、provider/model 信息等；
- 工具调用：`tool_calls`、`tool_call_chunks`、`invalid_tool_calls`；
- 工具函数：`convert_to_messages`、`message_to_dict` / `messages_from_dict`、`filter_messages`、`merge_message_runs`、`trim_messages`、`convert_to_openai_messages` 等；
- 通知机制：`NotificationMetadata` / `add_notification_metadata`（`langchain_core.messages.notification`）；
- 消息既可由 model 返回，也可由用户以 dict 形式传入 agent（`{"role": "...", "content": "..."}`）。

### 5.3 工具（Tools）

- `@tool`（`langchain_core/tools/convert.py`）、`BaseTool`、`StructuredTool`、`Tool`、`BaseToolkit`、`ToolException`；
- 参数 schema 可由函数签名/类型注解或 Pydantic/结构化 schema 生成；支持自定义 `name` / `description`；
- **保留参数注入**（`InjectedToolArg` / `InjectedToolCallId`）：工具可访问 agent 状态（short-term memory）、`ToolRuntime`（context / execution info / store / stream writer / config）、以及 `InjectedState` / `InjectedStore` 等；
- 返回值：字符串、对象、多模态内容、`Command`（更新状态/控制流）、`return_direct`（直接返回不继续调用模型）；
- 错误处理：工具异常、工具错误中间件、重试、限流；
- 动态工具选择：`LLMToolSelectorMiddleware`、按状态过滤工具、工具搜索（BM25 / Embedding / provider tool search）；
- 工具来源：普通 Python 函数/wrapper、预置工具、**MCP 服务器工具**（`MCPAdapter`）、server-side tools（provider 托管工具）。

### 5.4 Agent 与编排

| 能力 | 内容 |
|---|---|
| 最小 agent | `create_agent(model, tools, system_prompt=...)` → 模型节点 + 工具节点循环 |
| Agent 状态 | `AgentState`（`langchain.agents.AgentState`），可传自定义 `state_schema`（TypedDict）；middleware 可追加状态字段 |
| 中间件 | 6 类 hooks + 装饰器 + 20 个左右内置中间件（§4.4） |
| 结构化输出 | `ProviderStrategy`（provider 原生结构化输出） / `ToolStrategy`（通过工具调用 schema）；支持重试与拒绝处理 |
| 短期记忆 | 传 `checkpointer`（如 `InMemorySaver` 或其他 LangGraph checkpointer），按 thread 保存/恢复图状态；支持裁剪/删除/摘要消息，工具和 prompt 可读取/写入状态 |
| 长期记忆 | 通过 `store`（LangGraph Store）跨 thread 存取；工具内可注入 `ToolRuntime.store` / `InjectedStore` |
| 运行时上下文 | `context_schema` + `invoke(..., context=...)`，替代旧的 `config["configurable"]` 写法 |
| 人机协同 | `HumanInTheLoopMiddleware(interrupt_on=...)` + LangGraph `interrupt` / `resume` + checkpointer |
| 流式 | 继承自 LangGraph：`stream` / `astream`；模型消息支持 `content_blocks` 流式块 |
| 运行配置 | `checkpointer`、`store`、`interrupt_before`、`interrupt_after`、`debug`、`name`、`cache`、`transformers` |
| 组合 | 返回 `CompiledStateGraph`，可作为子图节点嵌入更大的 StateGraph（官方文档明确支持） |

### 5.5 记忆、MCP 与其他

- **短期记忆**：single thread/conversation；官方模式包括 trim messages、delete messages、summarize messages；状态存储在 checkpointer；
- **长期记忆**：跨 conversation/thread 的 Store（LangGraph Store 集成）；
- **MCP**：`langchain.mcp.MCPAdapter`（beta，需 `langchain[mcp]>=1.4.0`，基于 FastMCP）；支持 in-process、stdio 子进程、streamable HTTP；导入会触发一次 `LangChainBetaWarning`；
- **Embeddings**：`langchain.embeddings.init_embeddings` 与 `Embeddings` 接口；传统 embeddings 模块/`CacheBackedEmbeddings` 迁至 `langchain-classic`；
- **旧版能力**：chains、retrievers、indexing、hub 等迁至 `langchain-classic`，不属于 v1 核心；
- **Prompt / Output parser / Runnable**：仍存在于 `langchain-core`（`prompts`、`output_parsers`、`runnables`），但 v1 agent 的结构化输出推荐 `ToolStrategy`/`ProviderStrategy`，不再推荐旧 prompted output parser 形态；
- **可观测**：`langchain_core.callbacks` / `tracers`；默认不启用 LangSmith tracing（未设置 `LANGCHAIN_TRACING` / `LANGSMITH_TRACING` 等时）；支持通过 callbacks 或外部集成接入观测。

### 5.6 默认行为与 LangSmith / 网络痕迹（E6 + 源码）

- **包层面**：base 安装包含 `langsmith`（见 §3.1）；
- **import 层面**：仅 `import langchain` 后加载 2 个 `langsmith` 模块；但通过 `langchain.agents` 构建 agent 后，`sys.modules` 中 `langsmith*` 模块数达到 **242**（E6）；
- **运行期默认静默**：清空 `LANGSMITH_*` / `LANGCHAIN_*` / `LANGGRAPH_*` 并阻断非本地 socket 后，fake 模型 + `create_agent` 的 `invoke` 成功，`blocked: []`；
- **存在环境变量路径**：`langchain/chat_models/base.py:24-35` 与 `langchain_core/utils/_gateway.py:38-41,220,313,318` 会读 `LANGSMITH_GATEWAY` / `LANGSMITH_GATEWAY_API_KEY` / `LANGSMITH_API_KEY`；`langchain_core/callbacks/manager.py:2479` 会检查 `LANGCHAIN_TRACING`；`langchain_core/_security` 中也有 `LANGCHAIN_ENV`。因此「无 env 时静默」不等于「代码不读环境变量」——这对 freechain 的红线（自身不读任何环境变量）是必须规避的实现特征。

---

## 6. Provider 附属包生态与稳定性

### 6.1 官方定位与规模

- 官方文档（S9）称 LangChain 生态有 **1000+ integrations**，涵盖 chat models、embedding models、tools/toolkits、document loaders、vector stores、middleware、checkpointers、sandboxes 等；许多 provider 有独立的 `langchain-<provider>` 包，实现 LangChain 的标准接口；
- 但 `langchain` 主包自身只把 **19 个 extras** 写入 `Requires-Dist`（18 provider/集成 + `mcp`）；其余大量集成由独立包提供，版本、维护方、依赖质量各不相同；
- `langchain` 内的 `_BUILTIN_PROVIDERS` 有 30 个 key，但它只是「名字 → 模块/类」的懒加载映射，**不是内置实现**，并且与 extras 清单不完全重合（例如 cohere / ibm / litellm / nvidia / openrouter / upstage 不在 extras 中）。

### 6.2 发布节奏实测（PyPI，截至 2026-12-19）

| 包 | 最新版本 | 最近发布 | 12 个月发布数* | 90 天发布数* | 中位发布间隔（天）* |
|---|---:|---|---:|---:|---:|
| `langchain` | `1.7.0` | 2026-12-15 | 65 | 16 | 1.1 |
| `langchain-core` | `1.9.5` | 2026-12-14 | 94 | 30 | 2.1 |
| `langgraph` | `1.3.5` | 2026-12-18 | 58 | 20 | 1.9 |
| `langsmith` | `0.18.0` | 2026-12-17 | 145 | 36 | 1.2 |
| `langchain-openai` | `1.8.11` | 2026-12-17 | 52 | 22 | 4.8 |
| `langchain-anthropic` | `1.9.1` | 2026-12-11 | 40 | 14 | 6.9 |
| `langchain-google-genai` | `4.6.0` | 2026-12-08 | 28 | 9 | 8.8 |
| `langchain-aws` | `1.10.4` | 2026-12-16 | 46 | 13 | 8.2 |
| `langchain-deepseek` | `1.2.1` | 2026-11-18 | 4 | 3 | 27.0 |
| `langchain-ollama` | `1.2.0` | 2026-11-23 | 2 | 1 | 16.6 |
| `langchain-groq` | `1.2.1` | 2026-11-18 | 4 | 2 | 20.0 |
| `langchain-mistralai` | `1.2.1` | 2026-12-11 | 7 | 2 | 15.6 |

\* 统计包含预发布/dev 版本，仅用于表达量级；不含未上传文件的空 release。

### 6.3 为什么 provider 附属包不适合进入 freechain 核心

1. **更新频率与核心不同步**：核心包本身已是周级甚至日级发布；provider 包还要跟随厂商 SDK（OpenAI、Anthropic、Google、AWS 等）发版，版本约束又反过来要求较新的 `langchain-core` 下限（如 `langchain-openai 1.8.11` 要求 `langchain-core>=1.9.4`）。
2. **依赖闭包膨胀且不可控**：每个 provider 引入自己的 SDK 与传递依赖（`boto3`/`numpy`/`google-cloud-aiplatform`/`tiktoken`/`tokenizers` 等），体量、许可证、平台 wheel、网络行为、环境变量读取方式都不同。
3. **凭据与环境变量行为不统一**：不同 provider SDK / 适配器可能隐式读取厂商 API key 环境变量，或支持代理/网关/自定义 base URL；若内置进核心，很难维持 freechain 的「核心不读环境变量、不主动出站」红线。
4. **安全与维护面**：厂商 API 变更、弃用与兼容层由各包维护；核心若内置 provider 矩阵会被拖入持续兼容工作。
5. **freechain 的定位是替代 Framework 内核，而不是替代整个集成市场**：provider 是「用户显式选择的可插拔适配器」，不应绑定到 freechain 的版本节奏。

### 6.4 建议的 provider 边界（与 `AGENTS.md` §3.1 草案一致）

- **核心只定义稳定契约**：`BaseChatModel` / 消息转换 / `invoke`/`stream`/`bind_tools` 等能力接口、错误族、结构化输出/工具调用约定、凭据显式传入方式；
- **注册/解析机制**：`init_chat_model` 等价物只做「模型标识 → 已注册工厂」的分发；不内置厂商 SDK，不自动探测/安装 provider 包；未注册/未安装时给出清晰错误；
- **适配器外置**：独立仓库/独立发行包或用户代码实现 freechain provider 契约，直接基于厂商官方 SDK，**不得依赖 LangChain 系包**；
- **核心依赖不含 provider SDK**：是否提供极薄参考适配器作为 optional extra（默认关闭、独立版本化）由发起者另行裁定；即使提供，也不得让核心静态 import 厂商 SDK。

---

## 7. 对 freechain 的启示与建议

1. **不要复用 LangChain 的任何发行包作为依赖**
   - `langchain` → `langchain-core` → `langsmith` 是硬链；`langchain` → `langgraph` 也是硬依赖。依赖其中任何一个都会违反 freechain 的依赖红线；
   - freechain 的基础 `dependencies` 应保持仅依赖 `freegraph`（以及经发起者批准的极少数必要依赖），不要复制 LangChain 的 39 包基础闭包。

2. **分层可以参考 LangChain v1，但要用 freegraph 替换 Runtime**
   - LangChain 的 `create_agent` 本质是「用 LangGraph 的 StateGraph 搭 tool-calling loop + middleware」；freechain 的 agent 装配层应返回/使用 freegraph 的 `StateGraph`/编译图，而不是依赖 `langgraph`；
   - 可参考 v1 命名空间：`freechain.agents`、`freechain.chat_models`、`freechain.messages`、`freechain.tools`（embeddings / rate_limiters / mcp 是否进入 v1 需发起者裁定）；
   - 不复活 legacy chains / retrievers / indexes / hub；如未来需要，放独立 classic/扩展包或用户代码。

3. **消息与内容块是 freechain 的核心契约之一**
   - LangChain v1 的 `content_blocks`（text/reasoning/image/audio/video/file/tool call/server tool call 等）是 provider 无关的标准承载；
   - freechain 的 `freechain.messages` 需要实现消息类型与 `add_messages` 等价归约器，并考虑如何与 freegraph 的鸭子类型 `tool_calls` 结构对接（Q8 职责 1/4/6）；
   - 是否采用 `pydantic` 作为消息/工具 schema 的底层校验（LangChain 深度使用 pydantic）是未决项：若引入，需走依赖白名单与许可证审查；若不用，则需评估 TypedDict/数据类校验能力与上游行为等价成本。

4. **`init_chat_model` 等价物应做机制、不做矩阵**
   - 参考 `_BUILTIN_PROVIDERS` 的「注册表 + 懒加载」思想，但 freechain 不应内置 30 个 provider 的硬编码映射与安装包名；
   - 建议采用**外部注册/插件表**（用户或独立适配包显式注册 provider），或保留极简的内置映射仅在无 provider 包时给出清晰错误；不得自动安装/联网；
   - 缺 provider 的错误提示应明确（类似 LangChain E7 的 `ImportError` 提示），但核心代码不依赖 provider。

5. **可观测性走 freegraph 契约，不复制 LangSmith 耦合**
   - LangChain 的 callbacks/tracers 与 LangSmith 集成带来大量模块加载（E6：242 个 `langsmith` 模块）及环境变量路径（`LANGCHAIN_TRACING*`、`LANGSMITH_GATEWAY*`）；
   - freechain 应基于 freegraph 的 C23（可观测挂钩）/C24（current span）/C27（本地 trace 存储查询），默认关闭、显式传入才启用；核心代码不读任何环境变量，不默认出站；
   - 如需用户侧接入第三方观测，通过显式传入 tracer/回调对象实现，而不是隐式 env 开关。

6. **Feature 范围要克制：LangChain v1 的「全家桶」与 freechain 的六项职责对齐**
   - LangChain v1 核心实际包含大量 Agent 中间件（摘要压缩、PII、HITL、限流、重试、回退、工具检索、Shell 工具等），这些远超 Q8 的六项最小适配职责；
   - 建议 freechain v1 先聚焦 `messages` / `tools` / `chat_models` / 鸭子类型映射 / `RunnableConfig` 映射 / 原样承载；`create_agent` 等价装配、middleware、structured output、memory、MCP、embeddings 等作为后续 feature 由发起者逐项排期，避免「复刻 LangChain 全家桶」导致范围失控；
   - 若做 agent 装配，`create_agent` 的外部参数（`middleware`、`response_format`、`state_schema`、`context_schema`、`checkpointer`、`store`、`interrupt_before/after`）可作为兼容性参考，但实现必须落到 freegraph 的公共门面/契约。

7. **兼容性测试策略**
   - 差分测试需要把上游 `langchain` / `langchain-core` 放入 **仅测试侧** `[dependency-groups]`（PEP 735），并钉死版本；由于上游发布极快，版本切换必须重新核实行为锚点（路径:行号 + 实测）；
   - 发行元数据的依赖闭包门禁必须验证 **没有任何 `langchain*` / `langgraph*` / `langsmith`**，并额外验证 `import freechain` 不加载这些模块（包括环境里已安装上游的场景）。

---

## 8. 待发起者确认的开放问题

以下问题本报告只提供事实与建议，不代作决定：

1. **freechain v1 功能范围**：是否只做 Q8 六项适配职责（messages / tools / chat_models / duck-type / config 映射 / 原样承载）？`agents`、middleware、structured output、memory、MCP、embeddings 哪些进入 v1？
2. **是否引入 `pydantic`**：LangChain 的核心消息/工具/模型校验深度依赖 Pydantic；freechain 是自带轻量校验/数据类，还是接受 `pydantic` 作为运行时依赖（需审许可证与闭包）？
3. **provider 机制细节**：`init_chat_model` 等价物是否采用纯外部注册表？是否保留任何内置 provider 名称映射（仅映射到外部包名）？参考适配器是否允许 optional extra？
4. **消息对象与 freegraph 的边界**：freechain 的消息类型是 Pydantic 模型还是 dataclass/TypedDict？`tool_calls` 是否需要标准化的 `ToolCall` 结构以直接满足 freegraph 鸭子契约？
5. **是否参考 LangChain v1 的 `content_blocks` 规范**：是否在 v1 就支持标准内容块（多模态/推理/工具调用/Server tool call），还是先支持子集？
6. **观测接口**：freechain 是否暴露类似 `callbacks` 的 API，还是直接透传 freegraph 的 `TraceSink` / `current_span` / `RunConfig`？
7. **上游差分基准**：锁定哪一版 `langchain` / `langchain-core` 作为测试对照（本报告快照为 `langchain 1.7.0` / `langchain-core 1.9.5`）？

---

## 9. 来源索引

### 官方文档（2026-12-19 抓取，Markdown 源）

- `https://docs.langchain.com/oss/python/langchain/overview.md` — LangChain 总览、Agent = Model + Harness、三层定位
- `https://docs.langchain.com/oss/python/langchain/component-architecture.md` — 组件关系图与组件分类
- `https://docs.langchain.com/oss/python/migrate/langchain-v1.md` — v1 迁移指南与命名空间收缩
- `https://docs.langchain.com/oss/python/releases/langchain-v1.md` — v1 发布说明、create_agent / middleware / content blocks
- `https://docs.langchain.com/oss/python/langchain/middleware/overview.md` — middleware hooks 与组合方式
- `https://docs.langchain.com/oss/python/langchain/middleware/built-in.md` — 内置中间件清单
- `https://docs.langchain.com/oss/python/langchain/models.md` — 模型调用/工具/结构化输出/模型属性等
- `https://docs.langchain.com/oss/python/langchain/tools.md` — 工具定义、注入、返回值、错误处理、动态选择
- `https://docs.langchain.com/oss/python/langchain/messages.md` — 消息类型、content blocks、序列化
- `https://docs.langchain.com/oss/python/langchain/short-term-memory.md` — 短期记忆与 checkpointer
- `https://docs.langchain.com/oss/python/langchain/structured-output.md` — 结构化输出策略
- `https://docs.langchain.com/oss/python/langchain/mcp.md` — MCP 集成（beta，需 `langchain[mcp]>=1.4.0`）
- `https://docs.langchain.com/oss/python/integrations/providers/overview.md` — provider / 集成总览（1000+ integrations）

### PyPI 元数据（2026-12-19 查询）

- `https://pypi.org/pypi/langchain/json` — `langchain 1.7.0`，MIT，`Requires-Python >=3.11,<4.0`
- `https://pypi.org/pypi/langchain-core/json` — `langchain-core 1.9.5`，硬依赖 `langsmith<1.0.0,>=0.16.12`
- `https://pypi.org/pypi/langchain-classic/json` — `1.1.0`
- `https://pypi.org/pypi/langchain-protocol/json` — `0.0.22`
- `https://pypi.org/pypi/langgraph/json` — `1.3.5`
- `https://pypi.org/pypi/langsmith/json` — `0.18.0`
- 各 provider 包：`langchain-openai`、`langchain-anthropic`、`langchain-google-genai`、`langchain-google-vertexai`、`langchain-deepseek`、`langchain-ollama`、`langchain-groq`、`langchain-mistralai`、`langchain-xai`、`langchain-aws`、`langchain-community`、`langchain-text-splitters`（均经 PyPI JSON 核实版本与依赖；`langchain-minimax` / `langchain-claude` 返回 404）

### 本地实跑与源码（`/tmp/opencode/lcvenv`，2026-12-19）

- `langchain/__init__.py`（版本号入口）
- `langchain/agents/factory.py` — `create_agent` 签名与 `StateGraph` 构造（`:838`, `:1258`）
- `langchain/agents/middleware/__init__.py`、`langchain/agents/middleware/types.py` — middleware 导出与 `AgentState`
- `langchain/chat_models/base.py` — `init_chat_model`、`_BUILTIN_PROVIDERS`（`:55`，30 keys）、LangSmith Gateway 常量（`:24-35`）
- `langchain/embeddings/base.py` — `init_embeddings`（`:191`）
- `langchain/mcp/adapter.py` — `MCPAdapter`（`:127`）
- `langchain_core/tools/convert.py` — `tool`（`:18` 起）
- `langchain_core/language_models/chat_models.py` — `BaseChatModel`（`:352`）
- `langchain_core/messages/__init__.py` — 消息/内容块导出
- `langchain_core/utils/_gateway.py` — `LANGSMITH_GATEWAY*` 环境变量（`:38-41`, `:220`, `:313`, `:318`）
- `langchain_core/callbacks/manager.py` — `LANGCHAIN_TRACING` 检查（`:2479`）
- 探针脚本 `/tmp/opencode/lc_probe2.py`（隔离 socket guard + fake 模型运行结果）
