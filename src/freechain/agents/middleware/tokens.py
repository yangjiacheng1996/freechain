"""Approximate token counting for context-management middleware.

freechain does not ship a provider tokenizer (Q65: zero vendor SDKs).  The
default :func:`count_tokens_approximately` follows the common heuristic of
roughly four characters per token plus a small per-message overhead; callers
can pass their own ``token_counter`` for exact counting.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import Any

from freechain.messages import AIMessage, BaseMessage

__all__ = ["TokenCounter", "count_tokens_approximately", "format_messages_for_summary"]

#: A token counter receives the message sequence and returns a token estimate.
TokenCounter = Callable[[Sequence[BaseMessage]], int]


def _block_text(block: Any) -> str:
    if isinstance(block, str):
        return block
    if isinstance(block, dict):
        for key in ("text", "content", "reasoning"):
            value = block.get(key)
            if isinstance(value, str):
                return value
        return json.dumps(block, ensure_ascii=False, default=str)
    text = getattr(block, "text", None)
    if isinstance(text, str):
        return text
    if hasattr(block, "model_dump"):
        try:
            return json.dumps(block.model_dump(), ensure_ascii=False, default=str)
        except Exception:  # pragma: no cover - defensive
            pass
    return str(block)


def _message_text(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        text = content
    else:
        text = " ".join(_block_text(block) for block in content)
    if isinstance(message, AIMessage) and message.tool_calls:
        text = f"{text} {json.dumps(message.tool_calls, ensure_ascii=False, default=str)}"
    return text


def count_tokens_approximately(
    messages: Sequence[BaseMessage],
    *,
    chars_per_token: float = 4.0,
    tokens_per_message: int = 1,
) -> int:
    """Estimate the token count of a message sequence (deterministic)."""
    if chars_per_token <= 0:
        raise ValueError("chars_per_token must be > 0")
    total = 0
    for message in messages:
        text = _message_text(message)
        total += tokens_per_message + max(1, int(len(text) / chars_per_token))
    return total


def format_messages_for_summary(messages: Sequence[BaseMessage]) -> str:
    """Render messages as readable tagged text for the summary prompt."""
    lines: list[str] = []
    for message in messages:
        text = _message_text(message)
        name = message.name or ""
        lines.append(f'<message role="{message.type}" name="{name}">\n{text}\n</message>')
    return "\n".join(lines)
