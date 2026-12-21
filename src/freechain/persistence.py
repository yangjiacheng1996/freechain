"""Persistence integration (AGENTS.md Q38).

freechain message classes are Pydantic v2 models.  freegraph's SQLite
checkpointing persists State values as JSON and, for non-built-in types, only
through types **explicitly registered** via
``SqliteSaver.with_registered_types``.  freegraph matches the concrete
``type(obj)`` exactly (a parent registration does **not** cover subclasses), so
every concrete message class that can appear in persisted State must be
registered on both the writer and the reader side.

This module provides the registry of freechain message types with stable
``type_id``s and a helper to register them on a saver.  ``MemorySaver`` uses
deepcopy and needs no registration; ``AsyncSqliteSaver`` subclasses
``SqliteSaver`` and inherits the same registration capability.

Usage::

    import sqlite3
    from freegraph.persistence import SqliteSaver
    from freechain.persistence import register_message_types

    saver = register_message_types(SqliteSaver(sqlite3.connect("agent.db")))
    agent = create_agent(model, tools, checkpointer=saver)
"""

from __future__ import annotations

from freegraph.persistence import SqliteSaver, TypeCodec

from .messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    SystemMessage,
    ToolMessage,
    ToolMessageChunk,
)

__all__ = ["MESSAGE_TYPE_CODECS", "message_type_id", "register_message_types"]

#: Stable ``type_id`` prefix.  Versioned so future refactors of module paths or
#: class names do not invalidate already-persisted checkpoints (Q38).
TYPE_ID_PREFIX = "freechain.message.v1."

#: The concrete message classes that can appear in persisted State.  Registered
#: individually because freegraph matches ``type(obj)`` exactly.
_MESSAGE_CLASSES = (
    SystemMessage,
    HumanMessage,
    AIMessage,
    AIMessageChunk,
    ToolMessage,
    ToolMessageChunk,
)


def message_type_id(cls_name: str) -> str:
    """Return the stable ``type_id`` for a message class name."""
    return f"{TYPE_ID_PREFIX}{cls_name}"


#: Type codecs for every concrete freechain message class.  The default
#: encoder/decoder use the Pydantic duck protocol (``model_dump(mode="json")``
#: / ``model_validate``), which round-trips these models without loss.
MESSAGE_TYPE_CODECS: tuple[TypeCodec, ...] = tuple(
    TypeCodec(cls=cls, type_id=message_type_id(cls.__name__)) for cls in _MESSAGE_CLASSES
)


def register_message_types(saver: SqliteSaver) -> SqliteSaver:
    """Register the freechain message types on ``saver``.

    Returns the registered saver (freegraph's ``with_registered_types`` makes a
    shallow clone and leaves the original untouched, so **use the return
    value**).  ``AsyncSqliteSaver`` is accepted and inherits this behavior.

    Raises ``ValueError`` if a type is registered twice on the same saver.
    """
    return saver.with_registered_types(MESSAGE_TYPE_CODECS)
