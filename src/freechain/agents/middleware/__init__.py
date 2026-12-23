"""Agent middleware components (AGENTS.md Q77-Q82).

Base contract plus M3 P1 built-ins: retry, fallback, call limits,
summarization and context editing.
"""

from __future__ import annotations

from .base import AgentMiddleware, ModelRequest, Runtime, ToolCallRequest
from .call_limit import (
    ModelCallLimitExceededError,
    ModelCallLimitMiddleware,
    ModelCallLimitState,
    ToolCallLimitExceededError,
    ToolCallLimitMiddleware,
    ToolCallLimitState,
)
from .context_editing import (
    DEFAULT_TOOL_PLACEHOLDER,
    ClearToolUsesEdit,
    ContextEdit,
    ContextEditingMiddleware,
)
from .fallback import FallbackOn, ModelFallbackMiddleware
from .retry import (
    ModelRetryMiddleware,
    OnFailure,
    RetryOn,
    ToolRetryMiddleware,
    calculate_delay,
    default_retry_on,
    should_retry_exception,
)
from .summarization import (
    DEFAULT_SUMMARY_PROMPT,
    ContextSize,
    SummarizationMiddleware,
    TriggerClause,
)
from .tokens import TokenCounter, count_tokens_approximately

__all__ = [
    "AgentMiddleware",
    "ClearToolUsesEdit",
    "ContextEdit",
    "ContextEditingMiddleware",
    "ContextSize",
    "DEFAULT_SUMMARY_PROMPT",
    "DEFAULT_TOOL_PLACEHOLDER",
    "FallbackOn",
    "ModelCallLimitExceededError",
    "ModelCallLimitMiddleware",
    "ModelCallLimitState",
    "ModelFallbackMiddleware",
    "ModelRequest",
    "ModelRetryMiddleware",
    "OnFailure",
    "RetryOn",
    "Runtime",
    "SummarizationMiddleware",
    "TokenCounter",
    "ToolCallLimitExceededError",
    "ToolCallLimitMiddleware",
    "ToolCallLimitState",
    "ToolCallRequest",
    "ToolRetryMiddleware",
    "TriggerClause",
    "calculate_delay",
    "count_tokens_approximately",
    "default_retry_on",
    "should_retry_exception",
]
