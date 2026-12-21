"""Message utility functions for context management.

This M1 implementation provides the practical core of ``trim_messages``,
``filter_messages`` and ``merge_message_runs``.  It intentionally does not
import LangChain and does not yet reproduce every LangChain option; deviations
are tracked in the weekly report and will be recorded in ``COMPAT.md``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any, Literal, TypeAlias

from freegraph.contracts import RemoveMessage

from .base import BaseMessage, ToolMessage, ToolMessageChunk
from .convert import MessageLike, convert_to_messages

__all__ = [
    "filter_messages",
    "merge_message_runs",
    "trim_messages",
]

Message = BaseMessage | RemoveMessage
TypeSpec: TypeAlias = str | type[BaseMessage]
TypeSpecs: TypeAlias = TypeSpec | Sequence[TypeSpec]

_TYPE_ALIASES: dict[str, str] = {
    "user": "human",
    "assistant": "ai",
    "developer": "system",
    "HumanMessage": "human",
    "AIMessage": "ai",
    "AIMessageChunk": "ai",
    "SystemMessage": "system",
    "ToolMessage": "tool",
    "ToolMessageChunk": "tool",
}


def _message_type(message: Message) -> str:
    if isinstance(message, RemoveMessage):
        return "remove"
    return message.type


def _normalize_type_specs(specs: TypeSpecs | None) -> list[TypeSpec]:
    if specs is None:
        return []
    if isinstance(specs, (str, type)):
        return [specs]
    return list(specs)


def _message_matches_type(message: Message, spec: TypeSpec) -> bool:
    if isinstance(spec, type):
        return isinstance(message, spec)
    resolved = _TYPE_ALIASES.get(spec, spec)
    message_type = _message_type(message)
    return resolved == message_type or resolved == type(message).__name__


def _message_matches_any_type(message: Message, specs: Sequence[TypeSpec]) -> bool:
    return any(_message_matches_type(message, spec) for spec in specs)


def filter_messages(
    messages: Iterable[MessageLike | Any],
    *,
    include_names: Sequence[str] | None = None,
    exclude_names: Sequence[str] | None = None,
    include_types: TypeSpecs | None = None,
    exclude_types: TypeSpecs | None = None,
    include_ids: Sequence[str] | None = None,
    exclude_ids: Sequence[str] | None = None,
) -> list[Message]:
    """Filter messages by name, type or id.

    If no include criterion is supplied, messages are kept unless they match an
    exclude criterion.  Tool-call level filtering is not part of this M1 slice.
    """
    converted = convert_to_messages(messages)
    included_names = set(include_names or ())
    excluded_names = set(exclude_names or ())
    included_types = _normalize_type_specs(include_types)
    excluded_types = _normalize_type_specs(exclude_types)
    included_ids = set(include_ids or ())
    excluded_ids = set(exclude_ids or ())

    has_include = bool(included_names or included_types or included_ids)
    result: list[Message] = []
    for message in converted:
        if isinstance(message, RemoveMessage):
            name: str | None = None
            message_id: str | None = message.id
        else:
            name = message.name
            message_id = message.id

        matches_name = name is not None and name in included_names
        matches_type = bool(included_types) and _message_matches_any_type(message, included_types)
        matches_id = message_id is not None and message_id in included_ids
        if has_include and not (matches_name or matches_type or matches_id):
            continue

        if name is not None and name in excluded_names:
            continue
        if excluded_types and _message_matches_any_type(message, excluded_types):
            continue
        if message_id is not None and message_id in excluded_ids:
            continue
        result.append(message)
    return result


def _merge_content(
    left: str | list[str | dict[str, Any]],
    right: str | list[str | dict[str, Any]],
    *,
    chunk_separator: str,
) -> str | list[str | dict[str, Any]]:
    if isinstance(left, str) and isinstance(right, str):
        if not left:
            return right
        if not right:
            return left
        return f"{left}{chunk_separator}{right}"
    if isinstance(left, str):
        left = [left] if left else []
    if isinstance(right, str):
        right = [right] if right else []
    return [*left, *right]


def merge_message_runs(
    messages: Iterable[MessageLike | Any],
    *,
    chunk_separator: str = "\n",
) -> list[Message]:
    """Merge consecutive messages of the same type.

    ``ToolMessage`` and ``ToolMessageChunk`` are never merged because each is
    associated with a distinct tool call id.
    """
    converted = convert_to_messages(messages)
    result: list[Message] = []
    for message in converted:
        if (
            isinstance(message, (ToolMessage, ToolMessageChunk, RemoveMessage))
            or _message_type(message) == "tool"
        ):
            result.append(message)
            continue
        if result:
            previous = result[-1]
            if (
                not isinstance(previous, (ToolMessage, ToolMessageChunk, RemoveMessage))
                and _message_type(previous) == _message_type(message)
                and type(previous) is type(message)
            ):
                merged = type(message)(
                    content=_merge_content(
                        previous.content,
                        message.content,
                        chunk_separator=chunk_separator,
                    ),
                    id=previous.id,
                    name=previous.name,
                    additional_kwargs=dict(previous.additional_kwargs),
                    response_metadata=dict(previous.response_metadata),
                )
                result[-1] = merged
                continue
        result.append(message)
    return result


def _count_messages(
    token_counter: Callable[[Sequence[Message]], int],
    messages: Sequence[Message],
) -> int:
    return int(token_counter(messages))


def trim_messages(
    messages: Iterable[MessageLike | Any],
    *,
    max_tokens: int,
    token_counter: Callable[[Sequence[Message]], int],
    strategy: Literal["first", "last"] = "last",
    include_system: bool = False,
) -> list[Message]:
    """Trim a message history to a token or message-count budget.

    ``token_counter`` receives the candidate sequence and returns its size;
    passing ``len`` therefore trims by message count.  Messages are counted one
    at a time (each as a single-element sequence) and accumulated until the
    budget is exhausted, so at least one message is always kept.  Partial
    message splitting and model-backed token counting are not part of this M1
    slice.
    """
    if max_tokens < 0:
        raise ValueError("max_tokens must be non-negative")
    if strategy not in ("first", "last"):
        raise ValueError("strategy must be 'first' or 'last'")

    converted = convert_to_messages(messages)
    system: Message | None = None
    if include_system and converted and _message_type(converted[0]) == "system":
        system = converted[0]
        converted = converted[1:]

    if not converted:
        return [system] if system is not None else []

    selected: list[Message] = []
    total = 0
    if strategy == "last":
        iterator: Iterable[Message] = reversed(converted)
    else:
        iterator = iter(converted)
    for message in iterator:
        count = _count_messages(token_counter, [message])
        if selected and total + count > max_tokens:
            break
        selected.append(message)
        total += count

    if strategy == "last":
        selected.reverse()
    return [system, *selected] if system is not None else selected
