"""Middleware mechanism (AGENTS.md Q77-Q79).

Middleware is freechain's framework-level plugin abstraction.  It follows the
LangChain v1 **dual-track** execution model:

* **node track** — lifecycle hooks (:meth:`AgentMiddleware.before_agent`,
  ``before_model``, ``after_model``, ``after_agent``) run as explicit graph
  steps around the model / agent, participating in execution order, streaming
  and persistence;
* **wrapper track** — :meth:`AgentMiddleware.wrap_model_call` (and
  ``wrap_tool_call``) wrap a call without adding a graph node, nested by
  registration order (first registered = outermost).

Ordering (Q79): ``before_*`` run in registration order, ``after_*`` in reverse
registration order, ``wrap_*`` nest outside-in.  Middleware may read/write
serializable State and return control via explicit values; ordinary exceptions
propagate unless a middleware catches them.

Scope note for this M1 slice: argument / runtime injection (Q52) is deferred,
so :class:`Runtime` is a minimal placeholder (``context`` is modelled but not
yet wired from the graph).  ``wrap_tool_call`` is part of the contract but its
tool-node wiring lands in a follow-up slice.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from freegraph.contracts import Command

from freechain.messages import AIMessage, BaseMessage, ToolMessage

__all__ = ["AgentMiddleware", "ModelRequest", "Runtime", "ToolCallRequest"]


@dataclass
class Runtime:
    """Minimal runtime info handed to middleware hooks.

    Q52 injection (``context`` / ``store`` / ``stream_writer`` / execution
    info) is deferred; for now only ``context`` is modelled and it is not yet
    populated from the graph.
    """

    context: Any = None


@dataclass
class ModelRequest:
    """The request a ``wrap_model_call`` middleware intercepts."""

    messages: list[BaseMessage]
    state: Mapping[str, Any]
    runtime: Runtime = field(default_factory=Runtime)


@dataclass
class ToolCallRequest:
    """The request a ``wrap_tool_call`` middleware intercepts."""

    tool_call: dict[str, Any]
    state: Mapping[str, Any]
    runtime: Runtime = field(default_factory=Runtime)


class AgentMiddleware:
    """Base class for agent middleware; subclass and override hooks.

    Every hook is optional and defaults to a no-op (node-track hooks return
    ``None``; wrapper hooks delegate straight to the handler), so a subclass
    only implements what it needs.
    """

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
        """Wrap a tool call.

        Part of the contract, but the tool-node wiring lands in a follow-up
        M1 slice; until then this default simply forwards to ``handler``.
        """
        return handler(request)
