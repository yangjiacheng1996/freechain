# Agent 与 ReAct 循环

**简体中文** · [English](../../en/concepts/agents.md)

`create_agent` 是唯一装配入口：把模型、工具、middleware、持久化等配置组装成
freegraph 编译图，返回可 `invoke` / `stream` 的可执行对象。

## 拓扑

```
START → before_agent* → before_model* → model → after_model*
          → (tool_calls? → tools → before_model | after_agent*) → END
```

（`*` = 仅当有 middleware 覆盖对应钩子时才编译该节点；纯包装中间件零节点。）
模型无 `tool_calls` 时进入 **Goal 评审**（idle 边界）：continue 则注入
continuation 消息回循环，否则收尾到 `after_agent*` → END。

## 参数速查

| 参数 | 说明 |
|---|---|
| `model` | `BaseChatModel` 实例（字符串需 `init_chat_model`） |
| `tools` | 工具序列；middleware 也可注入工具 |
| `system_prompt` | 静态系统提示（`str` / `SystemMessage`） |
| `middleware` | 中间件实例序列（顺序决定钩子嵌套） |
| `response_format` | 结构化输出 schema（见 [结构化输出](structured-output.md)） |
| `goal_reviewer` / `objective` / `max_rounds` | Goal 评审器 / 目标 / 续跑护栏 |
| `strict_tool_errors` | 工具异常传播而非转 error ToolMessage |
| `state_schema` / `context_schema` | 状态 / 运行时上下文 schema |
| `checkpointer` / `store` | 持久化 / 长期记忆（见 [持久化](persistence.md)） |
| `interrupt_before` / `interrupt_after` | 静态断点 |

## 执行与状态

```python
agent = create_agent(model, [get_weather])
result = agent.invoke({"messages": [HumanMessage("北京天气？")]})
result["messages"]  # add_messages 归约后的完整历史
```

- State 只放**可序列化**数据（messages / structured_response / todo / 自定义键）；
- 模型 / 工具 / middleware 活对象不进 State；
- 自定义 `state_schema` 时 middleware 声明的字段会自动合并（冲突显式报错）。

## 与 freegraph 的关系

编译图就是 freegraph 图：checkpoint / interrupt / time-travel / stream / 子图
复用全部直接可用。freechain 不重写运行时。

相关：[Goal](goal.md) · [middleware](middleware.md) · [持久化](persistence.md)