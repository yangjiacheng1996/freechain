# freechain 用户文档

**简体中文** · [English](../en/index.md)

> **零账号 · 零 license key · 零主动出站 · 零 LangChain 依赖** 的 Agent 框架，
> 构建在 [freegraph](https://github.com/yangjiacheng1996/freegraph) 图运行内核之上。

## 这份文档怎么读

| 你是谁 | 建议路径 |
|---|---|
| 第一次听说 freechain | [Overview（本页）](index.md) → [Quickstart](quickstart.md) |
| 想评估是否采用 | [设计理念](philosophy.md) → [特性地图（README）](../../README.md#5-分钟看懂特性地图) → [与 LangChain 的差异](../../COMPAT.md) |
| 已经在写代码 | 按特性查章节：概念篇 → [concepts/](concepts)；中间件能力 → [harness/](harness)；模型接入 → [providers/](providers) |
| 要从 LangChain 迁移 | [迁移指南](migration.md) |
| 要给 freechain 写测试 / 排查问题 | [测试与离线验收](testing.md) |

## 一分钟认识 freechain

- **一个入口**：`create_agent(model, tools, middleware=...)` 返回可编译执行的 ReAct 智能体图；
- **最小原语**：消息（messages）、工具（tools）、模型契约（models）、中间件（middleware）；
- **强制 Goal**：循环想收尾时强制评审「目标真完成了吗」，防止模型假完成；
- **Middleware 双轨**：节点轨（before/after agent·model）+ 包装轨（wrap model/tool），
  重试 / 回退 / 限额 / 审批 / 脱敏 / 摘要等能力全部以中间件挂接；
- **运行时归 freegraph**：状态 / 路由 / checkpoint / interrupt / stream / store 不在 freechain 重复造；
- **四条承诺**：零账号、零 license key、零主动出站、零 LangChain 依赖。

## 文档目录

**入门**
- [Quickstart](quickstart.md) —— 五分钟跑通离线与真实模型
- [设计理念](philosophy.md) —— 树干优先 / 最小原语 / 离线优先 / 兼容命名

**概念篇（concepts/）**
- [消息](concepts/messages.md)
- [工具](concepts/tools.md)
- [模型契约](concepts/models.md)
- [结构化输出](concepts/structured-output.md)
- [流式](concepts/streaming.md)
- [Agent 与 ReAct 循环](concepts/agents.md)
- [Goal 强制评审](concepts/goal.md)
- [Middleware 双轨机制](concepts/middleware.md)
- [持久化 / 中断 / Store](concepts/persistence.md)

**Harness 能力篇（harness/）**
- [总览与选型](harness/index.md)
- [HITL 人工审批](harness/hitl.md)
- [PII 脱敏](harness/pii.md)
- [Todo 规划](harness/todo.md)
- [子智能体](harness/subagent.md)
- [Skills 技能](harness/skills.md)
- [文件系统](harness/filesystem.md)
- [长期记忆](harness/memory.md)
- [Shell 命令](harness/shell.md)
- [工具搜索与选择](harness/tool-search.md)

**Provider 与适配（providers/）**
- [OpenAI-compatible 适配器](providers/openai-compatible.md)
- [MCP 适配器](providers/mcp.md)

**工程实践**
- [测试与离线验收](testing.md)
- [从 LangChain 迁移](migration.md)

> 概念对照与差异登记（SAME / STRICTER / DIFF）见仓库根 [`COMPAT.md`](../../COMPAT.md)；
> 版本变更记录见 [`CHANGELOG.md`](../../CHANGELOG.md)。