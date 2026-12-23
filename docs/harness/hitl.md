# HITL 人工审批

敏感工具执行前**挂起整个运行**，等人批准 / 改参 / 拒绝后再继续。建于 freegraph
`interrupt` / `Command(resume=)` 之上（见 [持久化](../concepts/persistence.md)）。

## 用法

```python
from freegraph.contracts import Command
from freegraph.persistence import MemorySaver
from freechain.agents import create_agent
from freechain.agents.middleware import HumanInTheLoopMiddleware

agent = create_agent(
    model,
    [delete_file],
    middleware=[HumanInTheLoopMiddleware({"delete_file": True})],
    checkpointer=MemorySaver(),          # 必须
)
cfg = {"configurable": {"thread_id": "t1"}}
agent.invoke({"messages": [HumanMessage("删掉 report.txt")]}, config=cfg)

state = agent.get_state(cfg)
payload = state.interrupts[0].value
# {"type": "tool_approval", "tool_call_id": ..., "name": "delete_file",
#  "args": {"path": "report.txt"}, "allowed_decisions": [...], "description": ...}

agent.invoke(Command(resume={"type": "approve"}), config=cfg)
# 或改参执行： Command(resume={"type": "edit", "args": {"path": "draft.txt"}})
# 或拒绝：     Command(resume={"type": "reject", "message": "保留报告"})
```

## 决策形态

| 决策 | 行为 |
|---|---|
| `approve` | 原参数执行 |
| `edit` | 替换 `args` 后执行；结果前置 edit notice |
| `reject` | 不执行；返回 `status="error"` 的 ToolMessage（带 message / reason） |

决策可传裸字符串（`"approve"`）、映射，或 LangChain 风格 `{"decisions": [d]}`。

## 配置

```python
HumanInTheLoopMiddleware(
    {
        "delete_file": True,                      # 全部决策允许
        "send_email": {"allowed_decisions": ["approve", "reject"]},
        "rm": {"when": lambda req: req.tool_call["args"].get("path", "").startswith("/etc")},
    },
    description_prefix="Tool execution requires approval",
    edit_notice="...",                             # None 关闭 edit 提示
)
```

- 未列出的工具自动放行；`when` 谓词可动态决定是否拦截；
- **多门控调用逐个暂停**（工具节点逐调用步进），批准过的调用不会在恢复时重复执行；
- 无 checkpointer 时 `create_agent` 显式 `ValueError`。

## 坑

- 恢复值必须匹配该次 interrupt（多中断用 resume map 按 id 定向）；
- 拒绝是正常路径：模型看到 error ToolMessage 后会调整策略，不是崩溃。

相关：[持久化](../concepts/persistence.md) · [PII](pii.md) · [middleware 机制](../concepts/middleware.md)