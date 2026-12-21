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
| `AIMessageChunk` / `ToolMessageChunk` | 同名 | SAME | 判别值对齐 LangChain v1（`AIMessageChunk` / `ToolMessageChunk`）。DIFF 点：LC v1 chunk 的 dict 序列化带 `chunk_position` 键，freechain 不带（v1 高级流式语义超出 M1 范围，见 `aggregate_message_chunks` 行）；差分钉住：`test_chunk_dict_chunk_position_diff_registered`。 |
| `ToolMessage` | `ToolMessage` | SAME | 必填 `tool_call_id`；`status` / `artifact` 对齐。 |
| `RemoveMessage` | `RemoveMessage` | DIFF（复用 freegraph） | 直接复用 freegraph 的最小 frozen dataclass（只读 `id`），不复制 LangChain 的 6 字段 pydantic 版。 |
| `add_messages` / `MessagesState` | `add_messages` / `MessagesState` | SAME（复用 freegraph） | 单一归约器实现，重导出 freegraph，不另写第二套。 |
| `content` / `content_blocks` 双视图 | `content` / `content_blocks` | SAME | `content` 为存储（保持输入原样），`content_blocks` 为派生规范化视图；构造支持任一方向。Q41 的「权威表示」取**类型化视图**取向。 |
| 内容块词汇表（text/reasoning/image/…/non_standard） | LangChain v1 标准块 | SAME | TypedDict 词汇表对齐；provider 额外键不丢失。 |
| `convert_to_messages` / `message_to_dict` / `messages_to_dict` / `message_from_dict` / `messages_from_dict` | 同名等价物 | SAME | 结构化转换，绝不 import LangChain；往返保留 content blocks / tool_calls / metadata / 额外字段。dict 格式与 LC 同构（`{"type", "data"}` 信封、核心类型 data 键集一致；实测可互读——属兼容性**观察**，非跨包承诺）。差分钉住：`test_serialization_round_trip_fidelity_match` / `test_dict_envelope_and_core_data_keys_match`。 |
| 消息 `id` 分配时机 | LC 构造期 eager 分配 `lc_<uuid>` | DIFF | freechain 构造期不分配 id（`None`），由 `add_messages` 归约器就地分配；reducer 之后双方都有 id（格式不同，不比较）。差分钉住：`test_message_id_assignment_timing_diff_registered`。 |
| `convert_to_openai_messages` | `convert_to_openai_messages` | DIFF（子集） | 覆盖文本 + tool_calls 主干；多模态块 → OpenAI parts 的完整翻译归 M2 provider 适配器。 |
| `trim_messages` / `filter_messages` / `merge_message_runs` | 同名 | DIFF（实用核心） | 实用核心：无分片拆分、模型计数、工具级过滤、`start_message` 等全量选项；`merge_message_runs` 保留全部字段（含 tool_calls / extras）。差异登记于此，后续按需补齐。 |
| `aggregate_message_chunks` | LangChain 流式聚合（`AIMessageChunk.__add__` / 内部聚合） | DIFF（自研最小集） | 按 index/id 分组拼接 `tool_call_chunks` 并解析为 `tool_calls` / `invalid_tool_calls`；不做 partial-JSON 修复、`chunk_position` / `output_version` 等 v1 高级语义。 |

## 2. 工具系统（freechain.tools ↔ langchain_core.tools）

| freechain | LangChain v1 | 状态 | 说明 / 理由 |
|---|---|---|---|
| `Tool`（轻量对象） | `BaseTool` 类层次 | DIFF（刻意） | 不设 `BaseTool` / `Runnable` / `ToolKit` 类层次；外部来源（MCP / Skills / 厂商 schema）归一到 `Tool` 契约。 |
| `@tool` | `@tool` | SAME（核心） | 支持 `@tool` / `@tool("name")` / 关键字覆盖；name/description/schema 自动推导。 |
| 参数 schema（签名 → Pydantic） | `args_schema` 推导 | SAME | `inspect.signature` + `create_model` + `get_type_hints(include_extras)`；`properties` / `required` / `title` / `type` 语义一致。DIFF 点：LC 把 docstring 同时写入 args_schema 顶层 `description`，freechain 不写（描述由 `Tool.description` / `tool_schema().function.description` 承载，语义等价、位置不同）；显式 JSON Schema dict 输入**未**支持（DEFERRED）。差分钉住：`test_args_schema_semantics_match` / `test_args_schema_description_placement_diff_registered`。 |
| 模型可见工具 schema（`Tool.tool_schema()`） | `convert_to_openai_tool()` | SAME（信封同构） | `{"type": "function", "function": {name, description, parameters}}` 结构双方一致。差分钉住：`test_model_visible_tool_schema_shape_match`。 |
| 注入（`ToolRuntime` / `Injected*` 标记） | `InjectedToolArg` / `InjectedToolCallId` / `ToolRuntime` | SAME（等价物） | 显式标记，从模型可见 schema 剔除；`context` / `runtime` / `tool_call_id` / `state` / `config` / `store` / `stream_writer` 可注入。DIFF 点：LC 的 `args_schema` 保留注入参数（仅在 OpenAI 转换时剔除），freechain 的 `args_schema` 即已剔除（模型可见 schema 为唯一口径）；差分钉住：`test_injected_arg_excluded_from_model_visible_schema`（SAME）/ `test_injected_arg_args_schema_exclusion_diff_registered`（DIFF）。 |
| `make_tool_node` / `make_atool_node` | LangGraph `ToolNode` | DIFF（形态） | 对齐 freegraph `harness/demo/target.py` 单工具协议节点形态；一个节点分派多个 tool_calls，不为每个工具编译独立节点。 |
| 返回值归一化（str / JSON / 块 / `ToolMessage` / `Command` / `return_direct`） | 对应行为 | SAME（最小集） | `Command` 仅合并 dict `update`；`goto` 路由由 agent 工厂消费。 |
| 错误处理（error `ToolMessage` / `ToolException` / strict） | `handle_tool_errors` | SAME（等价） | 默认转 error `ToolMessage`；`strict_tool_errors=True` 传播。 |
| 重名拒绝 | — | STRICTER | 装配期 `build_tools_by_name` 显式 `ValueError`。 |

## 3. Model 契约（freechain.chat_models ↔ langchain_core.language_models）

| freechain | LangChain v1 | 状态 | 说明 / 理由 |
|---|---|---|---|
| `BaseChatModel`（ABC） | `BaseChatModel` | DIFF（最小化） | 仅 `invoke` / `ainvoke` / `stream` / `astream` / `bind_tools` + `_generate` 钩子；不复刻回调 / 缓存 / 序列化 / Runnable 体系。 |
| `invoke` / `ainvoke` / `stream` / `astream` | 同名 | SAME | 方法名对齐；返回 `AIMessage` / `AIMessageChunk`。 |
| `bind_tools` | `bind_tools` | DIFF（freechain 更通用） | 方法名对齐；freechain `BaseChatModel.bind_tools` 提供**通用默认包装**（返回 `BoundChatModel`，经 `tools` 关键字转发 OpenAI 风格 schema）。DIFF 点：LC 泛型 fake 模型未实现 `bind_tools`（锚点版本实测 `NotImplementedError`，基类要求适配器自行实现）；差分钉住：`test_bind_tools_default_diff_registered`。 |
| `with_structured_output` | `with_structured_output` | SAME（核心）/ DIFF（命名局部） | 返回 `StructuredOutputModel`：`invoke` / `ainvoke` + `invoke_result` / `ainvoke_result` + `stream` / `astream`（逐段产出可解析的 partial JSON dict，最后一项为通过校验的结构化结果）。双策略：provider 原生 `json_schema` / `json_object` 与 `tool_calling`（按 `ModelProfile` 自动选择或显式指定）。schema 输入 Pydantic `BaseModel` / `TypedDict` / JSON-schema dict（原 dict 仅对象校验）；失败抛 `StructuredOutputError`（含 `raw_output` / `schema` / `validation_error`）；`max_retries` + `retry_hook(error, attempt)`（`stream`/`astream` 不重试）。原生策略自动前置 schema 说明 `SystemMessage`（兼容只把 `response_format` 当软提示的 OpenAI-compatible 端点）。DIFF 点：LC 策略名用 `function_calling` / `json_mode`，freechain 用 `tool_calling` / `json_object`；LC 基类默认未实现（实测 `NotImplementedError`，适配器自实现），freechain 提供**通用默认实现**；流式结构化输出形态自研（partial JSON dict → 最终校验对象）。差分钉住：`test_diff_with_structured_output_default`。 |
| 能力声明（`model_name` / `capabilities`） | model profile | DIFF（自研最小） | `ModelProfile` 结构化声明（`provider` / `model_name` / `context_window` / `max_output_tokens` / `supports_tools` / `supports_streaming` / `supports_vision` / `supports_reasoning` / `structured_output_methods`）+ M1 `capabilities` 标签集（可互推）；`profile` 缺省 `None`，`model_profile` 属性无显式 profile 时由标签派生，用户可实例覆盖。DIFF 点：LC 仅暴露 `profile`（缺省 `None`，无派生视图），无 `model_profile`。差分钉住：`test_diff_profile_attribute_defaults`。 |
| 结构化输出 schema 工具（`tool_calling`） | `convert_to_openai_tool(pydantic model)` | SAME（语义）/ DIFF（schema 修饰键） | 工具 name / description / required / properties 类型语义一致；LC 裁剪 pydantic 的 `title` / `description` 修饰键，freechain 保留原始 JSON schema 修饰键。差分钉住：`test_diff_structured_output_schema_tool`。 |
| 适配器契约与 conformance（Q64） | 无对等公开契约版本 / 共享 conformance 套件 | DIFF（自研） | `CONTRACT_VERSION = "1"`；`AdapterDeclaration`（`name` / `contract_version` / `freechain_requires` / `external_sdk_requires`）挂在 `model.adapter_declaration`；`check_adapter_declaration` 校验契约版本 / freechain 版本范围 / SDK 约束；`check_model_conformance` 共享行为一致性检查（profile↔capabilities 一致、结构化接线、`bind_tools`、invoke/stream/ainvoke/astream），外置适配器复用同一套件。 |
| 统一模型错误族（Q69） | 无统一错误族（各 provider 自定） | DIFF（自研） | `ModelError` 基类 + `ModelAuthenticationError` / `ModelRateLimitError` / `ModelTimeoutError` / `ModelConnectionError` / `ModelContextLengthError` / `ModelContentRefusalError` / `ModelToolCallError` / `ModelServerError` / `ModelUnknownError` / `StructuredOutputError`；保留 `provider` / `model` / `status_code` / `body` / `raw_response` 与 `__cause__`。 |
| `OpenAIChatModel`（零 SDK 通用 OpenAI-compatible HTTP 适配器） | `ChatOpenAI`（langchain-openai 独立包，基于 openai SDK） | DIFF（自研零 SDK） | 基于 `httpx` + `anyio` 的 `/chat/completions`；`invoke` / `ainvoke` / `stream`(SSE) / `astream`；`tool_calls` 解析（非法参数 → `invalid_tool_calls`）；`response_format` 透传；`response_metadata["raw"]` 原始响应；错误映射到统一错误族；凭据 / 端点 / headers 显式传参、不读环境变量；构造期不出网。 |
| `FakeChatModel` | LangChain `GenericFakeChatModel` 等 | DIFF（自研夹具） | 回放响应序列 / 块序列 / 评审通道，记录调用；Q95 离线夹具。 |
| `init_chat_model` | `init_chat_model` | SAME（核心）/ DIFF（解析细节） | `provider:model` 解析 + `model_provider=`；显式注册表 `register_chat_model` / `unregister_chat_model` / `list_providers` + 内置小型预设表 `PROVIDER_PRESETS`（`openai` / `deepseek` / `minimax`，仅默认 base_url + 已知结构化策略，无厂商 SDK）；未知 / 缺省 provider 明确 `ValueError`（列出已知 provider，不自动安装、不隐式联网；双方均抛 `ValueError`——差分钉住：`test_diff_init_chat_model_unknown_provider`）；凭据显式传参。`configurable_fields=[...]` / `"any"` 返回 `ConfigurableChatModel`（按调用经 `config={"configurable": {...}}` 覆写 `model` / `model_provider` 及其它构造字段；非法 / 非可配字段 `ValueError`；`bind_tools` / `with_structured_output` 透传 config）。差异：freechain 要求显式 provider（不做「按模型名猜测 provider」推断）；运行期配置形状为 freechain `config` kwarg（无 LC Runnable 体系）。 |

## 4. Agent / Middleware / Goal（freechain.agents ↔ langchain.agents / langchain.middleware）

| freechain | LangChain v1 | 状态 | 说明 / 理由 |
|---|---|---|---|
| `create_agent` | `create_agent` | SAME（核心参数） | 返回 freegraph 编译图；核心参数对齐 LangChain v1（model/tools/system_prompt/middleware/state_schema/context_schema/checkpointer/store/interrupt_*/debug/name/cache/transformers）。`response_format` 已实现（M2：按 model profile 自动选策略；`structured_response` 状态键；自定义 `state_schema` 自动补该键）。 |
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
- 厂商 SDK 适配器（一律外置）、OpenAI 兼容之外的 provider 矩阵扩展（按需由外部注册 / 原生协议薄适配器）；
- 完整 HITL 中间件、Subagent、FileSearch/ToolSearch、MCP/Skills 适配器（M3）。

## 7. 差分测试基线（Q92）

**上游锚点**（2026-12-21 核实）：`langchain 1.7.1` / `langchain-core 1.9.6` / `langgraph 1.3.5` / `langsmith 0.18.1`。
版本由 `uv.lock` 精确锁定（PEP 735 `differential` 依赖组，仅测试期）；`[tool.uv] default-groups` 含
`dev + differential`，故标准开发流 `uv sync` 即带上游。未安装时差分模块整体 **skip 而非失败**（Q86，
已在无 langchain 的隔离 venv 实证）。

**运行**：`uv run pytest tests/differential`（或全量 `uv run pytest`）。

**场景 → 判词**（判词与本表及各 §1–§3 登记行逐字一致；测试位于 `tests/differential/`）：

| 场景 | 测试 | 判词 |
|---|---|---|
| 类型判别值（system/human/ai/tool/AIMessageChunk） | `test_diff_messages.py::test_type_discriminators_match` | SAME |
| `add_messages` 核心语义（追加/同 id 替换/自动 id/RemoveMessage 删除） | `…::test_add_messages_core_semantics_match` | SAME |
| 序列化往返保真（content/tool_calls/usage/artifact/status） | `…::test_serialization_round_trip_fidelity_match` | SAME |
| dict 信封 `{type,data}` + 核心类型 data 键集 | `…::test_dict_envelope_and_core_data_keys_match` | SAME |
| chunk dict 的 `chunk_position` 键 | `…::test_chunk_dict_chunk_position_diff_registered` | DIFF |
| 消息 `id` 分配时机（eager `lc_<uuid>` vs reducer 就地） | `…::test_message_id_assignment_timing_diff_registered` | DIFF |
| `convert_to_messages` dict/tuple 归一化 | `…::test_convert_to_messages_dict_input_match` | SAME |
| `trim_messages` last 策略共同子集 | `…::test_trim_messages_last_strategy_match` | SAME（共同子集） |
| `@tool` name/description 推导 | `test_diff_tools.py::test_tool_name_description_derivation_match` | SAME |
| args schema 语义（properties/required/title/type） | `…::test_args_schema_semantics_match` | SAME |
| args schema 顶层 `description` 位置 | `…::test_args_schema_description_placement_diff_registered` | DIFF |
| 模型可见工具 schema 信封同构 | `…::test_model_visible_tool_schema_shape_match` | SAME |
| `Tool.invoke` 返回原始结果 | `…::test_tool_invoke_returns_raw_result` | SAME |
| 非法参数 → pydantic `ValidationError` | `…::test_invalid_args_raise_validation_error_on_both` | SAME |
| 注入参数从模型可见 schema 剔除 | `…::test_injected_arg_excluded_from_model_visible_schema` | SAME（等价） |
| 注入参数在 `args_schema` 中的保留/剔除 | `…::test_injected_arg_args_schema_exclusion_diff_registered` | DIFF |
| fake model `invoke` 契约（AIMessage/type/content） | `test_diff_chat_models.py::test_fake_model_invoke_contract_match` | SAME（行为锚点） |
| fake model `ainvoke` 契约 | `…::test_async_invoke_contract_match` | SAME（行为锚点） |
| fake model `stream` 契约（AIMessageChunk） | `…::test_fake_model_stream_contract_match` | SAME（行为锚点） |
| `bind_tools` 通用默认 vs LC 适配器自实现 | `…::test_bind_tools_default_diff_registered` | DIFF |
| `with_structured_output` 基类默认实现（LC `NotImplementedError` vs 通用默认） | `test_diff_m2.py::test_diff_with_structured_output_default` | DIFF |
| `init_chat_model` 未知 / 缺省 provider → `ValueError` | `…::test_diff_init_chat_model_unknown_provider` | SAME |
| 结构化输出 schema 工具语义（name/description/required/types） | `…::test_diff_structured_output_schema_tool` | SAME（语义）/ DIFF（schema 修饰键） |
| `profile` / `model_profile` 属性默认形态 | `…::test_diff_profile_attribute_defaults` | DIFF |

合计 24 场景：SAME 17 / DIFF 7 / STRICTER 0（含 1 个「语义 SAME + 修饰键 DIFF」双态场景）。

**M2 覆盖说明**：M2 首批差分场景见上表（`tests/differential/test_diff_m2.py`，4 个）——覆盖
`with_structured_output` 基类默认、`init_chat_model` 未知 provider 错误、结构化输出 schema 工具语义、
`profile` 属性默认形态。仍未差分：`OpenAIChatModel` 协议层（LC 侧对应为独立的 `langchain-openai`
SDK 适配器，无同一契约面）、统一错误族、`response_format` agent 接线（LC 侧需适配器实现）；
作为已知缺口登记，按需补充（锚点行为已由离线契约测试钉住）。

**再核实规则（Q92）**：
1. `uv.lock` 升级 langchain / langgraph（或 `differential` 组变更）后必须重跑 `tests/differential`；
   失败项须重新核实行为锚点，并同步更新本表判词与对应 §1–§3 登记行后才可合入。
2. 新的 SAME / DIFF 主张须**先**在对应 § 登记行，再写差分测试（测试 docstring 引用登记行，判词逐字一致）。
3. 已删除的 LangChain 旧概念不做差分，仅 §6 登记「不做」及理由。
4. 差分测试对上游模块的 mypy 采用 `ignore_missing_imports + follow_imports = "silent"`
   （`pyproject.toml` overrides）：锚点行为由本套件断言，不由 mypy 把关；隔离环境（未装上游）
   经 `importorskip` 走 skip 路径。

---

> 维护规则：新增 / 修改公开契约时同步本表；差异必须登记 `DIFF` / `STRICTER` 与理由；
> 拆分而不删（历史口径保留并标注被增量取代）。