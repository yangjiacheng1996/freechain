"""Middleware mechanism (AGENTS.md Q77-Q79).

Middleware is freechain's framework-level plugin abstraction.  It follows the
LangChain v1 **dual-track** execution model:

* **node track** — lifecycle hooks (:meth:`AgentMiddleware.before_agent`,
  ``before_model``, ``after_model``, ``after_agent``) run as explicit graph
  steps around the model / agent, participating in execution order, streaming
  and persistence;
* **wrapper track** — :meth:`AgentMiddleware.wrap_model_call` and
  :meth:`AgentMiddleware.wrap_tool_call` wrap a call without adding a graph
  node, nested by registration order (first registered = outermost).

Additional capabilities (Q78):

* ``state_schema`` class attribute — a TypedDict whose fields are merged into
  the agent's state schema at ``create_agent`` time;
* ``tools`` class attribute + :meth:`filter_tools` — inject / filter tools;
* :meth:`dynamic_prompt` — contribute dynamic system prompt(s) per model call;
* async hook variants (``a``-prefixed) for async agents (async tools or async
  middleware); the defaults delegate to the synchronous hooks for node-track
  hooks.  A middleware overriding sync ``wrap_model_call`` / ``wrap_tool_call``
  must also override ``awrap_model_call`` / ``awrap_tool_call`` to be used in
  an async agent (``create_agent`` raises a clear error otherwise).

Ordering (Q79): ``before_*`` run in registration order, ``after_*`` in reverse
registration order, ``wrap_*`` nest outside-in.  :class:`Runtime` is
freegraph's public runtime carrier (``context`` / ``store`` / ``stream_writer``
/ ``execution_info`` / ``previous`` / ``heartbeat``) injected by the graph.

Exception / control rules (Q79): ordinary exceptions raised by hooks or
wrappers propagate by default; a middleware may catch them, call a handler
multiple times (retry), or return without calling the handler (short-circuit /
replace the model or tool result).  Returned state updates are merged in
registration/onion order; ``before_*``/``after_*`` hooks return an update dict
or ``None``.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from freegraph.contracts import Command, Runtime

from freechain.messages import AIMessage, BaseMessage, SystemMessage, ToolMessage
from freechain.tools.base import Tool, ToolCallRequest

if TYPE_CHECKING:
    from freechain.chat_models.base import BaseChatModel

__all__ = ["AgentMiddleware", "ModelRequest", "Runtime", "ToolCallRequest"]


@dataclass
class ModelRequest:
    """The request a ``wrap_model_call`` middleware intercepts.

    ``messages`` is what the model sees; ``model`` is the chat model to invoke
    (the agent's base model, replaceable by fallback middleware) and ``tools``
    is the effective tool list bound for the call (filterable by tool-selector
    middleware).  ``override`` returns a copy with selected fields replaced.
    """

    messages: list[BaseMessage]
    state: Mapping[str, Any]
    runtime: Runtime = field(default_factory=Runtime)
    model: BaseChatModel | None = None
    tools: Sequence[Tool] = ()

    def override(self, **changes: Any) -> ModelRequest:
        """Return a copy of this request with the given fields replaced."""
        return replace(self, **changes)


class AgentMiddleware:
    """Base class for agent middleware; subclass and override hooks.

    Every hook is optional and defaults to a no-op (node-track hooks return
    ``None``; wrapper hooks delegate straight to the handler), so a subclass
    only implements what it needs.
    """

    #: Optional TypedDict whose fields are merged into the agent state schema.
    state_schema: type | None = None

    #: Optional tools injected into the agent (merged with ``create_agent``'s).
    tools: Sequence[Tool] = ()

    #: Jump targets this middleware may request via the ``jump_to`` state key
    #: from node-track hooks (currently ``("end",)``; used by call limits).
    can_jump_to: tuple[str, ...] = ()

    #: When ``True``, ``create_agent`` rejects an agent without a checkpointer.
    requires_checkpointer: bool = False

    #: When ``True``, the tool node executes one tool call per graph step so
    #: per-call interrupts (HITL) isolate side effects between calls in a batch.
    per_call_tools: bool = False

    # -- capabilities -------------------------------------------------------

    def filter_tools(self, tools: Sequence[Tool]) -> Sequence[Tool]:
        """Filter (or reorder) the agent's tool list; default keeps all."""
        return list(tools)

    # -- node track ---------------------------------------------------------

    def before_agent(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
        """Run once before the agent loop; return a state update or ``None``."""
        return None

    def before_model(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
        """Run before each model call; return a state update or ``None``."""
        return None

    def after_model(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
        """Run after each model call; return a state update or ``None``."""
        return None

    def after_agent(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
        """Run once after the agent loop; return a state update or ``None``."""
        return None

    def dynamic_prompt(
        self, state: Mapping[str, Any], runtime: Runtime
    ) -> str | SystemMessage | None:
        """Contribute a dynamic system prompt for the next model call."""
        return None

    # -- wrapper track ------------------------------------------------------

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], AIMessage],
    ) -> AIMessage:
        """Wrap a model call.

        Call ``handler(request)`` to execute the model (possibly multiple times
        for retries, or not at all to short-circuit); modify ``request`` before
        forwarding, or transform the returned :class:`AIMessage`.
        """
        return handler(request)

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        """Wrap a tool call (retry / short-circuit / modify args or result)."""
        return handler(request)

    # -- async node track ---------------------------------------------------

    async def abefore_agent(
        self, state: Mapping[str, Any], runtime: Runtime
    ) -> dict[str, Any] | None:
        return self.before_agent(state, runtime)

    async def abefore_model(
        self, state: Mapping[str, Any], runtime: Runtime
    ) -> dict[str, Any] | None:
        return self.before_model(state, runtime)

    async def aafter_model(
        self, state: Mapping[str, Any], runtime: Runtime
    ) -> dict[str, Any] | None:
        return self.after_model(state, runtime)

    async def aafter_agent(
        self, state: Mapping[str, Any], runtime: Runtime
    ) -> dict[str, Any] | None:
        return self.after_agent(state, runtime)

    async def adynamic_prompt(
        self, state: Mapping[str, Any], runtime: Runtime
    ) -> str | SystemMessage | None:
        return self.dynamic_prompt(state, runtime)

    # -- async wrapper track ------------------------------------------------

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[AIMessage]],
    ) -> AIMessage:
        return await handler(request)

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
    ) -> ToolMessage | Command[Any]:
        return await handler(request)
