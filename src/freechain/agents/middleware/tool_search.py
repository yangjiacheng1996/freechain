"""Client-side tool search / lazy tool loading (AGENTS.md Q81 / Q84, M3 P5).

For agents with large tool catalogs, ``ToolSearchMiddleware`` hides searchable
tools from the model until they are discovered:

* initially the model only sees always-visible tools plus a ``tool_search``
  tool;
* calling ``tool_search(query=...)`` ranks the catalog with a pluggable
  :class:`ToolRetriever` (the built-in :class:`BM25ToolRetriever` is a native
  keyword BM25 implementation over tool names / descriptions / argument names),
  records the matched names in the serializable state key
  ``tool_search_loaded`` and returns their summaries;
* subsequent model calls automatically bind the loaded tools alongside the
  always-visible ones (0 graph nodes; wrapper track only).

No embedding model / vector store is built in (AGENTS.md §1.4); users can plug
their own retriever via the protocol.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, TypedDict, runtime_checkable

from freegraph.contracts import Command
from pydantic import BaseModel, ConfigDict

from freechain.messages import AIMessage, ToolMessage
from freechain.tools import Tool, ToolException, ToolRuntime

from .base import AgentMiddleware, ModelRequest

__all__ = [
    "BM25ToolRetriever",
    "SearchHit",
    "ToolRetriever",
    "ToolSearchMiddleware",
    "ToolSearchState",
]

_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")


def _tokens(text: str) -> list[str]:
    return [word.casefold() for word in _WORD.findall(text)]


def _tool_fields(tool: Tool) -> tuple[str, ...]:
    fields = [tool.name, tool.description]
    try:
        schema = tool.args_schema.model_json_schema()
    except Exception:  # pragma: no cover - defensive
        schema = {}
    properties = schema.get("properties")
    if isinstance(properties, Mapping):
        for prop_name, prop_schema in properties.items():
            if isinstance(prop_name, str):
                fields.append(prop_name)
            if isinstance(prop_schema, Mapping):
                description = prop_schema.get("description")
                if isinstance(description, str):
                    fields.append(description)
    return tuple(fields)


class _BM25:
    def __init__(
        self, documents: Sequence[Sequence[str]], k1: float = 1.2, b: float = 0.75
    ) -> None:
        self._k1 = k1
        self._b = b
        self._counts = [Counter(document) for document in documents]
        average = sum(len(document) for document in documents) / len(documents) if documents else 0
        self._lengths = [len(document) / (average or 1.0) for document in documents]
        self._having = Counter(term for count in self._counts for term in count)

    def scores(self, query: Sequence[str]) -> list[float]:
        total = len(self._counts)
        scores = [0.0] * total
        for term in set(query):
            having = self._having[term]
            if not having:
                continue
            idf = math.log(1 + (total - having + 0.5) / (having + 0.5))
            for index, count in enumerate(self._counts):
                frequency = count[term]
                if frequency:
                    norm = self._k1 * (1 - self._b + self._b * self._lengths[index])
                    scores[index] += idf * frequency * (self._k1 + 1) / (frequency + norm)
        return scores


@dataclass(frozen=True)
class SearchHit:
    """A ranked search result."""

    tool: Tool
    score: float | None = None


@runtime_checkable
class ToolRetriever(Protocol):
    """Ranks tools for a search query."""

    def retrieve(
        self, query: str, tools: Sequence[Tool], runtime: ToolRuntime
    ) -> Sequence[SearchHit]: ...


class BM25ToolRetriever:
    """Keyword BM25 retriever over tool names, descriptions and argument names."""

    def __init__(self, *, k: int = 5) -> None:
        if k <= 0:
            raise ValueError("k must be > 0")
        self.k = k

    def retrieve(self, query: str, tools: Sequence[Tool], runtime: ToolRuntime) -> list[SearchHit]:
        del runtime
        if not tools:
            return []
        documents = tuple(tuple(" ".join(_tool_fields(tool)).split()) for tool in tools)
        tokenized = tuple(_tokens(" ".join(fields)) for fields in documents)
        scores = _BM25(tokenized).scores(_tokens(query))
        exact = query.strip()
        ranked = sorted(
            (tool.name != exact, -score, tool.name, index)
            for index, (tool, score) in enumerate(zip(tools, scores, strict=True))
            if score > 0 or tool.name == exact
        )
        return [SearchHit(tools[index], scores[index]) for *_, index in ranked[: self.k]]


class ToolSearchState(TypedDict, total=False):
    """State fields owned by :class:`ToolSearchMiddleware`."""

    tool_search_loaded: list[str]


class ToolSearchQueryInput(BaseModel):
    """Arguments for the ``tool_search`` tool."""

    model_config = ConfigDict(extra="forbid")
    query: str


class ToolSearchMiddleware(AgentMiddleware):
    """Expose a ``tool_search`` tool that lazily loads catalog tools."""

    state_schema = ToolSearchState

    def __init__(
        self,
        retriever: ToolRetriever | None = None,
        *,
        searchable_tools: Sequence[str] | None = None,
        always_loaded: Sequence[str] = (),
        search_tool_name: str = "tool_search",
        max_results: int = 5,
    ) -> None:
        if retriever is not None and not hasattr(retriever, "retrieve"):
            raise TypeError("retriever must implement retrieve(query, tools, runtime)")
        if max_results <= 0:
            raise ValueError("max_results must be > 0")
        self.retriever: ToolRetriever = (
            retriever if retriever is not None else BM25ToolRetriever(k=max_results)
        )
        self.searchable_tools = list(searchable_tools) if searchable_tools is not None else None
        self.always_loaded = list(always_loaded)
        self.search_tool_name = search_tool_name
        self.max_results = max_results
        self._catalog: list[Tool] = []
        self._always: list[Tool] = []

        def tool_search(query: str, runtime: ToolRuntime) -> Command[Any]:
            """Search the tool catalog and load relevant tools for the next turn."""
            if not self._catalog:
                raise ToolException("no searchable tools are available")
            raw_hits = list(self.retriever.retrieve(query, self._catalog, runtime))
            names = {tool.name for tool in self._catalog}
            hit_names: list[str] = []
            for hit in raw_hits:
                candidate = hit.tool if isinstance(hit, SearchHit) else hit
                if not isinstance(candidate, Tool) or candidate.name not in names:
                    continue
                if candidate.name not in hit_names:
                    hit_names.append(candidate.name)
                if len(hit_names) >= self.max_results:
                    break
            existing_raw = runtime.state.get("tool_search_loaded", []) if runtime.state else []
            existing = [name for name in existing_raw if isinstance(name, str)]
            loaded = list(existing)
            for name in hit_names:
                if name not in loaded:
                    loaded.append(name)
            if hit_names:
                by_name = {tool.name: tool for tool in self._catalog}
                lines = [f"- {name}: {by_name[name].description}" for name in hit_names]
                text = (
                    "Matching tools (loaded for subsequent calls):\n"
                    + "\n".join(lines)
                    + "\n\nCall the loaded tools by their names in your next step."
                )
            else:
                text = f"No matching tools found for query {query!r}."
            message = ToolMessage(
                content=text,
                tool_call_id=runtime.tool_call_id or "",
                name=self.search_tool_name,
            )
            return Command(update={"tool_search_loaded": loaded, "messages": [message]})

        self._tool = Tool(
            tool_search,
            name=search_tool_name,
            description=(
                "Search the tool catalog for relevant tools and load them for use. "
                "Provide a natural-language query."
            ),
            args_schema=ToolSearchQueryInput,
        )
        self.tools: tuple[Tool, ...] = (self._tool,)

    def filter_tools(self, tools: Sequence[Tool]) -> Sequence[Tool]:
        all_tools = [tool for tool in tools if tool.name != self.search_tool_name]
        names = {tool.name for tool in all_tools}
        missing_always = [name for name in self.always_loaded if name not in names]
        if missing_always:
            raise ValueError(
                f"always_loaded tools not found: {missing_always}; available: {sorted(names)}"
            )
        if self.searchable_tools is None:
            searchable_names = {name for name in names if name not in self.always_loaded}
        else:
            missing_searchable = [name for name in self.searchable_tools if name not in names]
            if missing_searchable:
                raise ValueError(
                    f"searchable_tools not found: {missing_searchable}; available: {sorted(names)}"
                )
            overlap = sorted(set(self.searchable_tools) & set(self.always_loaded))
            if overlap:
                raise ValueError(f"tools cannot be both searchable and always_loaded: {overlap}")
            searchable_names = set(self.searchable_tools)
        self._catalog = [tool for tool in all_tools if tool.name in searchable_names]
        self._always = [tool for tool in all_tools if tool.name not in searchable_names]
        # The full tool list stays registered so the tool node can dispatch
        # loaded tools; wrap_model_call controls what each model call sees.
        return [*all_tools, self._tool]

    def _request_tools(self, request: ModelRequest) -> list[Tool]:
        if not self._catalog and not self._always:
            return list(request.tools)
        loaded_raw = request.state.get("tool_search_loaded", [])
        loaded_names = (
            {name for name in loaded_raw if isinstance(name, str)}
            if isinstance(loaded_raw, Sequence) and not isinstance(loaded_raw, (str, bytes))
            else set()
        )
        visible: list[Tool] = []
        seen: set[str] = set()
        for tool in self._always:
            if tool.name not in seen:
                visible.append(tool)
                seen.add(tool.name)
        for tool in self._catalog:
            if tool.name in loaded_names and tool.name not in seen:
                visible.append(tool)
                seen.add(tool.name)
        for tool in request.tools:
            if tool.name == self.search_tool_name and tool.name not in seen:
                visible.append(tool)
                seen.add(tool.name)
        return visible

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], AIMessage],
    ) -> AIMessage:
        return handler(request.override(tools=self._request_tools(request)))

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[AIMessage]],
    ) -> AIMessage:
        return await handler(request.override(tools=self._request_tools(request)))
