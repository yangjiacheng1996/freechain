# Quickstart

**简体中文** · [English](../en/quickstart.md)

> 目标：五分钟跑通「离线零密钥」与「真实模型」两条路径。全程不读源码。

## 1. 安装

```bash
# Python >= 3.11
uv sync                      # 仓库内开发
# 或
pip install freegraph pydantic httpx anyio   # 基础依赖仅这四个（零厂商 SDK）
```

> `freechain` 已在 PyPI 发布：`0.0.1` 为发行名占位版，`0.1.0` 已 yank，
> **`0.1.1` 为当前可用版本**（`pip install freechain`）。

## 2. 离线跑通（零密钥，CI 同款）

```python
from freechain.agents import create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import tool


@tool
def get_weather(city: str) -> str:
    """Return the weather for a city."""
    return f"{city}: sunny"


# 回放式假模型：先调用工具，再给最终答案
model = FakeChatModel(
    [
        AIMessage(
            content="", tool_calls=[{"id": "1", "name": "get_weather", "args": {"city": "Beijing"}}]
        ),
        AIMessage(content="Beijing is sunny"),
    ]
)

agent = create_agent(model, [get_weather])
result = agent.invoke({"messages": [HumanMessage("北京天气？")]})
print(result["messages"][-1].content)  # Beijing is sunny
```

运行仓库示例（同样的闭环 + checkpoint 双轮记忆）：

```bash
uv run python examples/quickstart.py        # M1 主干巡演
uv run python examples/middleware_tour.py   # M3 中间件巡演
```

## 3. 真实模型（凭据显式传入）

```python
from freechain.agents import create_agent
from freechain.chat_models import init_chat_model
from freechain.tools import tool


@tool
def get_weather(city: str) -> str:
    """Return the weather for a city."""
    return f"{city}: sunny"


model = init_chat_model("deepseek:deepseek-flash", api_key="sk-...")
# minimax：init_chat_model("minimax:MiniMax-M4", api_key="sk-...")

agent = create_agent(model, [get_weather])
print(agent.invoke({"messages": [{"role": "user", "content": "北京天气？"}]}))
```

**凭据红线**：freechain 绝不读取环境变量；`api_key` / `base_url` / `headers`
必须显式传参。无凭据时不会有任何隐式网络行为。

## 3.5 常见坑：脚本不要叫 freechain.py

Python 会把脚本所在目录放进 `sys.path[0]`。若脚本文件名为 `freechain.py`，
`import freechain` 会命中**脚本自身**（模块而非包），遮蔽已安装的 wheel，报：

```
ModuleNotFoundError: No module named 'freechain.agents'; 'freechain' is not a package
```

（同理适用于任何与包同名的脚本：`pydantic.py`、`httpx.py` …）。给脚本换个名字
（如 `run_agent.py`）即可；验证安装是否完好可在任意其他目录执行：
`python -c "import freechain; print(freechain.__version__)"`。

## 4. 加上可靠性与治理（可选，按需挂中间件）

```python
from freegraph.persistence import MemorySaver

from freechain.agents import create_agent
from freechain.agents.middleware import (
    HumanInTheLoopMiddleware,
    ModelRetryMiddleware,
    PIIMiddleware,
)

agent = create_agent(
    model,
    [get_weather, delete_file],
    middleware=[
        ModelRetryMiddleware(max_retries=2),  # 模型调用失败自动重试
        PIIMiddleware("email", strategy="redact"),  # 邮箱脱敏
        HumanInTheLoopMiddleware({"delete_file": True}),  # 删除前人工审批
    ],
    checkpointer=MemorySaver(),  # HITL 中断恢复需要 checkpointer
)
```

每个中间件的能力、选项与坑，见 [Harness 能力篇](harness/index.md)。

## 5. 下一步

- 想知道每个能力的细节：[概念篇](index.md#概念篇concepts) / [Harness 篇](index.md#harness-能力篇harness)
- 想从 LangChain 迁移：[迁移指南](migration.md)
- 想知道和 LangChain 行为差异：[`COMPAT.md`](../../COMPAT.md)