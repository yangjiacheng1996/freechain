# Todo 规划

**简体中文** · [English](../../en/harness/todo.md)

给模型一个**结构化任务清单**工具（`write_todos`），状态存于 `todos` 键，
适合多步骤任务的过程跟踪与用户可见性。

## 用法

```python
from freechain.agents.middleware import TodoListMiddleware

agent = create_agent(model, tools, middleware=[TodoListMiddleware()])
result = agent.invoke({"messages": [...]})
result["todos"]  # [{"content": "...", "status": "pending|in_progress|completed"}, ...]
```

- 注入 `write_todos` 工具（Pydantic 校验 `content` + 三态 `status`）；
- `dynamic_prompt` 注入规划指导系统提示（自定义：`TodoListMiddleware(system_prompt=..., tool_description=...)`）；
- **并发写保护**：同一轮模型调用出现多个 `write_todos` 时全部转 error ToolMessage
  （清单是整体替换语义，并发更新有歧义）。

## 节点成本

+1 节点轨节点（`after_model` 守卫）+ 1 工具；无 checkpointer 依赖。

## 坑

- `todos` 是普通 State 键（自定义 `state_schema` 会自动合并；冲突显式报错）；
- 简单任务不要让模型硬用 todo（系统提示已引导「少步骤直接做」）。

相关：[middleware 机制](../concepts/middleware.md) · [子智能体](subagent.md)