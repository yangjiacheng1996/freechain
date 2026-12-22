"""The provider-agnostic chat-model contract (AGENTS.md Q11, Q58, Q59).

A chat model is a lightweight, callable abstraction: the agent loop and user
code depend only on ``invoke`` / ``ainvoke`` / ``stream`` / ``astream`` /
``bind_tools`` / ``batch`` / ``abatch``, while provider adapters implement the
private ``_generate`` / ``_stream`` hooks.  This is deliberately **not**
LangChain's ``BaseChatModel`` with its callback / cache / serialization
machinery — freechain keeps the public method names aligned with LangChain v1
but the base itself minimal (Q59).

Models are passed as graph configuration / dependency injection and are **not**
stored in persisted State (Q11).

Design notes for this M1 slice:

* ``_generate`` is the only abstract hook; ``_agenerate`` defaults to running it
  in a worker thread (anyio), and ``_stream`` / ``_astream`` default to
  "not implemented" / "iterate the sync stream".  Adapters override as needed.
* ``bind_tools`` returns a :class:`BoundChatModel` wrapper that forwards the
  bound tools (as OpenAI-style function schemas) to the wrapped model's
  generation hooks via a ``tools`` keyword.  How a provider actually uses them
  is an M2 adapter concern.
* Capability declaration uses ``model_name`` + a ``capabilities`` frozenset
  plus the structured :class:`~freechain.chat_models.profile.ModelProfile`
  (Q70); ``model_profile`` derives a profile from the tags when no explicit
  profile is set.
"""

from __future__ import annotations

import functools
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from typing import TYPE_CHECKING, Any

import anyio.to_thread

from freechain.messages import AIMessage, AIMessageChunk, BaseMessage
from freechain.tools import Tool

from .errors import StructuredOutputError
from .profile import ModelProfile, StructuredOutputMethod, profile_from_capabilities

if TYPE_CHECKING:
    from .conformance import AdapterDeclaration
    from .structured import StructuredOutputModel

__all__ = ["BaseChatModel", "BoundChatModel"]


class BaseChatModel(ABC):
    """Minimal provider-agnostic chat-model contract.

    Subclasses implement :meth:`_generate` (and optionally ``_stream`` /
    ``_astream`` / ``_agenerate``); the public ``invoke`` / ``stream`` / ...
    methods delegate to those hooks.
    """

    #: Basic model identifier (Q58).  Adapters set this to the underlying
    #: model name (e.g. ``"gpt-4o"``).
    model_name: str = ""

    #: Minimal capability declaration (Q58).  A frozenset of capability tags
    #: such as ``"tools"``, ``"streaming"``, ``"structured_output:json_schema"``.
    #: Used to derive a :class:`ModelProfile` when no explicit ``profile`` is set.
    capabilities: frozenset[str] = frozenset()

    #: Explicit capability profile (Q70).  Adapters set this on the instance;
    #: users may override it (``model.profile = ModelProfile(...)``).  When
    #: ``None`` a profile is derived from ``model_name`` / ``capabilities``.
    profile: ModelProfile | None = None

    #: Optional provider adapter declaration (Q64): adapter-contract version,
    #: supported freechain version range and external SDK constraints.
    #: Validated by
    #: :func:`freechain.chat_models.conformance.check_adapter_declaration`.
    adapter_declaration: AdapterDeclaration | None = None

    @property
    def model_profile(self) -> ModelProfile:
        """The effective :class:`ModelProfile` for this model (Q70)."""
        if self.profile is not None:
            return self.profile
        return profile_from_capabilities(self.model_name, self.capabilities)

    # -- hooks subclasses implement -----------------------------------------

    @abstractmethod
    def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        """Produce one complete :class:`AIMessage` for ``messages``.

        This is the synchronous provider call.  Keyword arguments are passed
        through to the provider (including ``tools`` when bound via
        :meth:`bind_tools`).
        """

    async def _agenerate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        """Async generation; defaults to running :meth:`_generate` off-loop."""
        return await anyio.to_thread.run_sync(functools.partial(self._generate, messages, **kwargs))

    def _stream(self, messages: Sequence[BaseMessage], **kwargs: Any) -> Iterator[AIMessageChunk]:
        """Stream :class:`AIMessageChunk` fragments; override to support."""
        raise NotImplementedError(f"{type(self).__name__} does not support streaming")

    async def _astream(
        self, messages: Sequence[BaseMessage], **kwargs: Any
    ) -> AsyncIterator[AIMessageChunk]:
        """Async streaming; defaults to iterating the synchronous stream."""
        for chunk in self._stream(messages, **kwargs):
            yield chunk

    # -- public API ---------------------------------------------------------

    def invoke(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        """Return a single :class:`AIMessage` for ``messages``."""
        return self._generate(messages, **kwargs)

    async def ainvoke(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        """Async :meth:`invoke`."""
        return await self._agenerate(messages, **kwargs)

    def stream(self, messages: Sequence[BaseMessage], **kwargs: Any) -> Iterator[AIMessageChunk]:
        """Stream :class:`AIMessageChunk` fragments for ``messages``."""
        return self._stream(messages, **kwargs)

    async def astream(
        self, messages: Sequence[BaseMessage], **kwargs: Any
    ) -> AsyncIterator[AIMessageChunk]:
        """Async :meth:`stream`."""
        async for chunk in self._astream(messages, **kwargs):
            yield chunk

    def bind_tools(self, tools: Sequence[Tool], **kwargs: Any) -> BaseChatModel:
        """Return a model variant with ``tools`` bound (Q58).

        The default implementation wraps ``self`` in a :class:`BoundChatModel`
        that forwards the tools' OpenAI-style schemas to the wrapped model's
        generation hooks.  Adapters may override for provider-specific binding.
        """
        return BoundChatModel(self, tools, **kwargs)

    def batch(
        self,
        messages: Sequence[Sequence[BaseMessage]],
        *,
        return_exceptions: bool = False,
        **kwargs: Any,
    ) -> list[AIMessage | BaseException]:
        """Run :meth:`invoke` over multiple conversations (Q58).

        Minimal default implementation: a plain sequential loop (no
        concurrency, no retries); adapters may override it (e.g. provider
        batch endpoints).  ``return_exceptions=True`` collects failures as
        ``BaseException`` items instead of raising.
        """
        results: list[AIMessage | BaseException] = []
        for conversation in messages:
            try:
                results.append(self.invoke(list(conversation), **kwargs))
            except Exception as exc:
                if not return_exceptions:
                    raise
                results.append(exc)
        return results

    async def abatch(
        self,
        messages: Sequence[Sequence[BaseMessage]],
        *,
        return_exceptions: bool = False,
        **kwargs: Any,
    ) -> list[AIMessage | BaseException]:
        """Async :meth:`batch` (sequential default; adapters may override)."""
        results: list[AIMessage | BaseException] = []
        for conversation in messages:
            try:
                results.append(await self.ainvoke(list(conversation), **kwargs))
            except Exception as exc:
                if not return_exceptions:
                    raise
                results.append(exc)
        return results

    def with_structured_output(
        self,
        schema: Any,
        *,
        method: StructuredOutputMethod | None = None,
        max_retries: int = 0,
        retry_hook: Callable[[StructuredOutputError, int], bool] | None = None,
    ) -> StructuredOutputModel:
        """Return a structured-output model view over this model (Q58 / Q70).

        Args:
            schema: Pydantic ``BaseModel`` subclass, ``TypedDict``, or a
                JSON-schema ``dict`` (object-only validation for raw dicts).
            method: structured-output strategy — ``"json_schema"``,
                ``"json_object"`` or ``"tool_calling"``.  When ``None`` it is
                auto-selected from :attr:`model_profile` (Q70).
            max_retries: how many additional attempts to make after a parse /
                validation failure (default ``0`` — no retry).
            retry_hook: optional ``(error, attempt) -> bool`` hook consulted
                before each retry; returning ``False`` gives up immediately.
        """
        from .structured import StructuredOutputModel

        return StructuredOutputModel(
            self,
            schema,
            method=method,
            max_retries=max_retries,
            retry_hook=retry_hook,
        )


class BoundChatModel(BaseChatModel):
    """A model with tools bound, produced by :meth:`BaseChatModel.bind_tools`.

    Forwards generation to the wrapped model, passing the bound tools as
    OpenAI-style function schemas under the ``tools`` keyword.  The wrapped
    model decides how (or whether) to use them; this keeps the binding
    mechanism provider-agnostic.
    """

    def __init__(
        self,
        bound: BaseChatModel,
        tools: Sequence[Tool],
        **bind_kwargs: Any,
    ) -> None:
        self._bound = bound
        self._tools = list(tools)
        self._bind_kwargs = bind_kwargs
        self.model_name = bound.model_name
        self.capabilities = bound.capabilities
        self.profile = bound.profile

    @property
    def bound(self) -> BaseChatModel:
        """The underlying model being wrapped."""
        return self._bound

    @property
    def tools(self) -> list[Tool]:
        """The tools bound to this model."""
        return list(self._tools)

    def _tool_schemas(self) -> list[dict[str, Any]]:
        return [tool.tool_schema() for tool in self._tools]

    def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        merged = {**self._bind_kwargs, **kwargs, "tools": self._tool_schemas()}
        return self._bound._generate(messages, **merged)

    def _stream(self, messages: Sequence[BaseMessage], **kwargs: Any) -> Iterator[AIMessageChunk]:
        merged = {**self._bind_kwargs, **kwargs, "tools": self._tool_schemas()}
        return self._bound._stream(messages, **merged)

    async def _agenerate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        merged = {**self._bind_kwargs, **kwargs, "tools": self._tool_schemas()}
        return await self._bound._agenerate(messages, **merged)

    async def _astream(
        self, messages: Sequence[BaseMessage], **kwargs: Any
    ) -> AsyncIterator[AIMessageChunk]:
        merged = {**self._bind_kwargs, **kwargs, "tools": self._tool_schemas()}
        async for chunk in self._bound._astream(messages, **merged):
            yield chunk
