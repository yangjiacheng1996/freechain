"""freechain message system.

Modern, LangChain-compatible message types built on Pydantic v2, plus the
standard content-block vocabulary and the conversion / utility helpers.

The message reducer and state schema are **reused from freegraph** (not
reimplemented): ``add_messages`` / ``MessagesState`` / ``RemoveMessage`` come
from the freegraph public surface so there is exactly one reducer
implementation.  freechain messages satisfy freegraph's duck contract (a
readable/writable ``.id``), so they flow through ``add_messages`` unchanged.
"""

from __future__ import annotations

from freegraph.contracts import REMOVE_ALL_MESSAGES, Message, MessagesState, RemoveMessage
from freegraph.graph import add_messages

from .base import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
    ToolMessageChunk,
)
from .content import (
    KNOWN_BLOCK_TYPES,
    Annotation,
    AudioContentBlock,
    Citation,
    ContentBlock,
    DataContentBlock,
    FileContentBlock,
    ImageContentBlock,
    InvalidToolCall,
    NonStandardAnnotation,
    NonStandardContentBlock,
    ReasoningContentBlock,
    RefusalContentBlock,
    ServerToolCall,
    ServerToolCallChunk,
    ServerToolResult,
    TextContentBlock,
    ToolCall,
    ToolCallChunk,
    ToolContentBlock,
    VideoContentBlock,
)
from .convert import (
    MessageLike,
    convert_to_messages,
    convert_to_openai_messages,
    message_from_dict,
    message_to_dict,
    messages_from_dict,
    messages_to_dict,
)
from .utils import aggregate_message_chunks, filter_messages, merge_message_runs, trim_messages

__all__ = [
    # message classes
    "AIMessage",
    "AIMessageChunk",
    "BaseMessage",
    "HumanMessage",
    "SystemMessage",
    "ToolMessage",
    "ToolMessageChunk",
    # reused from freegraph (single reducer implementation)
    "REMOVE_ALL_MESSAGES",
    "Message",
    "MessagesState",
    "RemoveMessage",
    "add_messages",
    # content-block vocabulary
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
    # conversion helpers
    "MessageLike",
    "convert_to_messages",
    "convert_to_openai_messages",
    "message_from_dict",
    "message_to_dict",
    "messages_from_dict",
    "messages_to_dict",
    # message utilities
    "aggregate_message_chunks",
    "filter_messages",
    "merge_message_runs",
    "trim_messages",
]
