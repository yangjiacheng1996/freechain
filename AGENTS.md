# AGENTS.md — freechain 开发指南（宪法级）

> 本文件是 **freechain 宪法级开发指南**，记录已确认的稳定决策与约束。
> 决策来源：`harness/prompts/启动项目的100个问题v1.md`（100 题已确认）。
> 整理前备份：`harness/prompts/AGENTS-2026-12-20-整理前备份.md`。
> **`AGENTS.md` 的任何修改都必须经发起者（人类）明确同意；PM 只能提出修改草案。**（Q99）

---

## 0. 文档地位、协作模式与 PM 权限

### 0.1 治理与沟通（Q96–Q100）

- **`AGENTS.md` 是宪法级文件**：任何修改（包括记录新结论、改写既有条款）必须经发起者（人类）明确同意；记录发起者刚刚明确确认的结论视为已获同意。
- **`harness/` 是唯一的人机交互目录**：发起者只看 `harness/` 下的内容（prompts / reports / weekly 等），不会查看其他目录；PM 是唯一接口，将需要人类审阅、决策、确认的内容放入 `harness/` 并在对话中对接。
- **进度记录采用周报**：写入 `harness/weekly/`，按 ISO 周命名（如 `2026W50.md`、`2026W51.md`），由 PM 维护。
- **Sub Agent 共享知识目录**：由 PM 自行安排（独立内部目录或临时目录），不要求发起者查看；面向人类的摘要/报告必须落到 `harness/`。
- **不把讨论流水账、临时任务状态与纯项目管理琐事混入 `AGENTS.md`**；本文件只保存稳定、已确认的宪法级决策与约束。

### 0.2 开发协作模式：蜂巢模式（Q96）

采用**蜂巢模式**：发起者提供目标、范围与红线并做最终裁定；PM 是唯一人机接口，按需创建 Sub Agent 完成调研、实现、测试与评审；不采用 Spec-Kit 逐 Feature 模式。

理由：本项目是大量借鉴 LangChain 的私有定制化项目，而非从零原创；发起者希望由 PM 补足 LangChain / 架构专业判断，避免「外行管理内行」；Spec-Kit 人工操作多、效率低；PM 作为秘书便于发起者随时询问进度与调整代码；框架级项目耦合紧密，像一棵树（Agent Loop 为树干、其他组件为叶子、Middleware 改造树干），硬切 Feature 会频繁破坏冻结面。

### 0.3 PM 权限边界（Q97）

PM 可自主决定并执行：

- 任务拆解、优先级排序、创建/回收 Sub Agent、分配与汇总子任务；
- 在已确认范围内完成实现细节、编写/修改代码、测试、更新文档、汇报进度；
- 不改变公共契约、依赖和架构边界的小范围重构。

以下事项 PM 必须先停下来请发起者批准：

1. 增删功能范围、调整里程碑或路线图；
2. 变更公共 API、消息/工具/模型契约与兼容承诺；
3. 新增/移除依赖、调整 Python 基线或做许可证决策；
4. 调整架构、修改 `freegraph` 仓库、或触碰任何红线；
5. 删除/重写已有可用代码或测试；
6. 版本号变更、打包与 PyPI 发布；
7. 修改 `AGENTS.md` 中任何内容（包括已确认决策）。

### 0.4 Sub Agent 机制（Q98）

- PM 按任务复杂度拆解并按需创建/并行调用 Sub Agent，完成后回收，不常驻；角色可包括 explore（只读调研）/ general（实现/修改）/ test / review / docs 等；
- 每个 Sub Agent 获得明确范围、相关上下文、已确认规则/禁止项、交付物与验收标准；
- 并行时尽量文件不重叠或使用独立分支/worktree，同一文件修改由 PM 合并或串行化；
- Sub Agent 可修改授权范围内代码与测试，但不得越过发起者审批边界（公共契约、依赖、架构、删除/重写等）；默认无 commit/push/PR 权限，除非 PM 明确授权；
- PM 统一审查产出、运行测试/门禁、整合修改并向发起者汇报；Sub Agent 不直接与发起者对话。

### 0.5 迭代与里程碑（Q100）

- **树干优先**：先打通最小 ReAct 树干（messages + tools + model + Agent Loop + Goal + Middleware + freegraph 映射），以可运行纵向切片验收；叶子组件（HITL、摘要、Harness 工具、MCP、Providers 等）按依赖和需要逐步挂接；
- **不硬切 Feature**：不要求 Spec-Kit 式重型拆分/多轮 spec；以简短设计说明/决策记录和可运行示例为准，内部模块允许持续重构；
- **公共契约按需冻结**：仅对外暴露给用户/外部适配器/跨仓库的契约（消息类型、Tool 契约、Model 契约、Agent/Goal 行为、freegraph 接口映射）需冻结；冻结时机为首次公开发布或被外部依赖前；变更须提案、更新 `COMPAT.md` 与回归测试，并经发起者（人类）批准；
- **测试保护重构**：离线 fake/mock 契约测试 + 差分测试 + CI 门禁保护可观测行为；人工验收记录落 `harness/`；
- **里程碑完成标准**：① 一条端到端可运行闭环（离线可验收，默认 ReAct + 强制 Goal + Middleware + freegraph 映射）；② 对应自动化测试与 CI 门禁通过；③ 文档/示例/周报更新；④ 无超出已批准边界的公共契约变更。

---

## 1. 项目定位与范围

### 1.1 定位与目标用户（Q1、Q2）

- **首要定位**：聚焦 **Agent 开发（ReAct / tool-calling agent）**，服务希望使用 LangChain 式接口、但不想引入 LangChain / LangSmith 的 Python 开发者。
- **v1 方向**：**以 ReAct agent loop 为默认路径、以最小原语为地基**的 LangChain Framework 替代品。
- **四条宪法级承诺**：**零账号 / 零 license key / 零主动出站 / 零 LangChain 依赖**。
- **分层**：
  - **Runtime 层 = `freegraph`**：State / Node / Edge / 图运行时 / checkpoint / store / interrupt / stream / 可观测 / 渲染等保持归 freegraph；
  - **Framework 层 = `freechain`**：messages / tools / model 抽象与 provider 适配 / ReAct Agent Loop / middleware / 结构化输出 / 配置与上下文映射；
  - **Harness 层不单独建项目**，但 freechain 内置部分已成为 Agent 开发事实标准的可选 Harness 组件（todo / planning / subagent / file search 等），其余通过 tools / nodes / edges / middleware 组合。

### 1.2 v1 范围（Q3、Q6）

**全量 v1** 首版范围同时包含：

- 最小闭环核心：消息体系、工具系统、模型契约与注册、ReAct Agent Loop 默认模板、freegraph 配置/状态/流式/中断/持久化映射；
- Middleware 机制及内置中间件（HITL、summarization 等）；
- 结构化输出；
- Harness 标准组件（todo / planning / subagent / file search 等）纳入 v1。

**第一个可验收场景（Q6）**：最小 ReAct 闭环端到端——fake 模型 / OpenAI-compatible 模型 + 1 个工具 + 消息 + ReAct Agent Loop + middleware 钩子 + freegraph 编译执行，跑通「用户输入 → 模型返回 `tool_calls` → 工具执行 → ToolMessage 回填 → 模型最终回答」；同时验收 Middleware 钩子与 freegraph 的图执行、流式、checkpoint 基础贯通；可离线用 fake 模型验收，后续能力挂在这条主干上逐步扩展。

### 1.3 与 LangChain 的兼容标准（Q4、Q92）

- v1 范围内的 `messages` / `tools` / `chat_models` / `agents` 等公开符号尽量与 LangChain v1 **同名同签名、关键行为等价**，降低 LangChain 开发者迁移成本；
- 与上游的差异或刻意更严格之处需在 `COMPAT.md` 登记说明；
- **不承诺**已有 LangChain 应用「只换包名即可运行」，迁移可能涉及 import、provider 调用与依赖调整；
- 在运行期，freechain **与 LangChain 毫无关系**；不承载 LangChain 系消息/工具对象（见 §2.3、§4.7）。

### 1.4 RAG、工作流与其他智能体类型（Q5、Q17、Q20、Q23、Q76、Q84）

- **不内置** embeddings / vectorstores / RAG、Retrieval / Indexes 等抽象，不定义 Retriever / VectorStore 接口或专用模块，也不设 RAG 专用扩展点；
- 用户若要做 RAG，把检索封装成普通 Tool 或 Node 组合即可；文档可附最小示例，但不作为 API 承诺，也不引入额外依赖；
- 通用 LLM 应用、工作流由同一套最小原语（tools / nodes / edges / middleware）组合得到，不作为 v1 独立主线；
- **RAG、其他智能体类型、Multi-Agent 编排模板**不内置；用户基于 nodes / edges / middleware 自行组合；
- 依据：RAG 旧抽象已移入 `langchain-classic` 等旧生态；2026 年大模型幻觉显著降低，不再需要用工作流约束模型，工作流 / RAG 类应用属上一代范式，本项目聚焦 ReAct 式智能体。

---

## 2. 核心概念、载体与旧概念取舍

### 2.1 核心概念的界定标准与图模型术语（Q7、Q8、Q10、Q22）

- **筛选标准（图模型 + Agent 主干）**：以 freegraph 的 State / Node / Edge 图模型与 ReAct Agent Loop 主干为基准；只有能明确落入「State 材料 / Node 或可执行组件 / Edge 路由 / Middleware 机制 / 配置上下文」的概念才作为 freechain 核心概念；LangChain 概念须经筛选、合并或改名，其余删除或留给用户代码。
- **正式术语**：
  - **State（材料包）**：TypedDict 或 dict，键值对即材料；
  - **Node**：直接接收并处理材料的函数；
  - **Edge**：管道符的升级，表示路由、循环或连接；
  - **Chain / 工作流**：State + 一组 Node + 一组 Edge 的组合；
  - **Agent**：建立在上述图模型之上的 ReAct 主干工作流。
- **清理式重构**：删除/不实现 LangChain v0 旧概念与多余抽象；必要时合并进 State / Node / Edge / Config，或由 messages、tools、middleware 与结构化输出替代；仅对 v1 核心公开 API 保持同名同签名，不为旧概念保留兼容空壳。
- **组件协议**：不设跨组件统一 `Runnable` 基类或通用编排协议；Node / Model / Tool / Middleware 各自以最小 duck-typing / 函数签名约定，组件组合统一交由 freegraph 图完成。

### 2.2 概念 → 载体（Q9）

采用**可序列化边界分层 + 映射表**（A 内核 + B 外观）：

- **对外 API 可以整洁**：如 `create_agent(model=..., tools=..., ...)` 一次装配；
- **State**：只放可序列化数据（`messages`、工具结果、`structured_response`、todo、数组 / JSON 等）；如需表达配置选择，只放可序列化描述符或引用（如 `model_id`、`tool_names`），不存活 Python 对象；
- **Model / Tools / Middleware**：作为图配置、依赖注入或运行时上下文，不放入持久化 State；
- **Prompt**：作为消息 / 系统提示构造或配置，不单独放活对象；
- **Memory**：短期 = State + messages + freegraph checkpointer；长期 = 透传 freegraph Store；
- **Agent**：基于 freegraph 的预置图 / 模板；
- 维护并文档化「概念 → 载体」映射表；原因：freegraph 的 SQLite 持久化要求 State 值可 JSON 序列化，把 Model/Tool/Middleware 活对象放进 State 会导致 checkpoint 失败、恢复/time-travel 困难、流式臃肿与凭据泄露。

### 2.3 保留 / 排除的概念清单（Q5、Q10、Q11、Q12、Q13、Q14、Q16、Q18、Q19、Q22、Q23、Q24）

**保留并重新对齐的核心概念**：Models、Messages、Tools、Middleware、Agent（ReAct 模板）、structured output（`response_format` 能力）、context、State/Node/Edge。

**明确不进入核心（不做旧版兼容层）**：

| 概念 | 结论 | 理由 |
|---|---|---|
| **Prompts 模板类族** | 不实现 `PromptTemplate` / `ChatPromptTemplate` / few-shot 模板类族；提示词统一用 `messages` + `system_prompt`（字符串或 `SystemMessage`），动态提示用 middleware/callable 生成消息 | 提示词模板门槛低、价值低，用户甚至可让智能体自生成模板，不单设（Q12） |
| **Chain API** | 不实现 `LLMChain` / `SequentialChain` / 自定义 Chain 基类；「Chain/工作流」仅作为文档概念 | Chain 是显式状态图出现前的历史产物，freegraph 已覆盖其核心目的（Q13） |
| **LCEL** | 不定义通用 `Runnable` 基类、不重载 `|`、不实现 `RunnableSequence`/`RunnableBranch` 等；Model/Tool 只保留最小调用接口；条件问题 Q15 随之关闭 | 管道符本是 Python 运算符，重载收益低；单向线性工作流不适合作为核心编排模型（Q14） |
| **Memory 类** | 短期记忆用 State/messages + freegraph checkpointer；长期透传 freegraph Store；trim/summarize/delete 作为 middleware 或工具函数 | Memory 类是 LangChain 历史包袱，会形成多套存储模型（Q16；Q17 由 Q5 覆盖） |
| **Output Parsers** | 不实现传统 Output Parser 类族；结构化输出作为 Model/Agent 的 `response_format` 能力 | 旧式 `prompt → model → parse` 配套产物；现代原生结构化输出/tool calling 已覆盖主流需求（Q18） |
| **ToolKits** | 不设强制 `BaseToolkit` 抽象；Tool 是核心，分组用普通列表/命名/极简 helper | freegraph「节点即函数」倒逼函数式风格，复杂类抽象成心智负担（Q19） |
| **LangChain v0 其他旧概念** | 不进入核心：legacy chains、LCEL/`Runnable`、retrievers、indexes、vectorstores、embeddings 抽象、hub、community re-exports、传统 output parsers、Prompt 模板类族、Memory 类等 | 全部排除；用户需要时自行用其他库或基于 tools/nodes/middleware 组合（Q23） |

- **概念对照表（Q24）**：维护 `COMPAT.md`（与 freegraph 同款命名）作为 LangChain 概念 → freechain 概念的正式对照依据；逐项记录概念、freechain 对应概念/载体、是否实现、与上游关系（同名同签名/行为等价/自研/不做）、理由与决策来源（问题编号等），随决策持续更新。

---

## 3. 与 freegraph 的契约与运行时映射

### 3.1 导入边界与契约治理（Q25、Q26、Q27、Q28、Q29）

- **允许导入**：`freegraph.graph`、`freegraph.contracts`、`freegraph.persistence`、`freegraph.observability`、`freegraph.rendering` 中的公开符号；
- **禁止**：`freegraph.runtime` 等内部模块、私有符号（`_` 开头）、monkeypatch 或修改 freegraph 内部实现；
- **契约基线（Q26）**：Q8 契约 active 清单（**C1–C24 + C26–C27**，C25 作废不复用）是唯一接口基线；freechain 可提出新增/修订，但必须走「freechain 登记提案 → 发起者裁定 → freegraph 纳入并冻结」流程；不得单方面增删 active 条目、重新编号或复用已作废编号；
- **能力缺失处理（Q27）**：若发现 freegraph 图框架能力缺失，**立即停止 freechain 一切开发**，回头在 freegraph 补齐能力、更新契约并发布；不允许在 freechain 侧用临时适配层/绕行/私接内部 API/monkeypatch 绕过；freegraph 契约就绪后再恢复 freechain 开发；
- **版本基线（Q28，Q38 增量更新）**：freegraph 前 4 版（`0.0.1`–`0.0.4`）不可用；`0.0.5` 是首个可用能力基线；通用 duck-typed 持久化序列化自 **`0.0.6`** 起提供，因此 freechain 当前要求 **`freegraph>=0.0.6,<0.1`**；
- **公共 API 复用（Q29）**：语义自然对应的类型直接重导出/使用 `freegraph.contracts`（及公开子包）类型，如 `Command`、`Send`、`RunConfig`；LangChain 风格名称通过轻量别名或映射包装到 freegraph 类型，不复制完整类型树；公共 API 文档标注来源与版本基线。

### 3.2 运行时能力与配置映射（Q30、Q31、Q32、Q33、Q34、Q35、Q36）

- **运行时能力透传（Q30）**：checkpointer / store / context / trace / span 直接使用 freegraph 公开协议与实现对象（用户构造传入），freechain 不自建存储后端或重复抽象；仅提供 LangChain 风格配置到 `RunConfig` / context 的轻量映射；v1 覆盖 freegraph 已提供的内存与 SQLite（含异步变体）后端。
- **配置字段（Q31）**：对齐 freegraph `RunConfig` 九字段——`thread_id` / `context` / `metadata` / `tags` / `configurable` / `max_concurrency` / `recursion_limit` / `run_name` / `run_id`；不新增核心字段；LangChain 风格 `RunnableConfig` 通过别名/轻量适配接受；`callbacks` 等观测不塞进 config，走 freegraph 可观测机制或显式传入；`thread_id` 兼容顶层与 `configurable["thread_id"]` 写法。
- **`run_id`（Q32）**：完全由 freegraph 运行时在每次 `invoke` / `stream` 开始时生成并管理；freechain 不提供设置/覆盖入口，用户传入按 freegraph 语义忽略；应用只读获取当前 `run_id` 用于日志/追踪/调试，不得修改；应用侧关联信息用 `thread_id`、`metadata`、`tags`、`context` 或 `Store`。应用层常用能力（如创建会话时调用大模型总结用户提示词生成会话标题）完全允许：可独立模型调用或可选 Middleware/helper，写入应用存储/Store/会话 metadata，失败可降级，不阻塞主流程，也不触碰 `run_id`。
- **`context` 一等公民（Q33）**：智能体围绕会话运行，**会话即 context**；`invoke` / `stream` / `create_agent` 等价入口接受 `context=` 与 `context_schema=`；Agent、Model、Tool、Middleware 通过运行时/请求对象读取类型化 context；底层映射 freegraph `RunConfig.context` / context 通道，与 State、`configurable` 职责分离，不把 context 塞进 State。
- **State / AgentState（Q34）**：提供与 freegraph 状态 schema / `MessagesState` 兼容的最小默认 `AgentState`（至少含 `messages`，可按需含少量标准键如 `structured_response` / `todo`）；支持用户 `state_schema=` 覆盖扩展与 middleware 追加字段；State 键只允许可序列化数据，Model/Tool/Middleware/context 等运行时依赖不放入 State。
- **流式 API（Q35）**：底层完全复用 freegraph `stream` / `astream`，不重写流式运行时；`create_agent` 返回的编译图可直接使用 freegraph 原生流式能力；freechain 在 Agent/Model 调用层提供 LangChain 风格 `stream` / `astream` 兼容入口与事件格式映射；`stream_mode` 优先沿用 freegraph 模式集，差异记录在 `COMPAT.md`。
- **差异优先级与 HITL（Q36）**：freegraph 与上游存在差异（`DIFF` / `STRICTER`）时，**以 freegraph 契约与行为为准**（上游只是参考，freegraph 是命根子）；freechain 在上层做兼容包装并在 `COMPAT.md` 登记差异与理由；v1 必须实现 HITL，底层使用 freegraph `interrupt` / `Command(resume=)` / checkpointer，并提供 LangChain 风格中间件封装（详见 §7.6）。

---

## 4. 消息体系

### 4.1 消息类型与实现基础（Q37、Q38、Q39、Q40、Q41）

- **复用 freegraph 归约器（Q37）**：freechain 提供 LangChain 兼容的丰富消息类型（`id` / `role` / `content` / `content_blocks` / `tool_calls` 等）；`add_messages` / `MessagesState` / `RemoveMessage` 直接复用或轻量再导出 freegraph 实现，不另写第二套归约逻辑；freechain 消息满足 freegraph 鸭子契约（`.id`、`.tool_calls` 等）。
- **Pydantic 实现 + freegraph 序列化（Q38，方案 B；freegraph 0.0.6 已交付）**：消息类基于 Pydantic v2 BaseModel（属性访问、dict/JSON 构造校验与序列化）；工具 schema 与 structured output 复用同一校验体系；freegraph 保持零 pydantic 依赖、通过 duck-typing 识别 Pydantic 类型；
  - **阻塞已解除（2026-12-20）**：freegraph 0.0.6 已在持久化边界提供通用 duck-typed 序列化/反序列化能力（`TypeCodec` + `SqliteSaver.with_registered_types`）；默认保持纯 JSON 兼容，反序列化受控，不按任意模块路径 import；
  - freechain 接入契约：持久化 Pydantic 消息前，必须通过 `with_registered_types` 显式登记**每个可能被持久化的具体消息类**（freegraph 按 `type(obj)` 精确匹配，父类不自动覆盖子类）；建议使用稳定显式 `type_id`（如 `freechain.message.v1.HumanMessage`）避免重构改名破坏旧快照；
  - 读取端（含新进程、`AsyncSqliteSaver`）必须登记同一组 `type_id`；未登记对象仍按 freegraph 语义显式失败（写入 `TypeError` + 零写入，读取 `ValueError`）；
  - `MemorySaver` 使用 deepcopy、不承担该序列化；`AsyncSqliteSaver` 继承 `SqliteSaver` 的登记能力；
  - 不在 freechain 节点中反复做 dict ↔ Pydantic 转换；对象语义保留在内存 State，转换只在持久化边界发生；
- **v1 消息类型（Q39）**：仅现代核心集合：`SystemMessage`、`HumanMessage`、`AIMessage`、`AIMessageChunk`、`ToolMessage`、`ToolMessageChunk`、`RemoveMessage`；不实现旧式 `ChatMessage` / `FunctionMessage` / Notification 消息类（不做历史包袱）。
- **`content_blocks` 标准（Q40）**：采用 LangChain v1 风格标准内容块，v1 支持 `text`、`reasoning`、`image`、`audio`、`video`、`file`、`tool_call`、`tool_call_chunk`、`invalid_tool_call`、`server_tool_call`、`server_tool_call_chunk`、`server_tool_result`、`refusal`、`citation` 及 `non_standard` 逃生口；先定义统一数据结构与序列化/转换契约，不要求每个 provider 适配器实现全部块；未覆盖块通过 `non_standard` 透传。
- **`content` 与 `content_blocks`（Q41）**：内部以标准化 `content_blocks` 为权威表示；`content` 作为 LangChain 兼容属性/字段保留（字符串或 provider 风格内容），由 `content_blocks` 派生或同步；构造支持任一方向互转，保证往返序列化不丢信息。

### 4.2 归约、工具调用结构与转换（Q42、Q43、Q44、Q45、Q46）

- **`add_messages` 归约语义（Q42）**：完整对齐上游并复用 freegraph `add_messages`（append-only、同 id 替换并撤销删除、无 id 自动赋 uuid、`RemoveMessage` 删除、全删 sentinel、单消息输入等）；freechain 仅在入口/API 边界把 dict、角色消息等消息样表示归一化为消息对象；不改变核心归约语义。
- **与 freegraph 鸭子类型对接（Q43）**：`AIMessage.tool_calls` 使用 OpenAI 风格标准结构（`type="tool_call"` / `name` / `args` / `id`），直接对齐 freegraph 鸭子契约；`AIMessageChunk` 支持 `tool_call_chunks` 用于流式分片拼接；保留 `invalid_tool_calls` 记录解析失败/非法调用，供容错/重试。
- **序列化与格式转换（Q44）**：基于 Pydantic 提供消息与 `dict` / JSON 往返序列化，并配合 freegraph 的 duck-typed serde；提供 `convert_to_messages`、`message_to_dict` / `messages_to_dict` 等价物；提供 OpenAI 兼容格式转换辅助；保证 round-trip 保留 content blocks、tool calls、metadata 不丢。
- **消息工具函数（Q45）**：v1 提供 `trim_messages`、`filter_messages`、`merge_message_runs` 及 Q44 转换辅助；不照搬旧生态/展示类杂项工具。
- **外部消息对象（Q46）**：只接受 freechain 自己定义的消息类型（以及边界归一化后的消息对象）；不接受、不承载 LangChain 系或其他外部消息对象；用户如有外部消息须先通过 `convert_to_messages` 等转换为 freechain 消息；依据：运行期与 LangChain 毫无关系，不承担外部消息兼容承载成本。

---

## 5. 工具系统与工具协议

### 5.1 工具契约、协议与装饰器（Q47、Q48、Q49、Q50）

- **Tool 最小契约（Q47）**：函数式最小契约 + 轻量工具对象——名称、描述、参数 schema、可调用执行入口、返回值/错误约定、可选能力标记；普通函数通过 `@tool` 或轻量包装成为 Tool；不要求继承复杂 `BaseTool` 类层次，符合 freegraph「节点即函数」风格；MCP、Skills、自定义协议等均适配到统一契约。
- **自有最小工具协议 + 外部适配（Q48）**：freechain 定义 protocol/provider 无关的最小 Tool 契约（`@tool` 生成/轻量包装的 Tool 实现统一接口）；`@tool` 是编写**智能体内部工具**的标准入口（普通 Python 函数进程内调用）；MCP、Skills、厂商 function schema、自定义协议作为外部工具来源，通过外部适配器统一转换；核心不绑定任何外部工具协议 SDK；多种来源可在同一 Agent 混用，Agent Loop 只面向统一 Tool 契约。
- **`@tool` 兼容目标（Q49）**：支持 `@tool`、`@tool("name")`、`@tool(name=..., description=..., args_schema=...)` 等常用形式；自动从函数名/docstring/签名与类型注解推导 name/description/schema；支持显式覆盖；不实现 LangChain 冷门历史兼容参数。
- **参数 schema（Q50）**：以 Pydantic 为主——函数类型注解生成 Pydantic schema 并导出 JSON Schema；支持显式 `args_schema`（Pydantic 模型或 JSON Schema）覆盖；调用前运行时校验，失败返回/抛出结构化错误；与 structured output 共用校验体系，不维护第二套 schema 机制。

### 5.2 形态、注入、执行与返回值（Q51、Q52、Q53、Q54、Q55、Q56）

- **v1 工具形态（Q51）**：`@tool` 普通函数、轻量 Tool 对象、MCP 适配器、Skills 适配器、自定义工具协议适配接口；Harness 标准类工具（文件搜索、Shell 等）作为可选内置工具/middleware 提供；不实现 LangChain `BaseTool` / `Runnable` / `ToolKit` 类体系兼容；所有来源统一为 freechain Tool 契约。
- **显式注入（Q52）**：v1 支持注入 `context`、`runtime`（execution info / store / stream writer 等）、`tool_call_id`、`state`、`config`；通过显式标记/类型声明（`InjectedToolArg` / `InjectedToolCallId` / `ToolRuntime` 等价物）自动从模型可见参数 schema 中剔除；注入读取遵循载体分层（context 来自会话上下文，State 只含可序列化数据，运行时对象不进 State）；不实现旧式隐性注入。
- **工具与 freegraph 节点关系（Q53）**：沿用 freegraph `harness/demo/target.py` 形态——模型节点 + 一个**工具协议节点**（`tool_node`），按 `tool_calls` 名称分派并调用多个 Tool；协议节点负责参数校验、注入、错误处理与 ToolMessage 回填；提供轻量 helper 把单个 Tool 包装为 freegraph 节点供自定义图/子图复用；不强制也不自动为每个 Tool 编译独立节点。
- **工具返回值（Q54）**：v1 完整支持 `str`、对象/JSON、多模态 content blocks、`Command`（状态更新 + 路由/控制流）、`return_direct`（直接作为最终返回不再调用模型）；统一归一化为 ToolMessage / State 更新 / 控制信号。
- **工具错误处理（Q55）**：工具异常/参数校验失败默认转换为结构化错误 ToolMessage 返回大模型（工具异常必须让大模型知道，便于调整参数或换策略）；提供严格模式/配置让严重错误直接传播；定义 `ToolException` 等价物与结构化错误载荷；自动重试/降级/次数限制由 middleware 承担，不在工具核心硬编码。
- **同步/异步/流式/边界（Q56）**：支持同步与异步工具；支持流式工具调用参数分片聚合（`tool_call_chunks` → 完整 `tool_calls` 后执行）及可选结果流；工具名冲突在注册/构图阶段显式报错；未知工具、参数解析失败、schema 校验失败默认转为结构化错误 ToolMessage 返回模型（严格模式可抛错），不静默忽略。

### 5.3 工具发现、注册与授权（Q57、Q82）

采用**分层自动发现 + 显式信任边界**，按工具协议特点选择显式/自动加载：

- **Skills 等本地声明式能力**：自动扫描配置好的技能目录，支持热重载/自动刷新，无需重启；
- **本地工具模块/插件**：可从显式配置的目录或声明过的 entry points 自动发现，但默认不扫描整个环境；
- **MCP / 外部服务**：server 配置显式；可懒连接并自动刷新工具列表，但不在 import 或启动阶段隐式连网/起进程；
- **厂商/第三方协议适配器**：显式安装 + 显式配置/注册；
- **发现 ≠ 授权**：自动发现的工具未经授权不得执行；危险工具（Shell/文件系统等）需 allowlist / 权限配置 / HITL 审批；
- 自动加载范围可配置、可关闭，使用缓存/文件监听避免拖慢启动；发现过程不做隐式网络请求或隐式代码副作用。

---

## 6. 模型抽象与 Provider 策略

### 6.1 Model 契约与入口（Q11、Q58、Q59、Q60、Q70）

- **Model 定位（Q11）**：provider 无关的可调用抽象对象，统一调用契约（`invoke` / `stream` / `bind_tools` 及能力声明），隐藏厂商 SDK/接口差异；作为图配置/依赖注入传递，不放入持久化 State；可脱离 Agent 独立使用；Agent 默认模板把「调用 Model」包装为 freegraph 节点。
- **最小核心契约（Q58）**：v1 必须包含 `invoke` / `ainvoke`、`stream` / `astream`、`bind_tools`、结构化输出入口（`with_structured_output` 等价物或等价参数）、基本模型标识与能力声明；`batch` / `abatch` 可默认实现或后续增强。
- **与 LangChain BaseChatModel 对齐（Q59）**：核心公开方法尽量同名同签名；freechain 用自己的轻量基类/协议与适配层实现，不照搬内部配置、回调、序列化、继承体系；Model 必须可脱离 Agent 独立使用。
- **`init_chat_model` 等价入口（Q60）**：提供 `freechain.chat_models.init_chat_model`；兼容核心参数 `model`（含 `provider:model`）、`model_provider`、常用 `configurable_fields`、`**kwargs`；解析走显式 provider 注册表与内置通用 OpenAI-compatible 适配器；未注册/未安装 provider 给清晰错误，不自动安装、不隐式联网。
- **能力声明与结构化输出（Q70）**：提供 model profile / 能力声明（模型元数据、适配器声明或用户覆盖；覆盖 tools / streaming / vision / reasoning / structured output / 上下文窗口等）；结构化输出同时支持 provider 原生策略与 tool-calling 策略（可按能力自动选择或显式指定），配套 schema 校验、结构化错误类型与重试钩子；通用 JSON 解析仅可选回退，非主路径。

### 6.2 Provider 注册、适配器与版本（Q61、Q62、Q63、Q64、Q65、Q67）

- **注册与解析（Q61）**：显式注册表 + 直接传模型实例 + 核心内置通用 OpenAI-compatible 适配器；提供 `register_chat_model` 风格注册 API；`init_chat_model` 按 provider 名/前缀解析；`create_agent` 等支持直接传 Model 实例；可选插件发现仅在显式配置的可信范围内启用；缺失/未注册 provider 清晰报错，不自动安装、不隐式联网。
- **内置 provider 预设（Q62）**：不做 LangChain 式「provider 名 → 外部包/SDK」映射表；核心仅内置很小的通用 OpenAI-compatible provider 预设表（常见前缀 → 通用适配器与默认 base_url/配置风格），不绑定任何厂商 SDK；原生协议或新 provider 通过显式注册适配器扩展。
- **适配器归属（Q63）**：
  - 通用 OpenAI-compatible HTTP 适配器内置 freechain（零厂商 SDK 依赖，默认适配器）；
  - 原生协议薄适配器（Anthropic、Gemini 等）若实现小且覆盖稳定核心，可作为 freechain 内零 SDK 直接 HTTP 子模块按需懒加载；否则外置或用户/第三方实现；
  - 基于厂商官方 SDK 的适配器不内置 core，由外置适配器或用户代码实现；
  - 不强制新开 `freeprovider-*` PyPI 项目系列，保持只用 freegraph / freechain 两个项目运作。
- **适配器契约与测试（Q64）**：定义稳定 provider adapter 契约/协议版本；适配器声明兼容 `freechain` 版本范围、能力清单（tools/streaming/structured output/vision 等）、外部 SDK 版本约束；freechain 提供 conformance 测试夹具/模板供适配器复用；核心用 fake model 测试，真实 API 冒烟留适配器侧。
- **厂商 SDK 边界（Q65）**：freechain 本体零厂商 SDK——基础依赖与官方 extras 均不含任何厂商 SDK；基于官方 SDK 的适配器一律外部包/用户代码；freechain 只自带零 SDK 通用 OpenAI-compatible HTTP 适配器与按需直接 HTTP 薄原生适配器；不以 optional extra 形式把厂商 SDK 重新引入本体。
- **适配器版本策略（Q67）**：外置 SDK 适配器与原生薄适配器各自独立版本、自行声明依赖范围/支持的 SDK 版本，允许用户 pin；适配器 CI 测最低 + 最新支持版本或复用 conformance 套件；freechain 核心只承诺 provider 契约与 semver 稳定性，不跟随厂商 SDK 发版（SDK 更新频率约每周/每月）。

### 6.3 凭据、零出站、字段保留与错误（Q66、Q68、Q69）

- **凭据显式传入（Q66）**：API key、base_url、headers、组织 ID 等一律通过构造参数或显式配置对象传入；freechain 核心与所有适配器不得读取任何环境变量（含 `OPENAI_API_KEY` 等）；无「检测到 env/key 自动启用 tracing 或改变行为」的隐式逻辑；用户需要环境变量时在应用代码中自行读取后显式传入。
- **零出站边界（Q68）**：freechain 自身在 import、构造模型/工具、配置、schema 校验、凭据检查、工具发现等非调用阶段一律不出网；仅在用户显式调用模型/工具 API（`invoke` / `stream` / `ainvoke` / `astream`，或显式列模型/测试连接 API）时才允许对应网络请求；不内置 telemetry、更新检查、默认远程端点或隐式发现请求；通过 socket 监测门禁（只观测不阻断 + 调用栈归因）与静态扫描保证核心不主动出站。
- **厂商特有字段与原始响应（Q69）**：厂商特有字段/内容块放入 `response_metadata` 或标准 `non_standard` 内容块，不随意丢弃，也不为单厂商新增核心字段；提供显式原始响应访问方式；定义统一模型错误族（认证、限流、超时、上下文超限、内容拒绝、工具调用错误、服务端错误、未知错误等），映射常见错误并保留 `__cause__` / 原始状态码 / 原始响应元数据。

---

## 7. Agent Loop、Goal 与 Middleware

### 7.1 Agent 形态与 `create_agent`（Q20、Q74、Q75）

- **Agent 形态（Q20）**：基于 freegraph 的预置图/模板工厂（`create_agent` 等价入口）——接收 model、tools、middleware、checkpointer、store、context 等配置，组装 ReAct loop 并编译返回图；不另设独立 Agent 运行时类；图本身是可执行对象，用户可继续用 freegraph API 定制节点/边、挂 middleware，或作为子图嵌入更大工作流；其他智能体类型不内置模板。
- **入口（Q74）**：提供 `freechain.agents.create_agent` 同名入口，核心参数对齐 LangChain v1；返回 freegraph 编译图；默认装配强制 Goal 插件/middleware（Q71–Q73），保留定制/替换扩展点。
- **参数兼容范围（Q75）**：支持完整核心参数集——`model`、`tools`、`system_prompt`、`middleware`、`response_format`、`state_schema`、`context_schema`、`checkpointer`、`store`、`interrupt_before`、`interrupt_after`、`debug`、`name`、`cache`、`transformers`；语义尽量对齐 LangChain v1；复杂项（`cache` / `transformers` 等）可内部简化实现但保持接口兼容；额外支持 Goal 配置/默认装配；未支持参数给明确校验错误。

### 7.2 双层 Agent Loop：内层 ReAct + 强制 Goal（Q71、Q72、Q73、Q76）

- **内层 LLM-Tool ReAct Loop（Q71）**：`model → tool_calls → tool result → model ...`；无 `tool_calls` 时模型准备结束当前 turn；
- **目标来源**：默认将用户当前请求自动作为目标；显式 goal（如 `/goal` 机制）可覆盖/替换目标；
- **外层强制 Goal 插件**：强制启用；仅在模型准备结束（无 `tool_calls` / idle 边界）时触发 Goal Reviewer，不在每个 step 判定；
- **判定输出**：`done` / `continue` / `blocked` / `paused` / `wait`；reviewer 是独立模型调用，只看会话证据（工具结果、命令输出、文件内容等），不轻信 assistant 自称完成；
- **continue 行为**：向同一执行注入 synthetic continuation 消息（附未完成原因/下一步建议）继续内层循环；
- **护栏**：最大轮数、连续无进展上限、等待后台任务超时、用户 stop 优先、必要证据要求；
- **统一决策管线（Q72）**：idle 边界按固定顺序执行 stop/continue hooks；默认 Goal Reviewer 可由用户替换为自定义 reviewer/judge/验收器；middleware 可在默认判定前后注册 hook 进行 veto/override/补充原因；所有判定经过统一仲裁顺序；全局护栏独立于单个 middleware，不能被单个 hook 绕过；
- **默认 Reviewer 实现（Q73）**：v1 内置默认 Goal Reviewer：独立模型调用 + 结构化输出 verdict（含 `reason` / 可选 `next_step`）；基于会话证据判断；对会话内容与 objective 做防 prompt injection 隔离；用户可替换为自定义 judge / 规则验收器或与默认 reviewer 组合；测试/lint/脚本等硬验收可作为自定义 judge/middleware 补充；
- **参考来源**：OpenCode 实测结构（`packages/core/src/plugin/goal.ts`、`packages/core/src/session/runner/llm.ts`、`runner/step.ts`、`plugin/goal/*.txt`），但本项目 Goal 为强制加载。
- **图映射（Q76）**：默认拓扑基于 freegraph `StateGraph`：`START → model_node →（有 tool_calls 时）tool_node → model_node → … → END / idle 边界`；Goal 判定在模型准备结束的 idle 边界运行；`tool_node` 为工具协议节点，按 `tool_calls` 名称分派多个工具，支持并行/批量执行；`create_agent` 返回编译图可改图/挂 middleware/作子图；其他智能体类型 / Multi-Agent 不内置模板。

### 7.3 Middleware 模型（Q21、Q77）

- **框架级横切/插件抽象**：Middleware 定位为 freechain 级插件机制，而非仅 Agent 内部钩子；首先服务 Agent 主干（Model/Tool 调用前后、Agent 生命周期 hooks）；同时提供对普通 freegraph 图节点与独立 Model/Tool 调用的包装/适配入口；底层通过 freegraph 公开 API 与包装器实现，不侵入、不 monkeypatch 内核。
- **双轨执行模型（Q77，对齐 LangChain 实际设计）**：
  - **节点轨**：`before_agent` / `before_model` / `after_model` / `after_agent` 等生命周期钩子可编译为 freegraph 节点（或等价显式图步骤），参与图执行顺序、可流式观测、可持久化；
  - **包装轨**：`wrap_model_call` / `wrap_tool_call` 作为调用包装器，不新增图节点，按注册顺序嵌套包裹模型/工具执行；
  - Middleware 可声明 `state_schema` 字段、注入工具、修改 prompt/请求/响应/State；
  - Goal / stop-continue 通过 idle 边界 hook / 决策管线实现，不强制变成普通图节点；
  - 统一规定执行顺序、短路、异常隔离、同步/异步行为。

### 7.4 Middleware 接口、顺序与复用（Q78、Q79、Q80、Q82）

- **钩子与能力（Q78）**：钩子集合 `before_agent`、`before_model`、`wrap_model_call`、`wrap_tool_call`、`after_model`、`after_agent`、`dynamic_prompt` 及 Goal/stop-continue 决策管线钩子；能读写可序列化 State、读取 Context、声明 State 字段、注入/过滤工具、修改 prompt/messages/model 请求、包裹/重试/短路模型与工具调用、返回控制信号（提前结束/继续/重试/替换模型或工具）；不得绕过全局护栏（max rounds/stalls/user stop），不得直接操作 freegraph 内部/私有 State，不得做隐式网络请求或环境变量读取；异常隔离规则明确。
- **顺序与生命周期（Q79）**：注册列表决定确定性洋葱顺序——`before_*` 正序、`after_*` 逆序、`wrap_*` 由外到内嵌套；不做隐式优先级；短路/提前终止/重试/替换模型或工具通过显式控制信号；普通异常默认沿链传播，middleware 可显式捕获/降级，不静默吞错；支持同步/异步 middleware；注册以显式传入/注册为主，可选从显式配置可信目录/entry points 自动发现（符合 Q57），不在启动时隐式联网或扫描整个环境。
- **普通图/独立调用复用（Q80）**：提供统一 middleware 核心引擎；Agent 模板自动应用；普通 freegraph 节点通过节点包装器、独立 Model/Tool 调用通过调用包装器复用；Agent 专属 hooks 只在 Agent 场景生效；底层只通过 freegraph 公开 API/包装器实现，不 monkeypatch 内核。
- **插件发现与加载（Q82，用户可插拔）**：内置 Middleware 与用户插件遵循同一套 Middleware 契约（hooks、state_schema、tools、stop/continue 等）；注册/启用以显式配置为主（`create_agent(middleware=[...])` 或配置文件列出插件并指定顺序/参数/启停）；仅在用户显式配置的可信目录/entry points/已安装插件列表内自动发现，默认不扫描整个环境、不自动联网拉插件；发现顺序确定、加载错误显式报错、记录来源与配置；Skills 等声明式插件可按 Q57 自动热重载；发现 ≠ 授权，危险能力仍需 allowlist/权限/HITL。

### 7.5 内置 Middleware 与高级 Harness 能力边界（Q81、Q84）

**v1 内置 Middleware（精选刚需集合，避免复刻 LangChain 全家桶）**：

- 核心/强制：Goal（强制加载）、HITL/审批、Summarization、PII 脱敏；
- 可靠性：Model Retry、Tool Retry、Model Fallback、Model/Tool Call Limit；
- Harness 标准组件：TodoList/Planning、Subagent、FileSearch/ToolSearch；
- 明确不做/后置（扩展插件或后续版本）：Shell 沙箱策略、AutoMode、ModelRefusal 专有处理、ProviderToolSearch/各厂商专属 middleware、ToolEmulator 等；
- 通过统一 Middleware 协议保留扩展空间。

**高级 Harness/Runtime 能力 v1 边界（Q84）**：

- **v1 内置（以 Middleware / Tool / Plugin 形式，不写死进核心）**：Store 透传访问（`runtime.store`）、TodoList/Planning、Subagent、FileSearch、ToolSearch、MCP 适配器、Skills 适配器；
- **可选基础工具**：Shell 工具作为可选工具，默认关闭，需 allowlist / 权限授权 / HITL 审批；不内置 Shell 沙箱策略变体；
- **明确不内置**：RAG / embeddings / vectorstores / Retrieval / Indexes、独立 Memory 类、Multi-Agent 编排模板、Provider 专属能力、AutoMode、ToolEmulator 等；
- 所有能力通过统一 Tool / Middleware 接口提供，保持可插拔扩展点。

### 7.6 HITL 与 freegraph 原语协作（Q36、Q83）

- 提供 `HumanInTheLoopMiddleware`（Q81 内置），在 `wrap_tool_call` 层按工具名/规则拦截敏感工具调用，调用 freegraph `interrupt(payload)` 挂起执行；
- interrupt payload 包含 tool_call_id、工具名、参数、可审批选项等；
- 必须挂 checkpointer（无 checkpointer 时显式报错，对齐 freegraph C17）；
- 恢复通过 `Command(resume=...)`，支持 `approve` / `edit` / `reject` 等决策，按 `tool_call_id` 映射并回填修改后的参数或拒绝原因；
- 审批中间状态/状态修改/超时策略通过 freegraph State/checkpoint/流式事件处理，不另建外部审批队列；用户 stop 优先，超时可按策略暂停/拒绝/继续。

---

## 8. 依赖、Python、许可证与运行环境

### 8.1 基础依赖与禁止项（Q65、Q85、Q86、Q89）

- **基础依赖**：`freegraph>=0.0.6,<0.1` + `pydantic>=2,<3` + `httpx>=0.27,<1` + `anyio>=4,<5`（Q89 更新 Q85：`httpx`/`anyio` 用于异步调用、SSE/流式 HTTP 与 OpenAI-compatible 适配器；Q38 增量将 freegraph 最低版本提升至 0.0.6）；
- **零厂商 SDK**（Q65）：基础依赖与官方 extras 均不含任何厂商 SDK；SDK 版适配器仅外部包/用户代码；freechain 只自带零 SDK 通用 HTTP 适配器与按需直接 HTTP 薄原生适配器；
- **LangChain 系禁令（Q86）**：发行依赖、extras、源码 import（含 `try: import` / `importlib` 可选导入）均不得出现 `langchain*` / `langgraph*` / `langsmith` / `deepagents`；差分测试上游仅允许放 PEP 735 `[dependency-groups]`（如 dev/differential），固定版本、不进入 `Requires-Dist`，未安装时 skip 而非失败；CI 必须包含依赖闭包检查与隔离 venv 导入检查；
- **optional extras**：其他 optional extras 准入需审核许可证、传递闭包、维护与可移除机制；所有网络调用遵循 Q68「显式调用才出网」。

### 8.2 Python、许可证与商标（Q87、Q88）

- **Python 基线**：`requires-python = ">=3.11"`（对齐 freegraph）；支持 Linux / macOS / Windows（x86_64/arm64）；CI 最低档 3.11 跑全量测试，最高档（如 3.14）做验证，Linux 跑完整门禁；
- **typing 上限**：源码禁止 3.12+ typing 构件与语法（`TypeAliasType`、`override`、`ReadOnly`、`TypeIs`、PEP 695 `type` 语句等）；
- **许可证白名单**：依赖许可证只允许 `{MIT, Apache-2.0, BSD-2/3, PSF}`；禁止 MPL-2.0、Elastic-2.0、AGPL、SSPL、BUSL 等；新增依赖须审核许可证与传递闭包并纳入 CI 扫描；借鉴/复制第三方代码/文档时登记来源与许可证，必要时维护 `THIRD_PARTY_NOTICES`；
- **独立实现与商标**：README/文档保留「独立实现、非 LangChain Inc. 产品」声明；不得使用 LangChain / LangSmith / langgraph 等商标、logo、品牌色或官方文案；不内嵌 Elastic-2.0 组件。

### 8.3 运行环境行为红线与安全边界（Q90）

- 核心与适配器不得隐式读取环境变量、不得内置 telemetry/更新检查/后台网络请求；不阻断或限制用户代码自己的网络访问；
- import、构造模型/工具、配置、schema 校验、凭据格式校验阶段不出网、不写文件；
- 只有用户显式调用模型/工具 API（或显式测试连接/列模型等 API）时才允许网络请求；
- 凭据通过显式参数/配置传入，不落盘、不进入 State/log/trace；HTTP 适配器支持显式 base_url/headers，避免自动重定向到未知主机或泄露凭据；
- 危险能力（Shell/文件系统/内网访问等）必须显式工具 + allowlist/权限/HITL 审批；SSRF/本地文件访问控制由可选安全策略/middleware 实现，核心不偷偷拦截用户代码。

---

## 9. 测试、CI 与发布

### 9.1 测试策略与差分测试（Q91、Q92、Q95）

- **离线优先分层（Q91）**：
  - 单元测试：纯函数、消息、schema、工具校验、序列化、middleware/Goal 状态机等；
  - 契约测试：fake model / mock HTTP / 录制回放，离线验证 Agent Loop、工具调用、流式、HITL、checkpoint、Goal 判定等；
  - 差分测试：上游 LangChain/LangGraph 放测试依赖组、固定版本、同场景对跑，沿用 `SAME` / `STRICTER` / `DIFF` 三态与偏离登记；
  - 集成 / live 冒烟测试：仅外置适配器或显式启用环境运行，凭据由用户/CI secret 显式传入；
  - 核心 CI 禁止真实网络与真实 API key，并用 socket 门禁保护。
- **差分测试设计（Q92）**：仅对双方都实现的 v1 核心 API/行为（messages、工具、模型调用与初始化、Agent Loop、Middleware 行为、structured output、serialization 等）建立差分场景；已明确删除的 LangChain 旧概念（Chain、LCEL、Prompt 模板、Memory 类、Output Parser、RAG/Retrievers 等）不做差分，仅 `COMPAT.md` 登记「不做」及理由；上游 `langchain` / `langchain-core` 锁定在测试依赖组固定版本，升级须重新核实行为锚点与文档；差分判词沿用三态并与偏离登记逐字一致；freegraph 与上游有差异时以 freegraph 契约为准并登记 `DIFF` / `STRICTER` 及理由。
- **架构能力夹具与 conformance（Q95）**：核心提供 fake provider / fake model、mock 工具服务器（in-process / stdio / HTTP 模拟 MCP/Skills）与录制回放夹具；为 Middleware、Goal 判定管线、工具协议、Agent Loop 提供契约测试模板，外置 provider/tool 适配器复用同一 conformance 套件；与 freegraph 集成测试固定验证版本（`>=0.0.6,<0.1`），隔离环境运行核心契约场景（checkpoint/time-travel/HITL/stream）；实时外部服务测试仅适配器侧或显式启用冒烟测试，不进核心 CI。

### 9.2 CI 门禁与运行矩阵（Q93）

- 依赖闭包检查：递归展开 `Requires-Dist`（含 extras），校验基础依赖白名单与禁止 `langchain*` / `langgraph*` / `langsmith` / `deepagents`；
- 隔离 venv import 检查：只装 freechain 基础包，`import freechain` 后 `sys.modules` 不得出现被禁模块/厂商 SDK；
- 零出站门禁：socket 监测夹具（只观测不阻断 + 调用栈归因）+ 静态扫描网络调用；
- 环境变量读取扫描：禁止隐式读取环境变量及 `LANGSMITH_*` 等；
- 打包纯度：wheel/sdist 仅含白名单文件，保留 `py.typed`；
- 许可证扫描：依赖许可证均在白名单内；
- typing 上限检查：AST 扫描禁止 3.12+ typing 构件/语法；
- 类型检查、lint/formatter 与测试矩阵：Linux/macOS/Windows × Python 3.11（全量）+ 3.14（验证）；Linux 跑完整重门禁。

### 9.3 发布流程与版本策略（Q94）

- **发布前置红线：全绿才发布（发起者 2026-12-23 确认）**：只有 CI 全部门禁全绿
  （含全部 OS × Python 矩阵 cell）才允许创建 GitHub Release / 发布 PyPI。矩阵 cell
  因基础设施原因（runner 排队 / 分配失败 / 平台事故）未绿时，必须重试（rerun 失败
  job）或修复 CI 配置直至全绿；**不接受带红发布，不接受「注明例外后发布」**。
  runner 调度死结允许的实现级对策：pin 显式镜像标签（矩阵的 OS × Python 覆盖不变）。
- 采用 SemVer 风格：0.x 阶段 API 可演进但有 changelog/迁移说明；明确 1.0 晋级标准（核心 public API 稳定、兼容矩阵与契约测试覆盖、文档完备、无已知阻断缺陷）；
- 保留现有 `publish.yml` 与 PyPI Trusted Publishing 配置，不修改 workflow 文件名；
- wheel/sdist 只包含 `src/freechain`、README、LICENSE、pyproject、`py.typed` 等必要文件；测试/harness/specs/开发文档不进入发行包，并用纯度门禁断言；
- 维护 `CHANGELOG.md` 与 COMPAT/迁移说明；README 的占位版声明在真正具备相应能力前不得删除，能力实现后按发布版本更新现状并保留历史说明。

---

## 10. 当前前置阻塞与下一步

- **Q38 阻塞项已关闭（2026-12-20）**：freegraph 0.0.6 已交付通用 duck-typed 持久化序列化并发布到 PyPI；freechain 恢复开发，接入规则见 §4.1 Q38。
- 首个里程碑按 §0.5 与 Q6 执行；所有决策变更走 §0.1、§0.3 的审批流程。
