# Goal 强制评审

**简体中文** · [English](../../en/concepts/goal.md)

Goal 插件回答一个问题：**模型说做完了，真做完了吗？** 它在循环想收尾的 idle
边界强制运行，防止「假完成」。

## 语义

- 触发点：模型返回无 `tool_calls`（准备收尾）时；
- 评审器：独立模型调用 + 结构化 verdict，只看会话证据（工具结果 / 命令输出 /
  文件内容），不轻信助手自称完成；
- Verdict：`done` / `continue` / `blocked` / `paused` / `wait`；
- `continue` → 注入 synthetic continuation 消息（附未完成原因 / 下一步建议）回循环；
- 护栏：`max_rounds` 限制续跑轮数；用户 stop 优先；

## 评审器可替换

```python
from freechain.agents import create_agent, DefaultGoalReviewer, ModelGoalReviewer

agent = create_agent(model, tools)  # 缺省 ModelGoalReviewer（模型评审）
agent = create_agent(model, tools, goal_reviewer=DefaultGoalReviewer())  # 零调用，直接 done
agent = create_agent(model, tools, goal_reviewer=MyRuleReviewer())  # 任意自定义 judge
```

- `ModelGoalReviewer`（缺省）：每次 idle 边界多一次独立模型调用；解析宽松
  （CONTINUE / DONE 关键词），测试中用 `FakeChatModel.review_response` 控制；
- `DefaultGoalReviewer`：保守确认 done，零额外调用；
- 自定义：实现 `review(messages, objective) -> Verdict` 即可；规则验收器
  （跑测试 / lint）也是合法评审器。

## 坑

- 评审是**强制**的：不想评审请显式传 `DefaultGoalReviewer` 或自定义零调用 judge；
- `objective` 缺省取首条用户消息；多轮会话可显式传入；
- `max_rounds` 计数经 continuation 消息标记（跨 checkpoint 恢复为会话级累计）。

相关：[Agent](agents.md) · [middleware](middleware.md)