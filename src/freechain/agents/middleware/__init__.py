"""Agent middleware components (AGENTS.md Q77-Q82).

Base contract plus built-in middleware: P1 retry / fallback / call limits /
summarization / context editing, P2 HITL / todo / PII, P3 tool selection /
filesystem file search, P4 subagents / skills / filesystem / memory, and P5
MCP / Skills adapters.
"""

from __future__ import annotations

from .ask_user import (
    AskUserQuestionInput,
    AskUserQuestionMiddleware,
    QuestionOption,
    QuestionSpec,
)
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
from .file_search import FilesystemFileSearchMiddleware
from .filesystem import FilesystemMiddleware
from .human_in_the_loop import (
    DecisionType,
    HumanInTheLoopMiddleware,
    InterruptOnConfig,
)
from .interaction import (
    INTERACTION_PROTOCOL_VERSION,
    InteractionError,
    InteractionKind,
    InteractionValidationError,
    QuestionType,
    answer_values,
    make_interaction_request,
    make_interaction_response,
    request_interaction,
    resume_with_interaction,
    validate_interaction_request,
    validate_interaction_response,
)
from .mcp import (
    HttpMcpTransport,
    McpClient,
    McpError,
    MCPToolAdapter,
    McpTransport,
    McpTransportError,
    StdioTransport,
)
from .memory import MemoryMiddleware
from .permission import (
    Effect,
    EvaluationSource,
    PermissionAssessment,
    PermissionDecision,
    PermissionEngine,
    PermissionRule,
    evaluate_permission,
    match_pattern,
)
from .permission_analyzers import (
    ShellAnalyzer,
    ToolAnalyzer,
    default_analyzers,
)
from .permission_policy import PermissionPolicyMiddleware
from .pii import (
    PIIDetectionError,
    PIIMatch,
    PIIMiddleware,
    Strategy,
    detect_credit_card,
    detect_email,
    detect_ip,
    detect_mac_address,
    detect_url,
)
from .retry import (
    ModelRetryMiddleware,
    OnFailure,
    RetryOn,
    ToolRetryMiddleware,
    calculate_delay,
    default_retry_on,
    should_retry_exception,
)
from .shell import ShellToolMiddleware
from .skills import Skill, SkillsMiddleware
from .skills_adapter import SkillsAdapter
from .subagents import SubAgentMiddleware, SubAgentSpec
from .summarization import (
    DEFAULT_SUMMARY_PROMPT,
    ContextSize,
    SummarizationMiddleware,
    TriggerClause,
)
from .todo import (
    WRITE_TODOS_SYSTEM_PROMPT,
    WRITE_TODOS_TOOL_DESCRIPTION,
    PlanningState,
    Todo,
    TodoItem,
    TodoListMiddleware,
)
from .tokens import TokenCounter, count_tokens_approximately
from .tool_search import (
    BM25ToolRetriever,
    SearchHit,
    ToolRetriever,
    ToolSearchMiddleware,
    ToolSearchState,
)
from .tool_selection import (
    DEFAULT_SYSTEM_PROMPT,
    LLMToolSelectorMiddleware,
    OnParsingFailure,
)

__all__ = [
    "AgentMiddleware",
    "AskUserQuestionInput",
    "AskUserQuestionMiddleware",
    "BM25ToolRetriever",
    "ClearToolUsesEdit",
    "ContextEdit",
    "ContextEditingMiddleware",
    "ContextSize",
    "DEFAULT_SUMMARY_PROMPT",
    "DEFAULT_SYSTEM_PROMPT",
    "DEFAULT_TOOL_PLACEHOLDER",
    "DecisionType",
    "Effect",
    "EvaluationSource",
    "FallbackOn",
    "FilesystemFileSearchMiddleware",
    "FilesystemMiddleware",
    "HttpMcpTransport",
    "HumanInTheLoopMiddleware",
    "INTERACTION_PROTOCOL_VERSION",
    "InteractionError",
    "InteractionKind",
    "InteractionValidationError",
    "InterruptOnConfig",
    "LLMToolSelectorMiddleware",
    "QuestionType",
    "MCPToolAdapter",
    "McpClient",
    "McpError",
    "McpTransport",
    "McpTransportError",
    "MemoryMiddleware",
    "ModelCallLimitExceededError",
    "ModelCallLimitMiddleware",
    "ModelCallLimitState",
    "ModelFallbackMiddleware",
    "ModelRequest",
    "ModelRetryMiddleware",
    "OnFailure",
    "OnParsingFailure",
    "PIIDetectionError",
    "PIIMatch",
    "PIIMiddleware",
    "PermissionAssessment",
    "PermissionDecision",
    "PermissionEngine",
    "PermissionPolicyMiddleware",
    "PermissionRule",
    "PlanningState",
    "QuestionOption",
    "QuestionSpec",
    "RetryOn",
    "Runtime",
    "SearchHit",
    "ShellAnalyzer",
    "ShellToolMiddleware",
    "Skill",
    "SkillsAdapter",
    "SkillsMiddleware",
    "StdioTransport",
    "Strategy",
    "SubAgentMiddleware",
    "SubAgentSpec",
    "SummarizationMiddleware",
    "Todo",
    "TodoItem",
    "TodoListMiddleware",
    "TokenCounter",
    "ToolAnalyzer",
    "ToolRetriever",
    "ToolSearchMiddleware",
    "ToolSearchState",
    "ToolCallLimitExceededError",
    "ToolCallLimitMiddleware",
    "ToolCallLimitState",
    "ToolCallRequest",
    "ToolRetryMiddleware",
    "TriggerClause",
    "WRITE_TODOS_SYSTEM_PROMPT",
    "WRITE_TODOS_TOOL_DESCRIPTION",
    "calculate_delay",
    "count_tokens_approximately",
    "default_analyzers",
    "default_retry_on",
    "evaluate_permission",
    "match_pattern",
    "detect_credit_card",
    "detect_email",
    "detect_ip",
    "detect_mac_address",
    "detect_url",
    "should_retry_exception",
    "answer_values",
    "make_interaction_request",
    "make_interaction_response",
    "request_interaction",
    "resume_with_interaction",
    "validate_interaction_request",
    "validate_interaction_response",
]
