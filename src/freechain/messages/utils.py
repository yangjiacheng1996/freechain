"""Message utility functions for context management.

This M1 implementation provides the practical core of ``trim_messages``,
``filter_messages`` and ``merge_message_runs``.  It intentionally does not
import LangChain and does not yet reproduce every LangChain option; deviations
are tracked in the weekly report and will be recorded in ``COMPAT.md``.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Sequence
from typing import Any, Literal, TypeAlias

from freegraph.contracts import RemoveMessage

from .base import AIMessage, AIMessageChunk, BaseMessage, ToolMessage, ToolMessageChunk
from .convert import MessageLike, convert_to_messages

__all__ = [
    "aggregate_message_chunks",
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


def _merge_usage(
    left: dict[str, Any] | None,
    right: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if left is None:
        return right
    if right is None:
        return left
    merged = dict(left)
    for key, value in right.items():
        current = merged.get(key)
        if (
            isinstance(value, (int, float))
            and isinstance(current, (int, float))
            and not isinstance(value, bool)
            and not isinstance(current, bool)
        ):
            merged[key] = current + value
        else:
            merged[key] = value
    return merged


def _merge_message_pair(
    previous: BaseMessage,
    current: BaseMessage,
    *,
    chunk_separator: str,
) -> BaseMessage:
    """Merge two same-class messages, preserving every field (incl. extras)."""
    data: dict[str, Any] = previous.model_dump(exclude={"type"})
    data["content"] = _merge_content(
        previous.content,
        current.content,
        chunk_separator=chunk_separator,
    )
    data["additional_kwargs"] = {
        **previous.additional_kwargs,
        **current.additional_kwargs,
    }
    data["response_metadata"] = {
        **previous.response_metadata,
        **current.response_metadata,
    }
    if isinstance(previous, AIMessage) and isinstance(current, AIMessage):
        data["tool_calls"] = [*previous.tool_calls, *current.tool_calls]
        data["invalid_tool_calls"] = [
            *previous.invalid_tool_calls,
            *current.invalid_tool_calls,
        ]
        data["usage_metadata"] = _merge_usage(
            previous.usage_metadata,
            current.usage_metadata,
        )
    if isinstance(previous, AIMessageChunk) and isinstance(current, AIMessageChunk):
        data["tool_call_chunks"] = [
            *previous.tool_call_chunks,
            *current.tool_call_chunks,
        ]
    # Preserve extra fields (``extra="allow"``) from both sides; on conflict the
    # later message wins (mirrors additional_kwargs / response_metadata).
    handled = {
        "content",
        "id",
        "name",
        "additional_kwargs",
        "response_metadata",
        "tool_calls",
        "invalid_tool_calls",
        "usage_metadata",
        "tool_call_chunks",
        "type",
    }
    for key, value in current.model_dump(exclude={"type"}).items():
        if key not in handled and value is not None:
            data[key] = value
    return type(current)(**data)


def merge_message_runs(
    messages: Iterable[MessageLike | Any],
    *,
    chunk_separator: str = "\n",
) -> list[Message]:
    """Merge consecutive messages of the same type.

    ``ToolMessage`` and ``ToolMessageChunk`` are never merged because each is
    associated with a distinct tool call id.  Merging preserves every field of
    the merged messages (including ``tool_calls`` / ``invalid_tool_calls`` /
    ``usage_metadata`` / ``tool_call_chunks`` and any extra fields), matching
    LangChain's field-preserving behaviour rather than dropping them.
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
                result[-1] = _merge_message_pair(
                    previous,
                    message,
                    chunk_separator=chunk_separator,
                )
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


def _aggregate_tool_call_chunks(
    chunks: Sequence[AIMessageChunk],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Group streamed ``tool_call_chunks`` by index/id and parse their args.

    Chunk ``args`` fragments are concatenated per group, then parsed as JSON;
    a group whose accumulated args are not a JSON object becomes an
    ``invalid_tool_call`` (raw args preserved) instead of being dropped.
    """
    groups: dict[Any, dict[str, Any]] = {}
    order: list[Any] = []
    for chunk in chunks:
        for tool_call_chunk in chunk.tool_call_chunks:
            key = tool_call_chunk.get("index")
            if key is None:
                key = tool_call_chunk.get("id")
            if key is None:
                key = f"__anon_{len(order)}"
            if key not in groups:
                groups[key] = {
                    "type": "tool_call",
                    "id": tool_call_chunk.get("id"),
                    "name": tool_call_chunk.get("name"),
                    "args": "",
                }
                order.append(key)
            group = groups[key]
            if tool_call_chunk.get("id"):
                group["id"] = tool_call_chunk["id"]
            if tool_call_chunk.get("name"):
                group["name"] = tool_call_chunk["name"]
            args = tool_call_chunk.get("args") or ""
            if isinstance(args, str):
                group["args"] += args
            elif args is not None:
                group["args"] = args

    tool_calls: list[dict[str, Any]] = []
    invalid_tool_calls: list[dict[str, Any]] = []
    for key in order:
        group = groups[key]
        raw_args = group["args"]
        parsed: Any = None
        if isinstance(raw_args, str):
            if raw_args.strip():
                try:
                    parsed = json.loads(raw_args)
                except json.JSONDecodeError:
                    parsed = None
            else:
                parsed = {}
        elif isinstance(raw_args, dict):
            parsed = raw_args
        if isinstance(parsed, dict):
            tool_calls.append(
                {
                    "type": "tool_call",
                    "id": group["id"],
                    "name": group["name"] or "",
                    "args": parsed,
                }
            )
        else:
            invalid_tool_calls.append(
                {
                    "type": "invalid_tool_call",
                    "id": group["id"],
                    "name": group["name"],
                    "args": raw_args if isinstance(raw_args, str) else str(raw_args),
                    "error": "tool call arguments are not a JSON object",
                }
            )
    return tool_calls, invalid_tool_calls


def aggregate_message_chunks(chunks: Iterable[AIMessageChunk]) -> AIMessage:
    """Aggregate streamed :class:`AIMessageChunk` fragments into one message.

    Content fragments are concatenated (no separator), metadata dictionaries
    are merged (later chunks win), usage metadata is summed numerically, and
    ``tool_call_chunks`` are grouped by index/id with their argument fragments
    concatenated and parsed into complete ``tool_calls`` (or
    ``invalid_tool_calls``).  This is the Q56 ``tool_call_chunks`` →
    ``tool_calls`` aggregation used before tool execution.
    """
    chunk_list = list(chunks)
    if not chunk_list:
        return AIMessage()

    content: str | list[str | dict[str, Any]] = chunk_list[0].content
    for chunk in chunk_list[1:]:
        content = _merge_content(content, chunk.content, chunk_separator="")

    additional_kwargs: dict[str, Any] = {}
    response_metadata: dict[str, Any] = {}
    usage_metadata: dict[str, Any] | None = None
    for chunk in chunk_list:
        additional_kwargs.update(chunk.additional_kwargs)
        response_metadata.update(chunk.response_metadata)
        usage_metadata = _merge_usage(usage_metadata, chunk.usage_metadata)

    message_id = next((chunk.id for chunk in chunk_list if chunk.id), None)
    name = next((chunk.name for chunk in chunk_list if chunk.name), None)
    tool_calls, invalid_tool_calls = _aggregate_tool_call_chunks(chunk_list)

    return AIMessage(
        content=content,
        id=message_id,
        name=name,
        additional_kwargs=additional_kwargs,
        response_metadata=response_metadata,
        tool_calls=tool_calls,
        invalid_tool_calls=invalid_tool_calls,
        usage_metadata=usage_metadata,
    )
