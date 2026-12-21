"""Standard content blocks for freechain messages.

The block types are ``TypedDict`` definitions so that blocks remain plain JSON
compatible dictionaries at runtime.  Provider specific extra keys are therefore
preserved instead of being stripped by a validation model.
"""

from __future__ import annotations

from typing import Any, Literal, NotRequired, Required, TypedDict

__all__ = [
    "Annotation",
    "AudioContentBlock",
    "Citation",
    "ContentBlock",
    "DataContentBlock",
    "FileContentBlock",
    "ImageContentBlock",
    "InvalidToolCall",
    "KNOWN_BLOCK_TYPES",
    "NonStandardAnnotation",
    "NonStandardContentBlock",
    "ReasoningContentBlock",
    "RefusalContentBlock",
    "ServerToolCall",
    "ServerToolCallChunk",
    "ServerToolResult",
    "TextContentBlock",
    "ToolCall",
    "ToolCallChunk",
    "ToolContentBlock",
    "VideoContentBlock",
]


class Citation(TypedDict, total=False):
    """Citation annotation attached to text content."""

    type: Required[Literal["citation"]]
    id: NotRequired[str]
    url: NotRequired[str]
    title: NotRequired[str]
    start_index: NotRequired[int]
    end_index: NotRequired[int]
    cited_text: NotRequired[str]
    extras: NotRequired[dict[str, Any]]


class NonStandardAnnotation(TypedDict, total=False):
    """Provider specific annotation payload."""

    type: Required[Literal["non_standard_annotation"]]
    id: NotRequired[str]
    value: Required[dict[str, Any]]


Annotation = Citation | NonStandardAnnotation


class TextContentBlock(TypedDict, total=False):
    """Text content."""

    type: Required[Literal["text"]]
    id: NotRequired[str]
    text: Required[str]
    annotations: NotRequired[list[Annotation]]
    index: NotRequired[int | str]
    extras: NotRequired[dict[str, Any]]


class ToolCall(TypedDict, total=False):
    """A model request to call a tool."""

    type: Required[Literal["tool_call"]]
    id: NotRequired[str | None]
    name: Required[str]
    args: Required[dict[str, Any]]
    index: NotRequired[int | str]
    extras: NotRequired[dict[str, Any]]


class ToolCallChunk(TypedDict, total=False):
    """A streamed fragment of a tool call."""

    type: Required[Literal["tool_call_chunk"]]
    id: NotRequired[str | None]
    name: NotRequired[str | None]
    args: NotRequired[str | None]
    index: NotRequired[int | str]
    extras: NotRequired[dict[str, Any]]


class InvalidToolCall(TypedDict, total=False):
    """A tool call that could not be parsed or validated."""

    type: Required[Literal["invalid_tool_call"]]
    id: NotRequired[str | None]
    name: NotRequired[str | None]
    args: NotRequired[str | None]
    error: NotRequired[str | None]
    index: NotRequired[int | str]
    extras: NotRequired[dict[str, Any]]


class ServerToolCall(TypedDict, total=False):
    """A tool call executed server side by the provider."""

    type: Required[Literal["server_tool_call"]]
    id: Required[str]
    name: Required[str]
    args: Required[dict[str, Any]]
    index: NotRequired[int | str]
    extras: NotRequired[dict[str, Any]]


class ServerToolCallChunk(TypedDict, total=False):
    """A streamed fragment of a server side tool call."""

    type: Required[Literal["server_tool_call_chunk"]]
    id: NotRequired[str]
    name: NotRequired[str]
    args: NotRequired[str]
    index: NotRequired[int | str]
    extras: NotRequired[dict[str, Any]]


class ServerToolResult(TypedDict, total=False):
    """Result of a server side tool call."""

    type: Required[Literal["server_tool_result"]]
    id: NotRequired[str]
    tool_call_id: Required[str]
    status: Required[Literal["success", "error"]]
    output: NotRequired[Any]
    index: NotRequired[int | str]
    extras: NotRequired[dict[str, Any]]


class ReasoningContentBlock(TypedDict, total=False):
    """Model reasoning / thinking content."""

    type: Required[Literal["reasoning"]]
    id: NotRequired[str]
    reasoning: NotRequired[str]
    index: NotRequired[int | str]
    extras: NotRequired[dict[str, Any]]


class RefusalContentBlock(TypedDict, total=False):
    """An explicit provider reported refusal."""

    type: Required[Literal["refusal"]]
    refusal: Required[str]
    id: NotRequired[str]
    index: NotRequired[int | str]
    extras: NotRequired[dict[str, Any]]


class ImageContentBlock(TypedDict, total=False):
    """Image content."""

    type: Required[Literal["image"]]
    id: NotRequired[str]
    file_id: NotRequired[str]
    mime_type: NotRequired[str]
    index: NotRequired[int | str]
    url: NotRequired[str]
    base64: NotRequired[str]
    extras: NotRequired[dict[str, Any]]


class VideoContentBlock(TypedDict, total=False):
    """Video content."""

    type: Required[Literal["video"]]
    id: NotRequired[str]
    file_id: NotRequired[str]
    mime_type: NotRequired[str]
    index: NotRequired[int | str]
    url: NotRequired[str]
    base64: NotRequired[str]
    extras: NotRequired[dict[str, Any]]


class AudioContentBlock(TypedDict, total=False):
    """Audio content."""

    type: Required[Literal["audio"]]
    id: NotRequired[str]
    file_id: NotRequired[str]
    mime_type: NotRequired[str]
    index: NotRequired[int | str]
    url: NotRequired[str]
    base64: NotRequired[str]
    extras: NotRequired[dict[str, Any]]


class FileContentBlock(TypedDict, total=False):
    """File content that does not fit a more specific modality."""

    type: Required[Literal["file"]]
    id: NotRequired[str]
    file_id: NotRequired[str]
    mime_type: NotRequired[str]
    index: NotRequired[int | str]
    url: NotRequired[str]
    base64: NotRequired[str]
    extras: NotRequired[dict[str, Any]]


class NonStandardContentBlock(TypedDict, total=False):
    """Provider specific content payload that has no standard block yet."""

    type: Required[Literal["non_standard"]]
    id: NotRequired[str]
    value: Required[dict[str, Any]]
    index: NotRequired[int | str]


DataContentBlock = ImageContentBlock | VideoContentBlock | AudioContentBlock | FileContentBlock
ToolContentBlock = (
    ToolCall | ToolCallChunk | ServerToolCall | ServerToolCallChunk | ServerToolResult
)
ContentBlock = (
    TextContentBlock
    | InvalidToolCall
    | ReasoningContentBlock
    | RefusalContentBlock
    | NonStandardContentBlock
    | DataContentBlock
    | ToolContentBlock
)

KNOWN_BLOCK_TYPES = frozenset(
    {
        "text",
        "reasoning",
        "refusal",
        "tool_call",
        "invalid_tool_call",
        "tool_call_chunk",
        "image",
        "audio",
        "file",
        "video",
        "server_tool_call",
        "server_tool_call_chunk",
        "server_tool_result",
        "non_standard",
    }
)
