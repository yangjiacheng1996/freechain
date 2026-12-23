"""The minimal freechain Tool contract and the ``@tool`` decorator.

A :class:`Tool` is a lightweight, provider-agnostic object (AGENTS.md Q47/Q48):
a name, a description, a Pydantic argument schema, and a callable entry point.
It is deliberately **not** a deep ``BaseTool`` class hierarchy — external tool
sources (MCP, Skills, vendor function schemas) adapt into this same contract.

``@tool`` (Q49) turns a plain Python function into a :class:`Tool`, inferring
name / description / argument schema from the function.  Synchronous and
asynchronous tool functions are supported; explicitly marked arguments are
injected at call time (Q52) and excluded from the model-visible schema.
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, TypeVar, get_type_hints, overload

from freegraph.contracts import Runtime
from pydantic import BaseModel

from .injection import ToolRuntime, injected_param_kind
from .schema import build_args_schema

__all__ = ["Tool", "ToolCallRequest", "ToolException", "ToolMiddlewareError", "tool"]

_F = TypeVar("_F", bound=Callable[..., Any])


class ToolException(Exception):
    """A deliberate, tool-signalled error (AGENTS.md Q55).

    Raising this lets a tool report a recoverable problem to the model without
    crashing the agent.  By default the tool node converts it (and any other
    tool / validation error) into a structured error ``ToolMessage``; in strict
    mode serious errors propagate instead.
    """


class ToolMiddlewareError(ValueError):
    """Middleware configuration / decision error that must propagate.

    The tool node re-raises this instead of converting it into an error
    ``ToolMessage`` (tool-call middleware errors are not tool failures), and
    retry middleware never retries it.
    """


@dataclass
class ToolCallRequest:
    """The request a ``wrap_tool_call`` middleware intercepts (Q78)."""

    tool_call: dict[str, Any]
    state: Mapping[str, Any]
    runtime: Runtime = field(default_factory=Runtime)


class Tool:
    """A minimal freechain tool: name + description + arg schema + callable.

    Args:
        func: the implementation.  May be ``async def`` (invoke via
            :meth:`ainvoke`) or a regular function.
        name: tool name; defaults to ``func.__name__``.
        description: tool description shown to the model; defaults to the
            function's docstring (empty string if there is none).
        args_schema: Pydantic model describing the arguments; defaults to a
            schema inferred from ``func``'s signature.
        return_direct: when ``True``, the tool's output is the final answer and
            the agent should not call the model again after it (Q54).  The flag
            is carried here; the agent loop consumes it.
    """

    def __init__(
        self,
        func: Callable[..., Any],
        *,
        name: str | None = None,
        description: str | None = None,
        args_schema: type[BaseModel] | None = None,
        return_direct: bool = False,
        afunc: Callable[..., Any] | None = None,
    ) -> None:
        inferred_name = getattr(func, "__name__", None)
        if name is None and not isinstance(inferred_name, str):
            raise ValueError("Tool requires an explicit 'name' when the callable has no __name__")
        self.func = func
        #: Optional native async implementation used by :meth:`ainvoke`.
        self.afunc = afunc
        self.name: str = name if name is not None else inferred_name  # type: ignore[assignment]
        if description is not None:
            self.description = description
        else:
            self.description = inspect.getdoc(func) or ""
        self.args_schema: type[BaseModel] = (
            args_schema if args_schema is not None else build_args_schema(self.name, func)
        )
        self.return_direct = return_direct
        self._injected_params = self._detect_injected_params(func)

    @staticmethod
    def _detect_injected_params(func: Callable[..., Any]) -> dict[str, str]:
        """Map injected parameter names to their injection kind (Q52)."""
        try:
            hints: dict[str, Any] = get_type_hints(func, include_extras=True)
        except Exception:  # pragma: no cover - defensive: unresolvable forward refs
            hints = {}
        signature = inspect.signature(func)
        injected: dict[str, str] = {}
        for pname, param in signature.parameters.items():
            if pname in ("self", "cls") or param.kind in (
                param.VAR_POSITIONAL,
                param.VAR_KEYWORD,
            ):
                continue
            detection = hints.get(
                pname,
                param.annotation if param.annotation is not inspect.Parameter.empty else Any,
            )
            kind = injected_param_kind(detection, pname)
            if kind is None:
                continue
            if kind == "unsupported":
                raise ValueError(
                    f"Tool parameter '{pname}' is marked InjectedToolArg but has no "
                    "supported injector; use a specific marker (InjectedToolCallId / "
                    "InjectedState / InjectedContext / InjectedConfig / InjectedStore / "
                    "InjectedStreamWriter), ToolRuntime, or one of the known injectable "
                    "parameter names"
                )
            injected[pname] = kind
        return injected

    def _injected_kwargs(self, runtime: ToolRuntime | None) -> dict[str, Any]:
        if not self._injected_params:
            return {}
        rt = runtime if runtime is not None else ToolRuntime()
        kwargs: dict[str, Any] = {}
        for pname, kind in self._injected_params.items():
            if kind == "runtime":
                kwargs[pname] = rt
            elif kind == "tool_call_id":
                if rt.tool_call_id is None:
                    raise ValueError(
                        f"Tool '{self.name}' parameter '{pname}' requires tool_call_id "
                        "injection; invoke the tool through the tool node"
                    )
                kwargs[pname] = rt.tool_call_id
            elif kind == "state":
                kwargs[pname] = rt.state
            elif kind == "context":
                kwargs[pname] = rt.context
            elif kind == "config":
                kwargs[pname] = rt.config
            elif kind == "store":
                kwargs[pname] = rt.store
            elif kind == "stream_writer":
                kwargs[pname] = rt.stream_writer
            else:  # pragma: no cover - guarded at construction
                raise ValueError(f"unsupported injection kind '{kind}'")
        return kwargs

    # -- invocation ---------------------------------------------------------

    def invoke(
        self, args: dict[str, Any] | None = None, *, runtime: ToolRuntime | None = None
    ) -> Any:
        """Validate ``args`` against the schema and call the tool synchronously."""
        validated = self._validate(args)
        injected = self._injected_kwargs(runtime)
        if inspect.iscoroutinefunction(self.func):
            raise TypeError(
                f"Tool '{self.name}' is asynchronous; use 'ainvoke' instead of 'invoke'"
            )
        return self.func(**validated, **injected)

    async def ainvoke(
        self, args: dict[str, Any] | None = None, *, runtime: ToolRuntime | None = None
    ) -> Any:
        """Validate ``args`` and call the tool, awaiting coroutine functions.

        Uses the optional ``afunc`` implementation when provided (so a tool can
        offer a native async path while keeping a sync ``func``), then falls
        back to awaiting coroutine ``func`` or calling it synchronously.
        """
        validated = self._validate(args)
        injected = self._injected_kwargs(runtime)
        if self.afunc is not None:
            return await self.afunc(**validated, **injected)
        if inspect.iscoroutinefunction(self.func):
            return await self.func(**validated, **injected)
        return self.func(**validated, **injected)

    def _validate(self, args: dict[str, Any] | None) -> dict[str, Any]:
        payload: dict[str, Any] = {} if args is None else dict(args)
        model = self.args_schema.model_validate(payload)
        # Preserve validated Python objects (e.g. nested Pydantic models stay
        # model instances) instead of round-tripping everything through
        # ``model_dump()``, which would flatten them to plain dicts.
        return {name: getattr(model, name) for name in self.args_schema.model_fields}

    # -- model-facing schema -------------------------------------------------

    def tool_schema(self) -> dict[str, Any]:
        """Return the OpenAI-style function schema used by ``bind_tools``."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.args_schema.model_json_schema(),
            },
        }

    def __repr__(self) -> str:
        return f"Tool(name={self.name!r}, return_direct={self.return_direct!r})"


@overload
def tool(
    target: _F,
    *,
    name: str | None = ...,
    description: str | None = ...,
    args_schema: type[BaseModel] | None = ...,
    return_direct: bool = ...,
) -> Tool: ...


@overload
def tool(
    *,
    name: str | None = ...,
    description: str | None = ...,
    args_schema: type[BaseModel] | None = ...,
    return_direct: bool = ...,
) -> Callable[[_F], Tool]: ...


@overload
def tool(
    target: str,
    *,
    description: str | None = ...,
    args_schema: type[BaseModel] | None = ...,
    return_direct: bool = ...,
) -> Callable[[_F], Tool]: ...


def tool(
    target: _F | str | None = None,
    *,
    name: str | None = None,
    description: str | None = None,
    args_schema: type[BaseModel] | None = None,
    return_direct: bool = False,
) -> Tool | Callable[[_F], Tool]:
    """Turn a function into a :class:`Tool` (AGENTS.md Q49).

    Usable bare (``@tool``), with a name (``@tool("name")``), or with keyword
    options (``@tool(name=..., description=..., args_schema=...,
    return_direct=...)``).  Name / description / argument schema are inferred
    from the function when not given explicitly.
    """
    if callable(target):
        # Bare ``@tool`` (or ``tool(func, name=...)``).
        assert target is not None
        return Tool(
            target,
            name=name,
            description=description,
            args_schema=args_schema,
            return_direct=return_direct,
        )

    tool_name = name if name is not None else (target if isinstance(target, str) else None)

    def decorator(func: _F) -> Tool:
        return Tool(
            func,
            name=tool_name,
            description=description,
            args_schema=args_schema,
            return_direct=return_direct,
        )

    return decorator


def serialize_tool_output(output: Any) -> str | list[Any]:
    """Normalize a tool's raw output to ``ToolMessage``-compatible content.

    Strings pass through; lists (multimodal content blocks) pass through;
    anything else is serialized to a JSON string (falling back to ``str()`` if
    it is not JSON-serializable).  ``Command`` / ``ToolMessage`` handling lives
    in the tool node, not here.
    """
    if isinstance(output, str):
        return output
    if isinstance(output, list):
        return output
    try:
        return json.dumps(output, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return str(output)
