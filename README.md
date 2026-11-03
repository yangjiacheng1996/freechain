# freechain

> **⚠️ 状态：v0.0.1 是「占位版」（name-reservation placeholder），框架层尚未实现。**
>
> 本次发布**只为在 PyPI 上锁定 `freechain` 这个发行名**（发行名 = 导入名）。
> 目前 `import freechain` 只会返回一个版本号，**没有任何 LangChain 能力**——
> 请勿用于生产，也不要把它当作 LangChain 的可用替代品。

freechain，a complete free LangChain with no account ，no license key .

**English:** FreeChain is a fully account-free replacement for LangChain —
build agent applications without LangSmith accounts, API keys or license keys.

## 路线图与契约来源

freechain 是 **freegraph** 的姊妹项目，负责 Framework 层（模型抽象 / 工具 / 消息体系 / agent 装配）。

| 项 | 内容 |
|---|---|
| 上游内核 | [**freegraph**](https://github.com/freegraph) —— 图运行内核（Runtime 层）：状态模型 / 节点 / 边与路由 / 运行时 / 可观测 |
| 唯一接口依据 | **C1–C26 内核最小契约**，权威来源：`freegraph/harness/reports/Q8-图运行时最小契约.md` §3.4（**编号以该表为准，MUST NOT 擅自增删**） |
| 同步副本 | `freegraph/harness/proposals/立项书.md` §5.3 |
| 状态 | **尚未开工**。freegraph 的 32 个 Phase 全部完成、契约冻结后方可启动 |

## 承接的六项适配职责（由 Q8 契约清单推出）

1. 提供 `freechain.messages` 消息类型与 `add_messages` 等价归约器；
2. 提供 `freechain.tools` 的 `@tool`；
3. 提供 `freechain.chat_models` 的 provider 抽象与 `init_chat_model` 等价物；
4. 把 `AnyMessage` 映射到 freegraph 的鸭子类型契约（`tool_calls` 结构）；
5. 把 `RunnableConfig` 映射为 freegraph 的 `RunConfig`（只保留 `thread_id` / `metadata` / `tags`）；
6. 把 `langchain` 系消息 / 工具对象**原样承载**给内核，不做强制转换。

## 红线（与 freegraph 同源）

- 依赖闭包无 `langsmith` / `langchain*` / `langgraph*`；
- 自身不读任何环境变量、不主动出网，**且不阻断用户代码出网**；
- 不与 LangChain 共存——freechain 是**替代**，不是共存。

详见 `freegraph/.specify/memory/constitution.md`（v1.1.0，原则 I / II / VII / IX）。
