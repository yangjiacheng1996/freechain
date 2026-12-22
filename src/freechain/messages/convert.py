"""Message conversion helpers.

These functions form the boundary between freechain messages and plain data or
external message-like objects.  freechain never imports LangChain; external
objects are converted structurally through duck typing.
"""

from __future__ import annotations

import json
import re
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
    "openai_content_to_blocks",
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
            texts: list[str] = []
            for block in blocks:
                if isinstance(block, str):
                    texts.append(block)
                    continue
                text = block.get("text")
                if not isinstance(text, str):
                    raise ValueError("text content block requires a string 'text' key")
                texts.append(text)
            return "\n".join(texts)
    parts: list[Any] = []
    for block in blocks:
        if isinstance(block, str):
            parts.append(_text_block(block))
        else:
            parts.extend(_block_to_openai_parts(block))
    return parts


def _block_to_openai_parts(block: dict[str, Any]) -> list[dict[str, Any]]:
    """Translate one freechain content block into OpenAI chat-completions parts."""
    block_type = block.get("type")
    if block_type == "text":
        text = block.get("text")
        if not isinstance(text, str):
            raise ValueError("text content block requires a string 'text' key")
        return [{"type": "text", "text": text}]
    if block_type in ("image", "audio", "video", "file"):
        return [_data_block_to_openai_part(block_type, block)]
    # tool-call / reasoning / refusal / unknown blocks: leave as-is (the
    # caller decides via ``pass_through_unknown_blocks`` whether they reach
    # the provider; tool calls are normally carried in ``tool_calls``).
    return [block]


def _require_str(block: dict[str, Any], key: str) -> str:
    value = block.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key!r} content block requires a string {key!r}")
    return value


def _data_block_to_openai_part(block_type: str, block: dict[str, Any]) -> dict[str, Any]:
    if block_type == "image":
        url = block.get("url")
        base64 = block.get("base64")
        if isinstance(url, str) and url:
            image_url: dict[str, Any] = {"url": url}
        elif isinstance(base64, str) and base64:
            mime_type = _require_str(block, "mime_type")
            image_url = {"url": f"data:{mime_type};base64,{base64}"}
        else:
            raise ValueError("image content block requires 'url' or 'base64'")
        detail = (block.get("extras") or {}).get("detail")
        if detail:
            image_url["detail"] = detail
        return {"type": "image_url", "image_url": image_url}
    if block_type == "audio":
        base64 = _require_str(block, "base64")
        mime_type = _require_str(block, "mime_type")
        return {
            "type": "input_audio",
            "input_audio": {"data": base64, "format": mime_type.split("/")[-1]},
        }
    if block_type == "file":
        file_id = block.get("file_id")
        base64 = block.get("base64")
        url = block.get("url")
        if isinstance(file_id, str) and file_id:
            return {"type": "file", "file": {"file_id": file_id}}
        if isinstance(base64, str) and base64:
            mime_type = _require_str(block, "mime_type")
            filename = block.get("filename")
            if not isinstance(filename, str) or not filename:
                filename = (block.get("extras") or {}).get("filename")
            if not isinstance(filename, str) or not filename:
                filename = "FREECHAIN_AUTOGENERATED"
            return {
                "type": "file",
                "file": {
                    "file_data": f"data:{mime_type};base64,{base64}",
                    "filename": filename,
                },
            }
        if isinstance(url, str) and url:
            raise ValueError(
                "OpenAI Chat Completions does not support file URLs; "
                "use 'file_id' or 'base64' (+ 'mime_type') for file blocks"
            )
        raise ValueError("file content block requires 'file_id' or 'base64'")
    raise ValueError("video content blocks are not supported by the OpenAI Chat Completions format")


_DATA_URI_RE = re.compile(r"^data:(?P<mime_type>[^;]+);base64,(?P<data>.+)$")


def _parse_data_uri(uri: str) -> dict[str, str] | None:
    """Parse ``data:<mime>;base64,<data>``; ``None`` when it does not match."""
    match = _DATA_URI_RE.match(uri)
    if match is None:
        return None
    return {"mime_type": match.group("mime_type"), "data": match.group("data")}


def openai_content_to_blocks(content: Any) -> Any:
    """Translate OpenAI chat-completions content into freechain content blocks.

    Maps ``image_url`` → ``image`` (data URIs become ``base64`` + ``mime_type``),
    ``input_audio`` → ``audio`` and ``file`` → ``file`` (``file_data`` data URIs
    become ``base64`` + ``mime_type``); ``text`` parts and unknown parts pass
    through (unknown dicts are wrapped as ``non_standard`` blocks by
    :attr:`BaseMessage.content_blocks`).  Strings and ``None`` are returned
    unchanged.
    """
    if content is None or isinstance(content, str):
        return content if content is not None else ""
    if not isinstance(content, list):
        return content
    blocks: list[Any] = []
    for part in content:
        if not isinstance(part, dict):
            blocks.append(part)
            continue
        part_type = part.get("type")
        if part_type == "image_url":
            image_url = part.get("image_url")
            url = image_url.get("url") if isinstance(image_url, dict) else image_url
            if isinstance(url, str) and url:
                parsed = _parse_data_uri(url)
                if parsed is not None:
                    blocks.append(
                        {
                            "type": "image",
                            "base64": parsed["data"],
                            "mime_type": parsed["mime_type"],
                        }
                    )
                else:
                    blocks.append({"type": "image", "url": url})
            else:
                blocks.append(part)
            continue
        if part_type == "input_audio":
            audio = part.get("input_audio")
            data = audio.get("data") if isinstance(audio, dict) else None
            fmt = audio.get("format") if isinstance(audio, dict) else None
            if isinstance(data, str) and data and isinstance(fmt, str) and fmt:
                blocks.append(
                    {
                        "type": "audio",
                        "base64": data,
                        "mime_type": f"audio/{fmt}",
                    }
                )
            else:
                blocks.append(part)
            continue
        if part_type == "file":
            file_payload = part.get("file")
            if isinstance(file_payload, dict):
                file_id = file_payload.get("file_id")
                file_data = file_payload.get("file_data")
                if isinstance(file_id, str) and file_id:
                    blocks.append({"type": "file", "file_id": file_id})
                elif isinstance(file_data, str) and file_data:
                    parsed = _parse_data_uri(file_data)
                    if parsed is not None:
                        file_block: dict[str, Any] = {
                            "type": "file",
                            "base64": parsed["data"],
                            "mime_type": parsed["mime_type"],
                        }
                        filename = file_payload.get("filename")
                        if isinstance(filename, str) and filename:
                            file_block["filename"] = filename
                        blocks.append(file_block)
                    else:
                        blocks.append(part)
                else:
                    blocks.append(part)
            else:
                blocks.append(part)
            continue
        blocks.append(part)
    return blocks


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
        if text_format == "block" and content:
            result["content"] = [{"type": "text", "text": content}]
        else:
            result["content"] = content
    elif content:
        result["content"] = _blocks_to_openai_content(
            list(content),
            text_format=text_format,
            pass_through_unknown_blocks=pass_through_unknown_blocks,
        )
    else:
        result["content"] = "" if text_format == "string" else []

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

    Content translation (Q40 multimodal): text blocks become ``text`` parts;
    ``image`` blocks become ``image_url`` (``url`` or a ``data:<mime>;base64``
    URI built from ``base64`` + ``mime_type``, ``extras.detail`` preserved);
    ``audio`` blocks become ``input_audio`` (``base64`` required, ``format``
    from ``mime_type``); ``file`` blocks become ``file`` (``file_id`` or
    ``file_data`` built from ``base64`` + ``mime_type``; chat completions do
    not support file URLs); ``video`` blocks are unsupported (matching the
    OpenAI chat-completions format — ``ValueError``).

    ``text_format`` controls text-only content: ``"string"`` joins all-text
    blocks into one string, ``"block"`` keeps parts; content with any
    non-text block is always emitted as parts.  Unknown blocks pass through
    when ``pass_through_unknown_blocks`` (default), otherwise ``ValueError``.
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
