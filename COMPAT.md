# freechain ↔ LangChain 概念对照表（COMPAT.md）

> **地位**：本文件是 freechain 与 LangChain v1 的**正式概念对照与差异登记**（AGENTS.md Q24）。
> 每项标注 `SAME`（同名同签名、行为等价）/ `STRICTER`（freechain 更严格）/ `DIFF`（刻意差异，
> 附理由）/ `DEFERRED`（尚未实现，归后续里程碑）。
>
> **运行期承诺**：freechain 与 LangChain 毫无运行期关系——不 import、不承载其对象、不复制其
> 类层次（AGENTS.md §1.3 / §2.3 / §8.2）。本表只作迁移与行为锚点参考。
>
> **差分测试**：对双方都实现的核心 API 建差分场景（上游固定版本于测试依赖组）。
> 发起者已批准把 LangChain / LangGraph 加入 PEP 735 `differential` 依赖组（`langchain>=1.7,<2`、
> `langgraph>=1.3,<2`，仅测试期、不进运行时 / 发行包，符合 AGENTS.md Q86 / Q92）。差分用例尚未
> 编写——这是加入依赖后的下一步义务；在此之前本表以契约测试 + 人工锚点维护。

---

## 1. 消息体系（freechain.messages ↔ langchain_core.messages）

| freechain | LangChain v1 | 状态 | 说明 / 理由 |
|---|---|---|---|
| `BaseMessage` | `BaseMessage` | SAME（子集） | 仅 `content` / `id` / `name` / `additional_kwargs` / `response_metadata` / `type`；无 LangChain 的回调 / 序列化 / Runnable 机制。 |
| `SystemMessage` / `HumanMessage` / `AIMessage` | 同名 | SAME | 判别 `type` 对齐（`system` / `human` / `ai`）。 |
| `AIMessageChunk` / `ToolMessageChunk` | 同名 | SAME | 判别值对齐 LangChain v1（`AIMessageChunk` / `ToolMessageChunk`）。 |
| `ToolMessage` | `ToolMessage` | SAME | 必填 `tool_call_id`；`status` / `artifact` 对齐。 |
| `RemoveMessage` | `RemoveMessage` | DIFF（复用 freegraph） | 直接复用 freegraph 的最小 frozen dataclass（只读 `id`），不复制 LangChain 的 6 字段 pydantic 版。 |
| `add_messages` / `MessagesState` | `add_messages` / `MessagesState` | SAME（复用 freegraph） | 单一归约器实现，重导出 freegraph，不另写第二套。 |
| `content` / `content_blocks` 双视图 | `content` / `content_blocks` | SAME | `content` 为存储（保持输入原样），`content_blocks` 为派生规范化视图；构造支持任一方向。Q41 的「权威表示」取**类型化视图**取向。 |
| 内容块词汇表（text/reasoning/image/…/non_standard） | LangChain v1 标准块 | SAME | TypedDict 词汇表对齐；provider 额外键不丢失。 |
| `convert_to_messages` / `message_to_dict` / `messages_to_dict` / `message_from_dict` / `messages_from_dict` | 同名等价物 | SAME | 结构化转换，绝不 import LangChain；往返保留 content blocks / tool_calls / metadata / 额外字段。 |
| `convert_to_openai_messages` | `convert_to_openai_messages` | DIFF（子集） | 覆盖文本 + tool_calls 主干；多模态块 → OpenAI parts 的完整翻译归 M2 provider 适配器。 |
| `trim_messages` / `filter_messages` / `merge_message_runs` | 同名 | DIFF（实用核心） | 实用核心：无分片拆分、模型计数、工具级过滤、`start_message` 等全量选项；`merge_message_runs` 保留全部字段（含 tool_calls / extras）。差异登记于此，后续按需补齐。 |
| `aggregate_message_chunks` | LangChain 流式聚合（`AIMessageChunk.__add__` / 内部聚合） | DIFF（自研最小集） | 按 index/id 分组拼接 `tool_call_chunks` 并解析为 `tool_calls` / `invalid_tool_calls`；不做 partial-JSON 修复、`chunk_position` / `output_version` 等 v1 高级语义。 |

## 2. 工具系统（freechain.tools ↔ langchain_core.tools）

| freechain | LangChain v1 | 状态 | 说明 / 理由 |
|---|---|---|---|
| `Tool`（轻量对象） | `BaseTool` 类层次 | DIFF（刻意） | 不设 `BaseTool` / `Runnable` / `ToolKit` 类层次；外部来源（MCP / Skills / 厂商 schema）归一到 `Tool` 契约。 |
| `@tool` | `@tool` | SAME（核心） | 支持 `@tool` / `@tool("name")` / 关键字覆盖；name/description/schema 自动推导。 |
| 参数 schema（签名 → Pydantic） | `args_schema` 推导 | SAME | `inspect.signature` + `create_model` + `get_type_hints(include_extras)`；显式 JSON Schema dict 输入**未**支持（DEFERRED）。 |
| 注入（`ToolRuntime` / `Injected*` 标记） | `InjectedToolArg` / `InjectedToolCallId` / `ToolRuntime` | SAME（等价物） | 显式标记，从模型可见 schema 剔除；`context` / `runtime` / `tool_call_id` / `state` / `config` / `store` / `stream_writer` 可注入。 |
| `make_tool_node` / `make_atool_node` | LangGraph `ToolNode` | DIFF（形态） | 对齐 freegraph `harness/demo/target.py` 单工具协议节点形态；一个节点分派多个 tool_calls，不为每个工具编译独立节点。 |
| 返回值归一化（str / JSON / 块 / `ToolMessage` / `Command` / `return_direct`） | 对应行为 | SAME（最小集） | `Command` 仅合并 dict `update`；`goto` 路由由 agent 工厂消费。 |
| 错误处理（error `ToolMessage` / `ToolException` / strict） | `handle_tool_errors` | SAME（等价） | 默认转 error `ToolMessage`；`strict_tool_errors=True` 传播。 |
| 重名拒绝 | — | STRICTER | 装配期 `build_tools_by_name` 显式 `ValueError`。 |

## 3. Model 契约（freechain.chat_models ↔ langchain_core.language_models）

| freechain | LangChain v1 | 状态 | 说明 / 理由 |
|---|---|---|---|
| `BaseChatModel`（ABC） | `BaseChatModel` | DIFF（最小化） | 仅 `invoke` / `ainvoke` / `stream` / `astream` / `bind_tools` + `_generate` 钩子；不复刻回调 / 缓存 / 序列化 / Runnable 体系。 |
| `invoke` / `ainvoke` / `stream` / `astream` | 同名 | SAME | 方法名对齐；返回 `AIMessage` / `AIMessageChunk`。 |
| `bind_tools` | `bind_tools` | SAME（最小） | 返回 `BoundChatModel`，经 `tools` 关键字转发 OpenAI 风格 schema。 |
| `with_structured_output` | `with_structured_output` | DEFERRED | 归 M2（provider 适配器 + 双策略）。 |
| 能力声明（`model_name` / `capabilities`） | model profile | DIFF（最小） | 完整 Q70 profile 归 M2。 |
| `FakeChatModel` | LangChain `GenericFakeChatModel` 等 | DIFF（自研夹具） | 回放响应序列 / 块序列，记录调用；Q95 离线夹具。 |
| `init_chat_model` | `init_chat_model` | DEFERRED | 归 M2（显式 provider 注册表 + OpenAI-compatible 适配器）。 |

## 4. Agent / Middleware / Goal（freechain.agents ↔ langchain.agents / langchain.middleware）

| freechain | LangChain v1 | 状态 | 说明 / 理由 |
|---|---|---|---|
| `create_agent` | `create_agent` | SAME（核心参数） | 返回 freegraph 编译图；核心参数对齐 LangChain v1（model/tools/system_prompt/middleware/state_schema/context_schema/checkpointer/store/interrupt_*/debug/name/cache/transformers）。`response_format` DEFERRED。 |
| 默认拓扑 | LangGraph ReAct 拓扑 | SAME | `START → model → (tool_calls?) → tools → model → … → END`。 |
| `AgentMiddleware` 双轨 | `AgentMiddleware` | SAME（核心） | 节点轨 `before_agent` / `before_model` / `after_model` / `after_agent` + 包装轨 `wrap_model_call` / `wrap_tool_call`；`before_*` 正序、`after_*` 逆序、`wrap_*` 外到内。 |
| `state_schema` / `tools` / `filter_tools` / `dynamic_prompt` | 对应能力 | SAME（等价） | middleware 可声明状态字段、注入/过滤工具、动态系统提示。 |
| 异步钩子（`a*`） | async middleware | SAME（等价） | 异步工具 / 钩子触发异步图；同步 `wrap_*` 覆盖在异步 agent 中需实现异步对应钩子（STRICTER：显式报错而非静默绕过）。 |
| Goal 插件（强制） | LangChain 无完全等价（`deepagents` / 自定义） | DIFF（自研） | 强制 idle 边界评审；`Verdict` done/continue/blocked/paused/wait；`max_rounds` 护栏；continuation 注入。**缺省即 `ModelGoalReviewer`（模型评审，发起者裁定 Q1=B）**——每次 idle 边界多一次独立评审调用；`DefaultGoalReviewer`（零调用、直接 done）或任意自定义 judge 可经 `goal_reviewer=` 显式选用。模型评审解析在 structured output 落地（M2）前为宽松匹配（CONTINUE/DONE 关键词）。 |
| HITL | `HumanInTheLoopMiddleware` / interrupt | DEFERRED（基础已通） | `interrupt_before` / `interrupt_after` + checkpointer 暂停/恢复已回归；完整 HITL 中间件归 M3。 |

## 5. 持久化（freechain.persistence ↔ langgraph checkpoint）

| freechain | LangChain / LangGraph | 状态 | 说明 / 理由 |
|---|---|---|---|
| `MESSAGE_TYPE_CODECS` / `register_message_types` | LangGraph serializer 注册 | DIFF（自研） | 为 6 个具体消息类提供 `TypeCodec`，稳定 `type_id`（`freechain.message.v1.<ClassName>`）；显式登记，未登记写入 `TypeError`。 |
| `SqliteSaver` / `AsyncSqliteSaver` | `SqliteSaver` / `AsyncSqliteSaver` | SAME（复用 freegraph） | 直接复用 freegraph 持久化后端；freechain 只负责消息类型登记。 |
| checkpoint / time-travel / 跨轮记忆 | LangGraph checkpoint | SAME（复用 freegraph） | 已回归：往返、记忆、独立线程、历史、回放分叉、异步、interrupt 暂停/恢复。 |

## 6. 明确不做 / 后置（非遗漏）

- RAG / embeddings / vectorstores / Retrieval / Indexes 抽象（AGENTS.md §1.4）。
- 其他智能体类型模板、Multi-Agent 编排模板（§1.4）。
- LangChain `BaseTool` / `Runnable` / `ToolKit` 类层次兼容（§2.3）。
- Prompt 模板类族、Chain API、LCEL、Memory 类、Output Parsers（§2.3）。
- provider 矩阵、`init_chat_model`、structured output、完整 capability profile（M2）。
- 完整 HITL 中间件、Subagent、FileSearch/ToolSearch、MCP/Skills 适配器（M3）。

---

> 维护规则：新增 / 修改公开契约时同步本表；差异必须登记 `DIFF` / `STRICTER` 与理由；
> 拆分而不删（历史口径保留并标注被增量取代）。