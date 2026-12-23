# Middleware 双轨机制

**简体中文** · [English](../../en/concepts/middleware.md)

Middleware 是 freechain 的横切插件抽象：可靠性、治理、上下文管理全部挂在这里，
核心循环保持薄。

## 两轨六钩子

| 钩子 | 轨道 | 语义 |
|---|---|---|
| `before_agent` / `after_agent` | 节点轨 | 整个运行前 / 后各一次 |
| `before_model` / `after_model` | 节点轨 | 每次模型调用前 / 后；可读写 State、改写消息 |
| `wrap_model_call` / `wrap_tool_call` | 包装轨 | 包裹单次调用；重试 / 回退 / 脱敏 / 拦截审批 |
| `dynamic_prompt` | 能力 | 每次模型调用贡献动态系统提示 |

- **节点轨**：编译为显式图步骤，参与执行顺序、流式观测、持久化；
- **包装轨**：不新增图节点；按注册顺序外→内嵌套（先注册 = 最外层）；
- 顺序：`before_*` 正序、`after_*` 逆序；短路 / 重试 / 替换结果通过显式控制信号；
- **按需编译**：只编译被覆盖的钩子节点；纯包装中间件零节点开销。

## 中间件还能做什么

```python
class MyMiddleware(AgentMiddleware):
    state_schema = MyState  # 声明状态字段（自动合并进 agent state）
    tools = (my_tool,)  # 注入工具

    def filter_tools(self, tools): ...  # 过滤 / 重排工具
    def dynamic_prompt(self, state, runtime): ...  # 动态系统提示
    def wrap_model_call(self, request, handler): ...  # 包裹模型调用
    def wrap_tool_call(self, request, handler): ...  # 包裹工具调用
```

- `ModelRequest` 携带 `messages` / `state` / `runtime` / `model` / `tools`，
  `request.override(...)` 返回副本；
- 工具异常 / 中断等控制流信号（`GraphInterrupt` / `ParentCommand` /
  `ToolMiddlewareError`）不会被包装轨吞掉。

## 异步

异步工具或纯异步中间件触发异步图；同步 `wrap_*` 覆盖在异步 agent 中必须实现
异步对应钩子，否则 `create_agent` 显式报错（不静默绕过）。

## 自写中间件的最小例子

```python
from freechain.agents import AgentMiddleware


class CountCalls(AgentMiddleware):
    def __init__(self):
        self.calls = 0

    def wrap_model_call(self, request, handler):
        self.calls += 1
        return handler(request)
```

内置中间件清单与选型见 [harness/index](../harness/index.md)。

相关：[Agent](agents.md) · [Goal](goal.md) · [持久化](persistence.md)