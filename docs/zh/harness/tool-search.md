# 工具搜索与选择

**简体中文** · [English](../../en/harness/tool-search.md)

工具目录太大塞不进模型上下文时，两种客户端侧方案：

## ToolSearchMiddleware（BM25 检索 + 懒加载）

```python
from freechain.agents.middleware import ToolSearchMiddleware

agent = create_agent(
    model,
    [tool_a, tool_b, tool_c, ...],
    middleware=[ToolSearchMiddleware(searchable_tools=["tool_a", "tool_b"], max_results=5)],
)
```

- 初始只绑定 `tool_search` + always-visible 工具；
- 模型调用 `tool_search(query)` → BM25（工具名 / 描述 / 参数名）排序，命中名写入
  State 键 `tool_search_loaded`，**后续模型调用自动绑定**这些工具；
- `searchable_tools` 指定可搜索集合；未列入的工具恒可见（always-visible）；
  `always_loaded` 可显式恒可见；缺失 / 重叠名单显式 `ValueError`；
- 自定义排序器：传 `retriever=`（实现 `retrieve(query, tools, runtime)`）；
  内置 `BM25ToolRetriever` 为纯 Python，无 embeddings / vector store（§1.4）。

## LLMToolSelectorMiddleware（LLM 挑选）

```python
from freechain.agents.middleware import LLMToolSelectorMiddleware

agent = create_agent(
    model,
    many_tools,
    middleware=[LLMToolSelectorMiddleware(max_tools=8, always_include=["final_answer"])],
)
```

- 每次模型调用前，用选择模型（缺省主模型，可 `model=` 指定小模型）按最新用户
  消息挑选相关工具；
- 选择模型声明结构化输出能力时走 structured output（enum schema），否则回退
  JSON 提示解析（离线 FakeChatModel 亦可用）；
- `max_retries` / `on_parsing_failure`（error / none / all / 名单 / callable）
  控制畸形响应行为；非法工具名显式 `ValueError`。

## 预装配工厂

```python
from freechain.agents import create_harness_agent

agent = create_harness_agent(
    model,
    root_path="./workspace",  # 提供后才启用文件 / 搜索组件
    skills_dirs=["./skills"],
    subagents=[...],
    memory_namespace=("app",),
    store=InMemoryStore(),
)
```

按显式选项装配 Todo / FileSearch / Filesystem / Skills / SubAgent / Memory，
用户 middleware 追加其后，其余 kwargs 透传 `create_agent`。

## 选型

| 场景 | 用 |
|---|---|
| 工具目录大、查询词明确 | ToolSearch（零额外模型调用） |
| 工具语义复杂、愿意花一次选择调用 | LLMToolSelector |
| 两者叠加 | 可以（先 search 缩小目录，再 select） |

相关：[middleware 机制](../concepts/middleware.md) · [tools](../concepts/tools.md)