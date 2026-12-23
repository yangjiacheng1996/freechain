# 工具（Tools）

**简体中文** · [English](../../en/concepts/tools.md)

工具是模型可调用的能力单元。freechain 用**轻量 `Tool` 对象 + `@tool` 装饰器**，
不设 `BaseTool` 类层次；外部来源（MCP / Skills / 厂商 schema）经适配器归一到
同一契约。

## 定义工具

```python
from freechain.tools import tool


@tool
def get_weather(city: str) -> str:
    """Return the weather for a city."""  # docstring 即模型可见描述
    return f"{city}: sunny"
```

- name / description 从函数名与 docstring 推导；`@tool("name")` /
  `@tool(name=..., description=..., args_schema=..., return_direct=...)` 显式覆盖；
- 参数 schema 由类型注解 + Pydantic 推导（调用前运行时校验，失败转结构化错误）；
- `async def` 工具自动进入异步图路径。

## 注入运行时值（不进模型可见 schema）

```python
from typing import Annotated
from freechain.tools import InjectedToolCallId, ToolRuntime


@tool
def audit(msg: str, runtime: ToolRuntime, tool_call_id: Annotated[str, InjectedToolCallId]) -> str:
    """Audit a message."""
    ...  # runtime.state / context / store / tool_call_id 均可用
```

## 返回值形态

| 返回 | 行为 |
|---|---|
| `str` / JSON 对象 | 序列化为 `ToolMessage.content` |
| `ToolMessage` | 直通（`tool_call_id` 重绑到派发调用） |
| `Command(update=..., goto=...)` | update 并入状态，goto 参与路由 |
| 抛异常 / `ToolException` | 默认转 `status="error"` 的 `ToolMessage` 给模型；`strict_tool_errors=True` 时传播 |
| `return_direct=True` | 工具结果即最终答案，不再回模型 |

## 工具执行位置

工具**始终由 Tool Node 派发执行**（读最后一条 `AIMessage` 的未应答 tool_calls，
按名分派）；middleware 的 `wrap_tool_call` 在每次调用外层包裹（重试 / 审批 /
脱敏都挂这里）。Shell / 文件 / 记忆等「中间件注入的工具」同样走 Tool Node。

## 坑

- 工具名在 agent 内必须唯一（构图期检查）；
- 参数校验失败是**模型可见错误**，不是崩溃（Q55）；
- 外部消息 / 工具对象不直接承载：先 `convert_to_messages` / 适配器转换。

相关：[消息](messages.md) · [middleware](middleware.md) · [MCP 适配器](../providers/mcp.md)