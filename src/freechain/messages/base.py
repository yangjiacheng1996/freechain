"""Core freechain message classes.

Messages are Pydantic v2 models.  The canonical content representation is the
standard ``content_blocks`` view; ``content`` remains a LangChain-compatible
view and may be a plain string or a list of content-block dictionaries.

.. _init-note:

Why every concrete message redeclares ``__init__``
-------------------------------------------------

Pydantic models are keyword-only at construction, and type checkers (mypy, with
or without the pydantic plugin) synthesize a keyword-only ``__init__`` from the
model fields for any subclass that does not define one — silently dropping a
custom ``__init__`` inherited from :class:`BaseMessage`.  To keep the
LangChain-compatible constructor (``content`` accepted positionally, plus the
``content_blocks`` convenience and ``**kwargs`` for fields) *and* keep it
type-checkable, each concrete message restates a thin ``__init__`` that simply
delegates to ``super()``.  The runtime behaviour is identical to inheritance;
the redeclaration only exists so static analysis sees the real signature.
"""

from __future__ import annotations

from typing import Any, Literal, TypeAlias, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from .content import KNOWN_BLOCK_TYPES, ContentBlock

__all__ = [
    "AIMessage",
    "AIMessageChunk",
    "BaseMessage",
    "HumanMessage",
    "SystemMessage",
    "ToolMessage",
    "ToolMessageChunk",
]

#: Accepted ``content`` shapes: a plain string, a list of content blocks (or
#: bare strings, normalized lazily by :attr:`BaseMessage.content_blocks`), or
#: ``None`` (treated as the empty string).
ContentInput: TypeAlias = str | list[str | dict[str, Any]] | None


def _text_block(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def _coerce_content(value: Any) -> Any:
    """Normalize ``None`` to the empty-string default.

    Shape validation (``str`` or ``list[str | dict]``) is delegated to the
    Pydantic field type so invalid inputs fail with a clear validation error.
    The stored ``content`` is intentionally **not** rewritten into blocks; that
    conversion happens lazily in :attr:`BaseMessage.content_blocks`, keeping
    ``content`` a faithful LangChain-compatible view of what was supplied.
    """
    if value is None:
        return ""
    return value


class BaseMessage(BaseModel):
    """Base class for all freechain messages."""

    model_config = ConfigDict(extra="allow")

    content: str | list[str | dict[str, Any]] = ""
    id: str | None = None
    name: str | None = None
    additional_kwargs: dict[str, Any] = Field(default_factory=dict)
    response_metadata: dict[str, Any] = Field(default_factory=dict)
    type: str = "base"

    @model_validator(mode="before")
    @classmethod
    def _accept_content_blocks(cls, data: Any) -> Any:
        if isinstance(data, dict) and "content_blocks" in data:
            data = dict(data)  # copy: never mutate the caller's dict
            data["content"] = data.pop("content_blocks")
        return data

    @field_validator("content", mode="before")
    @classmethod
    def _coerce_content_field(cls, value: Any) -> Any:
        return _coerce_content(value)

    def __init__(
        self,
        content: ContentInput = None,
        content_blocks: list[ContentBlock] | None = None,
        **kwargs: Any,
    ) -> None:
        # ``content_blocks`` takes precedence when supplied, matching the
        # LangChain-compatible constructor shape (content is positional or
        # keyword; both are ordinary parameters, not positional-only).
        if content_blocks is not None:
            super().__init__(content=content_blocks, **kwargs)
        else:
            super().__init__(content=content, **kwargs)

    @property
    def content_blocks(self) -> list[ContentBlock]:
        """Canonical standard content-block view (derived from ``content``).

        Plain strings become ``text`` blocks; dict items whose ``type`` is a
        known block type pass through; anything else is wrapped as a
        ``non_standard`` block so provider-specific payloads are preserved
        instead of dropped.
        """
        if isinstance(self.content, str):
            return [cast("ContentBlock", _text_block(self.content))] if self.content else []
        blocks: list[ContentBlock] = []
        for item in self.content:
            if isinstance(item, str):
                blocks.append(cast("ContentBlock", _text_block(item)))
            else:
                # dict per the ``list[str | dict]`` field type
                if item.get("type") in KNOWN_BLOCK_TYPES:
                    blocks.append(cast("ContentBlock", item))
                else:
                    blocks.append(cast("ContentBlock", {"type": "non_standard", "value": item}))
        return blocks

    @property
    def text(self) -> str:
        """Concatenated text view over all text blocks."""
        chunks: list[str] = []
        for block in self.content_blocks:
            if block.get("type") == "text":
                text = block.get("text")
                if isinstance(text, str):
                    chunks.append(text)
        return "\n".join(chunks)


class SystemMessage(BaseMessage):
    """System instruction message."""

    type: str = "system"

    def __init__(
        self,
        content: ContentInput = None,
        content_blocks: list[ContentBlock] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(content, content_blocks, **kwargs)


class HumanMessage(BaseMessage):
    """User / human message."""

    type: str = "human"

    def __init__(
        self,
        content: ContentInput = None,
        content_blocks: list[ContentBlock] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(content, content_blocks, **kwargs)


class AIMessage(BaseMessage):
    """Model output message, including tool calls."""

    type: str = "ai"
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    invalid_tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    usage_metadata: dict[str, Any] | None = None

    @field_validator("tool_calls", "invalid_tool_calls", mode="before")
    @classmethod
    def _normalize_tool_calls(cls, value: Any, info: ValidationInfo) -> Any:
        if value is None:
            return []
        if not isinstance(value, list):
            raise TypeError(f"tool calls must be a list, got {type(value).__name__}")
        default_type = (
            "invalid_tool_call" if info.field_name == "invalid_tool_calls" else "tool_call"
        )
        normalized: list[dict[str, Any]] = []
        for index, item in enumerate(value):
            if not isinstance(item, dict):
                raise TypeError(f"{info.field_name}[{index}] must be a dict")
            item = dict(item)
            item.setdefault("type", default_type)
            normalized.append(item)
        return normalized

    def __init__(
        self,
        content: ContentInput = None,
        content_blocks: list[ContentBlock] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(content, content_blocks, **kwargs)


class AIMessageChunk(AIMessage):
    """Streaming fragment of an AI message."""

    type: str = "AIMessageChunk"
    tool_call_chunks: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("tool_call_chunks", mode="before")
    @classmethod
    def _normalize_tool_call_chunks(cls, value: Any) -> Any:
        if value is None:
            return []
        if not isinstance(value, list):
            raise TypeError(f"tool_call_chunks must be a list, got {type(value).__name__}")
        normalized: list[dict[str, Any]] = []
        for index, item in enumerate(value):
            if not isinstance(item, dict):
                raise TypeError(f"tool_call_chunks[{index}] must be a dict")
            item = dict(item)
            item.setdefault("type", "tool_call_chunk")
            normalized.append(item)
        return normalized

    def __init__(
        self,
        content: ContentInput = None,
        content_blocks: list[ContentBlock] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(content, content_blocks, **kwargs)


class ToolMessage(BaseMessage):
    """Result of executing one tool call."""

    type: str = "tool"
    tool_call_id: str
    status: Literal["success", "error"] = "success"
    artifact: Any | None = None

    def __init__(
        self,
        content: ContentInput = None,
        content_blocks: list[ContentBlock] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(content, content_blocks, **kwargs)


class ToolMessageChunk(ToolMessage):
    """Streaming fragment of a tool message."""

    type: str = "ToolMessageChunk"

    def __init__(
        self,
        content: ContentInput = None,
        content_blocks: list[ContentBlock] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(content, content_blocks, **kwargs)
