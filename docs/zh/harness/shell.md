# Shell 命令

**简体中文** · [English](../../en/harness/shell.md)

短 / 长双模式命令执行（OpenCode 式交互模型）：短命令阻塞循环，长命令后台跑、
空闲时把结果写回历史。

## 用法

```python
from freechain.agents.middleware import ShellToolMiddleware

agent = create_agent(
    model,
    tools,
    middleware=[ShellToolMiddleware(allowed_prefixes=["echo", "ls", "git"])],
)
```

注入工具：

| 工具 | 模式 | 行为 |
|---|---|---|
| `run_command(command, timeout=None)` | 短 | **阻塞 Tool Node** 直到完成；timeout 杀进程并报告部分输出 + 退出码 |
| `run_background_command(command, timeout=None)` | 长 | 后台线程执行（缺省 600s timeout），立即返回占位消息 |
| `wait_background_command(command_id / command, timeout)` | 长 | 按 id 或命令前缀阻塞等待并返回输出 |

后台命令完成后，`before_model`（idle 边界）以**同 id 替换**把真实输出写回消息
历史（`add_messages` reducer），模型下一轮自然看到结果。

## 安全（Q90）

- 挂本中间件即显式授权 shell 能力；`allowed_prefixes` 进一步限定命令前缀白名单
  （违例转 error ToolMessage）；
- 危险操作建议再叠 [HITL](hitl.md) 审批；
- 命令在 **Tool Node** 派发执行，中间件只管生命周期 / 回填 / 策略。

## 坑

- 后台命令的占位消息在结果回填前是「started」文本；等待用 wait 工具或等空闲回填；
- `max_background` 限制并发后台命令数（缺省 16）；
- 与 LangChain `ShellToolMiddleware`（持久会话 + before/after_agent 钩子）的差异
  登记于 `COMPAT.md`：freechain 版无持久会话，但原生支持长耗时后台命令。

相关：[工具](../concepts/tools.md) · [HITL](hitl.md) · [文件系统](filesystem.md)