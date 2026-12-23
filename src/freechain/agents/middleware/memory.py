"""Long-term memory middleware (AGENTS.md Q16 / Q84, M3 P4).

Exposes the freegraph ``Store`` passed to ``create_agent(store=...)`` as
explicit long-term memory tools (short-term memory stays in state/messages +
checkpointer; Q16):

* ``write_memory(key, content)`` — store/overwrite a memory entry;
* ``read_memory(key)`` — read one entry;
* ``search_memories(query=None, limit=10)`` — list/filter entries;
* ``delete_memory(key)`` — delete an entry.

The store is reached through the injected :class:`ToolRuntime` (Q52) and never
stored in persisted State.  Missing store raises an explicit ``ToolException``.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from freechain.tools import Tool, ToolException, ToolRuntime, tool

from .base import AgentMiddleware

__all__ = ["MemoryMiddleware"]


def _item_content(value: Any) -> str:
    if isinstance(value, dict):
        content = value.get("content")
        if isinstance(content, str):
            return content
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)


class MemoryMiddleware(AgentMiddleware):
    """Inject store-backed long-term memory tools."""

    def __init__(
        self,
        namespace: str | Sequence[str] = "memories",
        *,
        read_only: bool = False,
    ) -> None:
        ns: tuple[str, ...]
        if isinstance(namespace, str):
            ns = (namespace,)
        else:
            ns = tuple(namespace)
        if not ns or any(not isinstance(part, str) or not part for part in ns):
            raise ValueError("namespace must contain non-empty string segments")
        self.namespace: tuple[str, ...] = ns
        self.read_only = read_only

        def _require_store(runtime: ToolRuntime) -> Any:
            store = runtime.store
            if store is None:
                raise ToolException(
                    "MemoryMiddleware requires a freegraph Store; pass store=... to create_agent"
                )
            return store

        @tool
        def read_memory(key: str, runtime: ToolRuntime) -> str:
            """Read a previously stored long-term memory entry by key."""
            store = _require_store(runtime)
            item = store.get(self.namespace, key)
            if item is None:
                return f"No memory found for key '{key}'."
            return _item_content(getattr(item, "value", item))

        @tool
        def search_memories(
            runtime: ToolRuntime,
            query: str | None = None,
            limit: int = 10,
        ) -> str:
            """Search long-term memories (substring filter on content), newest first."""
            store = _require_store(runtime)
            if limit <= 0:
                raise ToolException("limit must be > 0")
            fetch_limit = limit if query is None else 1000
            items = store.search(self.namespace, limit=fetch_limit)
            items = sorted(
                items, key=lambda item: str(getattr(item, "updated_at", "")), reverse=True
            )
            lines: list[str] = []
            needle = query.lower() if query is not None else None
            for item in items:
                content = _item_content(item.value)
                if needle is not None and needle not in content.lower():
                    continue
                lines.append(f"{item.key}: {content}")
                if len(lines) >= limit:
                    break
            return "\n".join(lines) if lines else "No memories found."

        tools: list[Tool] = [read_memory, search_memories]
        if not read_only:

            @tool
            def write_memory(key: str, content: str, runtime: ToolRuntime) -> str:
                """Store or overwrite a long-term memory entry."""
                store = _require_store(runtime)
                store.put(self.namespace, key, {"content": content})
                return f"Stored memory '{key}'."

            @tool
            def delete_memory(key: str, runtime: ToolRuntime) -> str:
                """Delete a long-term memory entry by key."""
                store = _require_store(runtime)
                existing = store.get(self.namespace, key)
                if existing is None:
                    return f"No memory found for key '{key}'."
                store.delete(self.namespace, key)
                return f"Deleted memory '{key}'."

            tools.extend([write_memory, delete_memory])

        self.tools: tuple[Tool, ...] = tuple(tools)
