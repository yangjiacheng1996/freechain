# 从 LangChain 迁移

**简体中文** · [English](../en/migration.md)

freechain 运行期与 LangChain **毫无关系**（零依赖、不承载其对象），但 v1 范围内
公开符号尽量同名同签名、关键行为等价，迁移以「改 import + 换模型初始化」为主。

## 迁移速查

| LangChain | freechain | 备注 |
|---|---|---|
| `from langchain.agents import create_agent` | `from freechain.agents import create_agent` | 核心参数对齐 v1 |
| `from langchain_core.tools import tool` | `from freechain.tools import tool` | 推导规则一致 |
| `from langchain.chat_models import init_chat_model` | `from freechain.chat_models import init_chat_model` | 需显式 provider / api_key |
| `from langchain_core.messages import ...` | `from freechain.messages import ...` | 归约器复用 freegraph |
| `from langchain.agents.middleware import ...` | `from freechain.agents.middleware import ...` | 内置中间件同名同参为主 |
| LangGraph checkpointer | freegraph `MemorySaver` / `SqliteSaver` | `config={"configurable": {"thread_id": ...}}` |
| `interrupt()` / `Command(resume=)` | `freegraph.graph.interrupt` / `freegraph.contracts.Command` | HITL 中间件同名 |

## 不能直接迁的

- **LangChain 系对象不承载**：外部消息 / 工具先转换
  （`convert_to_messages` / 适配器归一到 `Tool`）；
- 旧概念不存在：Chain API / LCEL / `Runnable` / Prompt 模板类族 / Memory 类 /
  Output Parsers / RAG 抽象（§2.3 / §1.4 明确不做）；对应能力用
  middleware / tools / nodes 组合替代；
- 厂商 SDK 适配器不内置：用 OpenAI-compatible 适配器或外置适配器归一契约；
- 行为差异以 `COMPAT.md` 为准（SAME / STRICTER / DIFF 逐符号登记；
  freegraph 与上游差异以 freegraph 契约为准）。

## 迁移验证

1. 对照 [`COMPAT.md`](../../COMPAT.md) 检查用到的符号判词；
2. 跑差分场景确认重叠行为（`uv run pytest tests/differential`）；
3. 用 `FakeChatModel` 回放既有测试响应序列验证 Agent 循环行为。

## AI 辅助迁移提示

接口命名与 LangChain v1 对齐 + 单一入口 `create_agent` + 自解释错误信息，使
AI 生成的 LangChain 风格代码大概率直接可用；差异处（如 freechain 强制 Goal、
中间件按需节点编译）会在错误信息或文档中显式提示。

相关：[index](index.md) · [`COMPAT.md`](../../COMPAT.md)