"""Context editing middleware (M3 P1): prune tool results to save context.

Implements the ``ClearToolUsesEdit`` strategy (inspired by Anthropic's
``clear_tool_uses``): when the prompt exceeds a token trigger, older tool
outputs are replaced by a placeholder while the most recent tool results are
preserved.  Runs in the wrapper track (``wrap_model_call``), so it adds no
graph node and never mutates persisted state — the edit applies only to the
messages sent to the next model call.
"""

from __future__ import annotations

import copy
from collections.abc import Awaitable, Callable, Iterable, Sequence
from typing import Any, Literal, Protocol

from freechain.messages import AIMessage, BaseMessage, ToolMessage

from .base import AgentMiddleware, ModelRequest
from .tokens import TokenCounter, count_tokens_approximately

__all__ = [
    "DEFAULT_TOOL_PLACEHOLDER",
    "ClearToolUsesEdit",
    "ContextEdit",
    "ContextEditingMiddleware",
]

DEFAULT_TOOL_PLACEHOLDER = "[cleared]"


class ContextEdit(Protocol):
    """A context-editing strategy applied to a copied message list in place."""

    def apply(self, messages: list[BaseMessage], *, count_tokens: TokenCounter) -> None: ...


class ClearToolUsesEdit:
    """Clear older tool outputs when the token count exceeds ``trigger``.

    Args:
        trigger: token count that triggers the edit.
        clear_at_least: minimum tokens to reclaim before stopping (0 = clear
            all eligible candidates).
        keep: number of most recent tool results to preserve.
        clear_tool_inputs: also blank the matching tool-call arguments on the
            originating ``AIMessage``.
        exclude_tools: tool names whose outputs are never cleared.
        placeholder: replacement text inserted for cleared tool outputs.
    """

    def __init__(
        self,
        *,
        trigger: int = 100_000,
        clear_at_least: int = 0,
        keep: int = 3,
        clear_tool_inputs: bool = False,
        exclude_tools: Sequence[str] = (),
        placeholder: str = DEFAULT_TOOL_PLACEHOLDER,
    ) -> None:
        if trigger <= 0:
            raise ValueError("trigger must be > 0")
        if clear_at_least < 0:
            raise ValueError("clear_at_least must be >= 0")
        if keep < 0:
            raise ValueError("keep must be >= 0")
        self.trigger = trigger
        self.clear_at_least = clear_at_least
        self.keep = keep
        self.clear_tool_inputs = clear_tool_inputs
        self.exclude_tools = tuple(exclude_tools)
        self.placeholder = placeholder

    @staticmethod
    def _clear_tool_input(ai_message: AIMessage, tool_call_id: str) -> AIMessage:
        updated_calls: list[dict[str, Any]] = []
        cleared_any = False
        for tool_call in ai_message.tool_calls:
            updated = dict(tool_call)
            if updated.get("id") == tool_call_id:
                updated["args"] = {}
                cleared_any = True
            updated_calls.append(updated)
        metadata = dict(ai_message.response_metadata)
        context_entry = dict(metadata.get("context_editing", {}))
        if cleared_any:
            cleared_ids = set(context_entry.get("cleared_tool_inputs", []))
            cleared_ids.add(tool_call_id)
            context_entry["cleared_tool_inputs"] = sorted(cleared_ids)
            metadata["context_editing"] = context_entry
        return ai_message.model_copy(
            update={"tool_calls": updated_calls, "response_metadata": metadata}
        )

    def apply(self, messages: list[BaseMessage], *, count_tokens: TokenCounter) -> None:
        tokens = count_tokens(messages)
        if tokens <= self.trigger:
            return
        candidates = [
            (index, message)
            for index, message in enumerate(messages)
            if isinstance(message, ToolMessage)
        ]
        if self.keep >= len(candidates):
            candidates = []
        elif self.keep:
            candidates = candidates[: -self.keep]

        excluded = set(self.exclude_tools)
        cleared_tokens = 0
        for index, tool_message in candidates:
            metadata = tool_message.response_metadata
            if metadata.get("context_editing", {}).get("cleared"):
                continue
            ai_index: int | None = None
            for candidate_index in range(index - 1, -1, -1):
                if isinstance(messages[candidate_index], AIMessage):
                    ai_index = candidate_index
                    break
            if ai_index is None:
                continue
            ai_message = messages[ai_index]
            assert isinstance(ai_message, AIMessage)
            tool_call = next(
                (
                    call
                    for call in ai_message.tool_calls
                    if call.get("id") == tool_message.tool_call_id
                ),
                None,
            )
            if tool_call is None:
                continue
            name = tool_message.name or tool_call.get("name")
            if name in excluded:
                continue
            messages[index] = tool_message.model_copy(
                update={
                    "artifact": None,
                    "content": self.placeholder,
                    "response_metadata": {
                        **tool_message.response_metadata,
                        "context_editing": {
                            "cleared": True,
                            "strategy": "clear_tool_uses",
                        },
                    },
                }
            )
            if self.clear_tool_inputs:
                assert tool_message.tool_call_id is not None
                messages[ai_index] = self._clear_tool_input(ai_message, tool_message.tool_call_id)
            if self.clear_at_least > 0:
                new_tokens = count_tokens(messages)
                cleared_tokens = max(cleared_tokens, tokens - new_tokens)
                if cleared_tokens >= self.clear_at_least:
                    break


class ContextEditingMiddleware(AgentMiddleware):
    """Apply a sequence of :class:`ContextEdit` strategies before model calls."""

    def __init__(
        self,
        *,
        edits: Iterable[ContextEdit] | None = None,
        token_count_method: Literal["approximate", "model"] = "approximate",
        token_counter: TokenCounter | None = None,
    ) -> None:
        if token_count_method not in ("approximate", "model"):
            raise ValueError("token_count_method must be 'approximate' or 'model'")
        self.edits: list[ContextEdit] = list(edits or (ClearToolUsesEdit(),))
        self.token_count_method = token_count_method
        self.token_counter = token_counter

    def _resolve_token_counter(self, request: ModelRequest) -> TokenCounter:
        if self.token_counter is not None:
            return self.token_counter
        if self.token_count_method == "model" and request.model is not None:
            counter = getattr(request.model, "get_num_tokens_from_messages", None)
            if callable(counter):
                return counter  # type: ignore[no-any-return]
        return count_tokens_approximately

    def _edit(self, request: ModelRequest) -> ModelRequest:
        if not request.messages:
            return request
        count_tokens = self._resolve_token_counter(request)
        edited = copy.deepcopy(list(request.messages))
        for edit in self.edits:
            edit.apply(edited, count_tokens=count_tokens)
        return request.override(messages=edited)

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], AIMessage],
    ) -> AIMessage:
        return handler(self._edit(request))

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[AIMessage]],
    ) -> AIMessage:
        return await handler(self._edit(request))
