# Harness capabilities overview & selection

**English** · [简体中文](../../zh/harness/index.md)

> Translated from the Chinese documentation of freechain 0.1.1.

Harness components = ready-to-use middleware / tool combinations (planning,
delegation, files, memory, search, governance). All are exported via
`freechain.agents.middleware` and mounted the same way:

```python
from freechain.agents import create_agent
from freechain.agents.middleware import TodoListMiddleware

agent = create_agent(model, tools, middleware=[TodoListMiddleware()])
```

## Selection table

| I want to… | Use | Chapter |
|---|---|---|
| Human approval before sensitive operations run | `HumanInTheLoopMiddleware` | [hitl](hitl.md) |
| Tool authorization by `action + resource + effect` rules (rule engine + analyzers + guardrails) | `PermissionPolicyMiddleware` | [tool-permission](tool-permission.md) |
| Agent-initiated questions to the user (single / multi select, text, boolean) | `AskUserQuestionMiddleware` | [ask-user](ask-user.md) |
| Custom interaction dialogs (versioned schema + interrupt/resume) | `interaction` protocol family | [interaction-protocol](interaction-protocol.md) |
| Redaction of input / output / tool results | `PIIMiddleware` | [pii](pii.md) |
| Let the model plan / track tasks | `TodoListMiddleware` | [todo](todo.md) |
| Main agent delegating to isolated subagents | `SubAgentMiddleware` | [subagent](subagent.md) |
| Progressive disclosure of a skills catalog | `SkillsMiddleware` / `SkillsAdapter` | [skills](skills.md) |
| File read / write / search isolated to a root directory | `FilesystemMiddleware` / `FilesystemFileSearchMiddleware` | [filesystem](filesystem.md) |
| Long-term memory across sessions | `MemoryMiddleware` | [memory](memory.md) |
| Run shell commands (short / long) | `ShellToolMiddleware` | [shell](shell.md) |
| Too many tools to fit in the model context | `ToolSearchMiddleware` / `LLMToolSelectorMiddleware` | [tool-search](tool-search.md) |
| One-call assembly of the components above | `create_harness_agent` | [tool-search](tool-search.md) |

## Reliability and context (see concepts and built-in middleware)

| I want to… | Use |
|---|---|
| Automatic retry on model / tool failures | `ModelRetryMiddleware` / `ToolRetryMiddleware` |
| Automatic fallback when the primary model fails | `ModelFallbackMiddleware` |
| Runaway-loop protection | `ModelCallLimitMiddleware` / `ToolCallLimitMiddleware` |
| Automatic compaction of long conversations | `SummarizationMiddleware` |
| Clean up old tool outputs to save tokens | `ContextEditingMiddleware` |

When mounting multiple middleware, the registration order is the wrapper nesting
order (registered first = outermost); governance middleware (HITL / PII) should
go on the **outside** of retry / fallback, to avoid re-processing content that
has already been approved / redacted.