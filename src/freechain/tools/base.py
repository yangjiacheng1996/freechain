"""The minimal freechain Tool contract and the ``@tool`` decorator.

A :class:`Tool` is a lightweight, provider-agnostic object (AGENTS.md Q47/Q48):
a name, a description, a Pydantic argument schema, and a callable entry point.
It is deliberately **not** a deep ``BaseTool`` class hierarchy — external tool
sources (MCP, Skills, vendor function schemas) adapt into this same contract.

``@tool`` (Q49) turns a plain Python function into a :class:`Tool`, inferring
name / description / argument schema from the function.  This slice supports
synchronous and asynchronous tool functions; injected arguments (Q52) and
external-protocol adapters are follow-ups.
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable
from typing import Any, TypeVar, overload

from pydantic import BaseModel

from .schema import build_args_schema

__all__ = ["Tool", "ToolException", "tool"]

_F = TypeVar("_F", bound=Callable[..., Any])


class ToolException(Exception):
    """A deliberate, tool-signalled error (AGENTS.md Q55).

    Raising this lets a tool report a recoverable problem to the model without
    crashing the agent.  By default the tool node converts it (and any other
    tool / validation error) into a structured error ``ToolMessage``; in strict
    mode serious errors propagate instead.
    """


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
    ) -> None:
        inferred_name = getattr(func, "__name__", None)
        if name is None and not isinstance(inferred_name, str):
            raise ValueError("Tool requires an explicit 'name' when the callable has no __name__")
        self.func = func
        self.name: str = name if name is not None else inferred_name  # type: ignore[assignment]
        if description is not None:
            self.description = description
        else:
            self.description = inspect.getdoc(func) or ""
        self.args_schema: type[BaseModel] = (
            args_schema if args_schema is not None else build_args_schema(self.name, func)
        )
        self.return_direct = return_direct

    # -- invocation ---------------------------------------------------------

    def invoke(self, args: dict[str, Any] | None = None) -> Any:
        """Validate ``args`` against the schema and call the tool synchronously."""
        validated = self._validate(args)
        if inspect.iscoroutinefunction(self.func):
            raise TypeError(
                f"Tool '{self.name}' is asynchronous; use 'ainvoke' instead of 'invoke'"
            )
        return self.func(**validated)

    async def ainvoke(self, args: dict[str, Any] | None = None) -> Any:
        """Validate ``args`` and call the tool, awaiting coroutine functions."""
        validated = self._validate(args)
        if inspect.iscoroutinefunction(self.func):
            return await self.func(**validated)
        return self.func(**validated)

    def _validate(self, args: dict[str, Any] | None) -> dict[str, Any]:
        payload: dict[str, Any] = {} if args is None else dict(args)
        model = self.args_schema.model_validate(payload)
        return model.model_dump()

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
