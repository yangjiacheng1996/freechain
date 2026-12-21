"""Message conversion helpers.

These functions form the boundary between freechain messages and plain data or
external message-like objects.  freechain never imports LangChain; external
objects are converted structurally through duck typing.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from typing import Any, TypeAlias

from freegraph.contracts import RemoveMessage

from .base import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
    ToolMessageChunk,
)
from .content import KNOWN_BLOCK_TYPES

__all__ = [
    "MessageLike",
    "convert_to_messages",
    "convert_to_openai_messages",
    "message_from_dict",
    "message_to_dict",
    "messages_from_dict",
    "messages_to_dict",
]

MessageLike: TypeAlias = BaseMessage | RemoveMessage | str | tuple[str, Any] | dict[str, Any]

_TYPE_TO_CLASS: dict[str, type[BaseMessage]] = {
    "system": SystemMessage,
    "human": HumanMessage,
    "ai": AIMessage,
    "AIMessageChunk": AIMessageChunk,
    "tool": ToolMessage,
    "ToolMessageChunk": ToolMessageChunk,
}

_EXTERNAL_TYPE_ALIASES: dict[str, str] = {
    "user": "human",
    "assistant": "ai",
    "developer": "system",
    "HumanMessage": "human",
    "HumanMessageChunk": "human",
    "AIMessage": "ai",
    "AIMessageChunk": "ai",
    "SystemMessage": "system",
    "SystemMessageChunk": "system",
    "ToolMessage": "tool",
    "ToolMessageChunk": "tool",
}


def _text_block(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def _normalize_content(content: Any) -> str | list[str | dict[str, Any]]:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        normalized: list[str | dict[str, Any]] = []
        for item in content:
            if isinstance(item, str):
                normalized.append(item)
            elif isinstance(item, dict):
                normalized.append(item)
            else:
                normalized.append(str(item))
        return normalized
    return str(content)


def _normalize_openai_tool_calls(tool_calls: Any) -> list[dict[str, Any]]:
    if tool_calls is None:
        return []
    if not isinstance(tool_calls, list):
        raise TypeError(f"tool_calls must be a list, got {type(tool_calls).__name__}")
    normalized: list[dict[str, Any]] = []
    for item in tool_calls:
        if not isinstance(item, dict):
            raise TypeError("each tool call must be a dict")
        if "function" in item and "name" not in item:
            function = item["function"]
            if not isinstance(function, dict):
                raise TypeError("OpenAI tool call 'function' must be a dict")
            args = function.get("arguments", {})
            if isinstance(args, str):
                args = json.loads(args)
            normalized.append(
                {
                    "type": "tool_call",
                    "id": item.get("id"),
                    "name": function.get("name"),
                    "args": args,
                }
            )
        else:
            normalized.append(dict(item))
    return normalized


def _extract_external_fields(message: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for name in (
        "content",
        "id",
        "name",
        "additional_kwargs",
        "response_metadata",
        "tool_calls",
        "invalid_tool_calls",
        "tool_call_chunks",
        "usage_metadata",
        "tool_call_id",
        "status",
        "artifact",
    ):
        try:
            value = getattr(message, name)
        except AttributeError:
            continue
        if value is not None:
            fields[name] = value
    return fields


def _create_message(
    message_type: str,
    content: Any,
    **kwargs: Any,
) -> BaseMessage | RemoveMessage:
    resolved = _EXTERNAL_TYPE_ALIASES.get(message_type, message_type)
    if resolved == "remove":
        message_id = kwargs.get("id")
        if not isinstance(message_id, str) or not message_id:
            raise ValueError("RemoveMessage requires a non-empty string 'id'")
        return RemoveMessage(id=message_id)

    cls = _TYPE_TO_CLASS.get(resolved)
    if cls is None:
        raise ValueError(
            f"unsupported message type {message_type!r}; expected one of "
            + ", ".join(sorted({*_TYPE_TO_CLASS, "remove"}))
        )

    known_fields = frozenset(
        {
            "id",
            "name",
            "additional_kwargs",
            "response_metadata",
            "invalid_tool_calls",
            "tool_call_chunks",
            "usage_metadata",
            "artifact",
            "status",
            "tool_call_id",
        }
    )
    payload: dict[str, Any] = {"content": _normalize_content(content)}
    for name in known_fields:
        if name in kwargs and kwargs[name] is not None:
            payload[name] = kwargs[name]
    if "tool_calls" in kwargs and kwargs["tool_calls"] is not None:
        payload["tool_calls"] = _normalize_openai_tool_calls(kwargs["tool_calls"])
    if cls in (ToolMessage, ToolMessageChunk):
        tool_call_id = kwargs.get("tool_call_id")
        if not isinstance(tool_call_id, str) or not tool_call_id:
            raise ValueError(f"{cls.__name__} requires a non-empty string 'tool_call_id'")
        payload["tool_call_id"] = tool_call_id
    # Preserve extra fields (``extra="allow"``) instead of silently dropping
    # them; ``type`` is owned by the resolved class.
    for key, value in kwargs.items():
        if key in {"content", "type", "tool_calls"} or key in known_fields:
            continue
        if value is not None:
            payload[key] = value
    return cls(**payload)


def _convert_one(message: MessageLike | Any) -> BaseMessage | RemoveMessage:
    if isinstance(message, (BaseMessage, RemoveMessage)):
        return message
    if isinstance(message, str):
        return _create_message("human", message)
    if isinstance(message, tuple):
        if len(message) != 2:
            raise ValueError("message tuple must be (role, content)")
        role, content = message
        if not isinstance(role, str):
            raise ValueError("message tuple role must be a string")
        return _create_message(role, content)
    if isinstance(message, dict):
        data = dict(message)
        message_type = data.pop("role", None) or data.pop("type", None)
        if not isinstance(message_type, str):
            raise ValueError("message dict must contain 'role' or 'type'")
        content = data.pop("content", "")
        return _create_message(message_type, content, **data)

    message_type = getattr(message, "type", None)
    if not isinstance(message_type, str):
        raise NotImplementedError(f"unsupported message type: {type(message).__name__}")
    fields = _extract_external_fields(message)
    return _create_message(message_type, fields.pop("content", ""), **fields)


def convert_to_messages(messages: Iterable[MessageLike | Any]) -> list[BaseMessage | RemoveMessage]:
    """Convert message-like objects into freechain messages.

    freechain messages and freegraph ``RemoveMessage`` objects pass through.
    Strings, ``(role, content)`` tuples, role/content dicts and external
    message-like objects are converted structurally.  LangChain is never
    imported.
    """
    return [_convert_one(message) for message in messages]


def message_to_dict(message: BaseMessage | RemoveMessage) -> dict[str, Any]:
    """Serialize one message to a plain dictionary."""
    if isinstance(message, RemoveMessage):
        return {"type": "remove", "data": {"id": message.id}}
    return {"type": message.type, "data": message.model_dump()}


def messages_to_dict(messages: Sequence[BaseMessage | RemoveMessage]) -> list[dict[str, Any]]:
    """Serialize a sequence of messages."""
    return [message_to_dict(message) for message in messages]


def message_from_dict(payload: dict[str, Any]) -> BaseMessage | RemoveMessage:
    """Reconstruct a message from :func:`message_to_dict` output."""
    if not isinstance(payload, dict) or "type" not in payload or "data" not in payload:
        raise ValueError("message payload must contain 'type' and 'data'")
    message_type = payload["type"]
    data = payload["data"]
    if not isinstance(message_type, str) or not isinstance(data, dict):
        raise ValueError("message payload 'type' must be str and 'data' must be dict")
    if message_type == "remove":
        message_id = data.get("id")
        if not isinstance(message_id, str) or not message_id:
            raise ValueError("remove message payload requires non-empty 'id'")
        return RemoveMessage(id=message_id)
    return _create_message(
        message_type,
        data.get("content", ""),
        **{key: value for key, value in data.items() if key != "content"},
    )


def messages_from_dict(payloads: Sequence[dict[str, Any]]) -> list[BaseMessage | RemoveMessage]:
    """Reconstruct messages from :func:`messages_to_dict` output."""
    return [message_from_dict(payload) for payload in payloads]


def _blocks_to_openai_content(
    blocks: list[str | dict[str, Any]],
    *,
    text_format: str,
    pass_through_unknown_blocks: bool,
) -> str | list[Any]:
    if not pass_through_unknown_blocks:
        for block in blocks:
            block_type = block.get("type") if isinstance(block, dict) else "text"
            if block_type not in KNOWN_BLOCK_TYPES:
                raise ValueError(f"unknown content block type {block_type!r}")

    if text_format == "string":
        if all(isinstance(block, str) or block.get("type") == "text" for block in blocks):
            return "\n".join(
                block if isinstance(block, str) else str(block.get("text", "")) for block in blocks
            )
        return list(blocks)
    if text_format == "block":
        return [_text_block(block) if isinstance(block, str) else block for block in blocks]
    raise ValueError(f"unsupported text_format {text_format!r}")


def _one_to_openai(
    message: BaseMessage | RemoveMessage,
    *,
    text_format: str,
    include_id: bool,
    pass_through_unknown_blocks: bool,
) -> dict[str, Any]:
    if isinstance(message, RemoveMessage):
        raise ValueError("RemoveMessage cannot be converted to an OpenAI message")

    role = {
        "system": "system",
        "human": "user",
        "ai": "assistant",
        "AIMessageChunk": "assistant",
        "tool": "tool",
        "ToolMessageChunk": "tool",
    }.get(message.type)
    if role is None:
        raise ValueError(f"unsupported message type for OpenAI conversion: {message.type!r}")

    result: dict[str, Any] = {"role": role}
    if include_id and message.id is not None:
        result["id"] = message.id

    content = message.content
    if isinstance(content, str):
        result["content"] = content
    elif content:
        result["content"] = _blocks_to_openai_content(
            list(content),
            text_format=text_format,
            pass_through_unknown_blocks=pass_through_unknown_blocks,
        )
    else:
        result["content"] = ""

    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        result["tool_calls"] = [
            {
                "id": tool_call.get("id"),
                "type": "function",
                "function": {
                    "name": tool_call.get("name"),
                    "arguments": json.dumps(tool_call.get("args", {}), ensure_ascii=False),
                },
            }
            for tool_call in tool_calls
        ]
    if role == "tool":
        result["tool_call_id"] = message.tool_call_id  # type: ignore[attr-defined]
    return result


def convert_to_openai_messages(
    messages: MessageLike | Any,
    *,
    text_format: str = "string",
    include_id: bool = False,
    pass_through_unknown_blocks: bool = True,
) -> dict[str, Any] | list[dict[str, Any]]:
    """Convert freechain messages to OpenAI-compatible message dictionaries.

    Accepts a single message-like object or an iterable of them; returns a
    single dict for a single message and a list of dicts for an iterable.
    """
    if text_format not in ("string", "block"):
        raise ValueError(f"unsupported text_format {text_format!r}")

    if isinstance(messages, (BaseMessage, RemoveMessage, str, tuple, dict)):
        return _one_to_openai(
            _convert_one(messages),
            text_format=text_format,
            include_id=include_id,
            pass_through_unknown_blocks=pass_through_unknown_blocks,
        )

    try:
        converted = convert_to_messages(messages)
    except TypeError as exc:
        raise TypeError(f"unsupported messages argument: {type(messages).__name__}") from exc
    return [
        _one_to_openai(
            message,
            text_format=text_format,
            include_id=include_id,
            pass_through_unknown_blocks=pass_through_unknown_blocks,
        )
        for message in converted
    ]
