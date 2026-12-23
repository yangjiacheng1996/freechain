"""Summarization middleware (M3 P1, AGENTS.md Q81).

When the conversation exceeds a configured trigger (message count, token count
or a fraction of the model's context window), the node-track ``before_model``
hook summarizes the older prefix with a summarizer model/callable, keeps the
most recent messages intact and replaces the history via freegraph's
``RemoveMessage(REMOVE_ALL_MESSAGES)`` reducer sentinel.
"""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, TypeAlias

from freechain.chat_models import BaseChatModel, init_chat_model
from freechain.messages import (
    REMOVE_ALL_MESSAGES,
    AIMessage,
    BaseMessage,
    HumanMessage,
    RemoveMessage,
    ToolMessage,
)

from .base import AgentMiddleware, Runtime
from .tokens import TokenCounter, count_tokens_approximately, format_messages_for_summary

__all__ = [
    "DEFAULT_SUMMARY_PROMPT",
    "ContextSize",
    "SummarizationMiddleware",
    "TriggerClause",
]

ContextSize: TypeAlias = tuple[str, int | float]
TriggerClause: TypeAlias = Mapping[str, int | float]
Summarizer: TypeAlias = (
    BaseChatModel | str | Callable[[Sequence[BaseMessage]], str | Awaitable[str]]
)

_DEFAULT_MESSAGES_TO_KEEP = 20
_DEFAULT_TRIM_TOKEN_LIMIT = 4000
_SUMMARY_PREFIX = "Here is a summary of the conversation to date:\n\n"

DEFAULT_SUMMARY_PROMPT = """You are a context extraction assistant. Summarize the
conversation history below so the assistant can continue the task without repeating
work. Focus on the user's objective, important decisions, verified facts, artifacts,
and what remains to be done.

Conversation history:
{messages}
"""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_context_size(size: tuple[str, Any], parameter: str) -> ContextSize:
    if not isinstance(size, tuple) or len(size) != 2:
        raise ValueError(f"{parameter} must be a (kind, value) tuple")
    kind, value = size
    if kind not in ("messages", "tokens", "fraction"):
        raise ValueError(f"Unsupported context size type {kind!r} for {parameter}")
    if not _is_number(value):
        raise TypeError(f"{parameter} value must be a number")
    if kind == "fraction":
        if not 0 < float(value) <= 1:
            raise ValueError(f"Fractional {parameter} values must be between 0 and 1")
    elif value <= 0:
        raise ValueError(f"{parameter} thresholds must be greater than 0")
    return (kind, value)


def _normalize_triggers(
    trigger: ContextSize | TriggerClause | list[ContextSize | TriggerClause] | None,
) -> list[dict[str, int | float]]:
    if trigger is None:
        return []
    items: list[Any] = trigger if isinstance(trigger, list) else [trigger]
    clauses: list[dict[str, int | float]] = []
    for item in items:
        if isinstance(item, tuple):
            kind, value = _validate_context_size(item, "trigger")
            clauses.append({kind: value})
        elif isinstance(item, Mapping):
            if not item:
                raise ValueError("trigger clause must specify at least one metric")
            clause: dict[str, int | float] = {}
            for key, value in item.items():
                if key not in ("messages", "tokens", "fraction"):
                    raise ValueError(f"Unsupported trigger metric: {key!r}")
                _, validated = _validate_context_size((key, value), "trigger")
                clause[key] = validated
            clauses.append(clause)
        else:
            raise TypeError(f"Unsupported trigger specification: {item!r}")
    return clauses


class SummarizationMiddleware(AgentMiddleware):
    """Summarize older conversation messages before a model call."""

    def __init__(
        self,
        model: str | BaseChatModel,
        *,
        trigger: ContextSize | TriggerClause | list[ContextSize | TriggerClause] | None = None,
        keep: ContextSize = ("messages", _DEFAULT_MESSAGES_TO_KEEP),
        token_counter: TokenCounter | None = None,
        summary_prompt: str = DEFAULT_SUMMARY_PROMPT,
        trim_tokens_to_summarize: int | None = _DEFAULT_TRIM_TOKEN_LIMIT,
        summarizer: Summarizer | None = None,
    ) -> None:
        if isinstance(model, str):
            model = init_chat_model(model)
        if not isinstance(model, BaseChatModel):
            raise TypeError("SummarizationMiddleware model must be a BaseChatModel or model string")
        self.model = model
        self.trigger = trigger
        self._trigger_clauses = _normalize_triggers(trigger)
        self.keep = _validate_context_size(keep, "keep")
        self.token_counter: TokenCounter = (
            count_tokens_approximately if token_counter is None else token_counter
        )
        self.summary_prompt = summary_prompt
        if trim_tokens_to_summarize is not None and trim_tokens_to_summarize <= 0:
            raise ValueError("trim_tokens_to_summarize must be > 0 or None")
        self.trim_tokens_to_summarize = trim_tokens_to_summarize
        self.summary_model: BaseChatModel | None = None
        self.summarizer: Callable[[Sequence[BaseMessage]], str | Awaitable[str]] | None = None
        if isinstance(summarizer, str):
            summarizer = init_chat_model(summarizer)
        if isinstance(summarizer, BaseChatModel):
            self.summary_model = summarizer
        elif callable(summarizer):
            self.summarizer = summarizer

    # -- trigger / retention logic -----------------------------------------

    def _profile_context_window(self) -> int | None:
        return self.model.model_profile.context_window

    def _should_summarize(self, messages: Sequence[BaseMessage], total_tokens: int) -> bool:
        for clause in self._trigger_clauses:
            met = True
            for kind, value in clause.items():
                if kind == "messages":
                    if len(messages) < value:
                        met = False
                        break
                elif kind == "tokens":
                    if total_tokens < value:
                        met = False
                        break
                elif kind == "fraction":
                    window = self._profile_context_window()
                    if window is None or total_tokens < int(window * float(value)):
                        met = False
                        break
            if met:
                return True
        return False

    @staticmethod
    def _find_safe_cutoff_point(messages: Sequence[BaseMessage], cutoff: int) -> int:
        if cutoff <= 0 or cutoff >= len(messages):
            return 0 if cutoff >= len(messages) else cutoff
        candidate = messages[cutoff]
        if not isinstance(candidate, ToolMessage):
            return cutoff
        tool_call_id = candidate.tool_call_id
        for index in range(cutoff - 1, -1, -1):
            candidate = messages[index]
            if isinstance(candidate, AIMessage) and any(
                call.get("id") == tool_call_id for call in candidate.tool_calls
            ):
                return index
        while cutoff < len(messages) and isinstance(messages[cutoff], ToolMessage):
            cutoff += 1
        return cutoff

    def _determine_cutoff_index(self, messages: Sequence[BaseMessage]) -> int:
        kind, value = self.keep
        if kind == "messages":
            count = int(value)
            if len(messages) <= count:
                return 0
            return self._find_safe_cutoff_point(messages, len(messages) - count)
        if kind == "fraction":
            window = self._profile_context_window()
            if window is None:
                return self._determine_message_cutoff(messages, _DEFAULT_MESSAGES_TO_KEEP)
            target_tokens = max(1, int(window * float(value)))
        else:
            target_tokens = max(1, int(value))
        if self.token_counter(messages) <= target_tokens:
            return 0
        left, right = 0, len(messages)
        best = len(messages)
        while left < right:
            mid = (left + right) // 2
            if self.token_counter(messages[mid:]) <= target_tokens:
                best = mid
                right = mid
            else:
                left = mid + 1
        if best >= len(messages):
            return 0
        return self._find_safe_cutoff_point(messages, best)

    def _determine_message_cutoff(self, messages: Sequence[BaseMessage], count: int) -> int:
        if len(messages) <= count:
            return 0
        return self._find_safe_cutoff_point(messages, len(messages) - count)

    # -- summarization -------------------------------------------------------

    def _trim_for_summary(self, messages: Sequence[BaseMessage]) -> list[BaseMessage]:
        if self.trim_tokens_to_summarize is None:
            return list(messages)
        if self.token_counter(messages) <= self.trim_tokens_to_summarize:
            return list(messages)
        kept: list[BaseMessage] = []
        for message in reversed(messages):
            candidate = [message, *kept]
            if self.token_counter(candidate) > self.trim_tokens_to_summarize and kept:
                break
            kept = candidate
        return kept

    def _format_prompt(self, messages: Sequence[BaseMessage]) -> str:
        formatted = format_messages_for_summary(messages)
        try:
            return self.summary_prompt.format(messages=formatted).rstrip()
        except (KeyError, IndexError, ValueError):
            return f"{self.summary_prompt.rstrip()}\n\n{formatted}"

    @staticmethod
    def _summary_text(response: BaseMessage | str) -> str:
        if isinstance(response, str):
            return response.strip()
        if isinstance(response, AIMessage):
            return response.text.strip()
        content = response.content
        return content.strip() if isinstance(content, str) else str(content).strip()

    def _create_summary(self, messages: Sequence[BaseMessage]) -> str:
        if not messages:
            return "No previous conversation history."
        trimmed = self._trim_for_summary(messages)
        if not trimmed:
            return "Previous conversation was too long to summarize."
        if self.summarizer is not None:
            result = self.summarizer(trimmed)
            if inspect.isawaitable(result):
                raise TypeError("async summarizer requires an async agent invocation")
            return result.strip()
        model = self.summary_model or self.model
        prompt = self._format_prompt(trimmed)
        response = model.invoke([HumanMessage(content=prompt)])
        return self._summary_text(response)

    async def _acreate_summary(self, messages: Sequence[BaseMessage]) -> str:
        if not messages:
            return "No previous conversation history."
        trimmed = self._trim_for_summary(messages)
        if not trimmed:
            return "Previous conversation was too long to summarize."
        if self.summarizer is not None:
            result = self.summarizer(trimmed)
            if inspect.isawaitable(result):
                result = await result
            return result.strip()
        model = self.summary_model or self.model
        prompt = self._format_prompt(trimmed)
        response = await model.ainvoke([HumanMessage(content=prompt)])
        return self._summary_text(response)

    @staticmethod
    def _build_new_messages(summary: str) -> list[HumanMessage]:
        return [
            HumanMessage(
                content=f"{_SUMMARY_PREFIX}{summary}",
                additional_kwargs={"freechain_source": "summarization"},
            )
        ]

    def before_model(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
        messages = list(state.get("messages", []))
        if not self._trigger_clauses or not messages:
            return None
        total_tokens = self.token_counter(messages)
        if not self._should_summarize(messages, total_tokens):
            return None
        cutoff = self._determine_cutoff_index(messages)
        if cutoff <= 0:
            return None
        summary = self._create_summary(messages[:cutoff])
        preserved = messages[cutoff:]
        return {
            "messages": [
                RemoveMessage(id=REMOVE_ALL_MESSAGES),
                *self._build_new_messages(summary),
                *preserved,
            ]
        }

    async def abefore_model(
        self, state: Mapping[str, Any], runtime: Runtime
    ) -> dict[str, Any] | None:
        messages = list(state.get("messages", []))
        if not self._trigger_clauses or not messages:
            return None
        total_tokens = self.token_counter(messages)
        if not self._should_summarize(messages, total_tokens):
            return None
        cutoff = self._determine_cutoff_index(messages)
        if cutoff <= 0:
            return None
        summary = await self._acreate_summary(messages[:cutoff])
        preserved = messages[cutoff:]
        return {
            "messages": [
                RemoveMessage(id=REMOVE_ALL_MESSAGES),
                *self._build_new_messages(summary),
                *preserved,
            ]
        }
