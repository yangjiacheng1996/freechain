"""Explicit tool-argument injection primitives (AGENTS.md Q52).

freechain supports injecting runtime values into a tool function via explicit
markers or type declarations, never via implicit/legacy name-only injection:

* annotate a parameter with :class:`ToolRuntime` to receive the full runtime
  carrier (state / context / config / store / stream writer / tool call id);
* use :class:`InjectedToolCallId`, :class:`InjectedState`,
  :class:`InjectedContext`, :class:`InjectedConfig`, :class:`InjectedStore` or
  :class:`InjectedStreamWriter` in ``typing.Annotated`` metadata (or directly
  as the annotation) to inject that value;
* :class:`InjectedToolArg` is the generic marker: the parameter is hidden from
  the model-visible schema and its value is injected by the parameter name when
  that name is one of the known injectable names.

Injected parameters are **removed from the model-visible argument schema**.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, get_args, get_origin

try:  # Python 3.11+
    from typing import Annotated
except ImportError:  # pragma: no cover - kept for clarity
    Annotated = None  # type: ignore[assignment]

__all__ = [
    "InjectedConfig",
    "InjectedContext",
    "InjectedState",
    "InjectedStore",
    "InjectedStreamWriter",
    "InjectedToolArg",
    "InjectedToolCallId",
    "ToolRuntime",
    "injected_param_kind",
]


class InjectedToolArg:
    """Generic marker: hide this parameter from the model-visible schema."""


class InjectedToolCallId(InjectedToolArg):
    """Inject the dispatching ``tool_call_id`` (a ``str``)."""


class InjectedState(InjectedToolArg):
    """Inject the current graph state mapping."""


class InjectedContext(InjectedToolArg):
    """Inject the runtime context (Q33)."""


class InjectedConfig(InjectedToolArg):
    """Inject a partial freegraph ``RunConfig`` built from the runtime."""


class InjectedStore(InjectedToolArg):
    """Inject the freegraph store (if bound)."""


class InjectedStreamWriter(InjectedToolArg):
    """Inject the freegraph stream writer (if bound)."""


@dataclass
class ToolRuntime:
    """Runtime carrier injected into a tool function (Q52).

    Only the explicitly marked parameters / :class:`ToolRuntime` are populated
    at call time; runtime objects never live in persisted State.
    """

    state: Mapping[str, Any] | None = None
    context: Any = None
    config: Any = None
    store: Any = None
    stream_writer: Any = None
    tool_call_id: str | None = None
    execution_info: Any = None
    previous: Any = None


_NAME_KINDS = frozenset(
    {
        "context",
        "runtime",
        "tool_call_id",
        "state",
        "config",
        "store",
        "stream_writer",
    }
)

_SPECIFIC_MARKERS: tuple[tuple[type, str], ...] = (
    (InjectedToolCallId, "tool_call_id"),
    (InjectedState, "state"),
    (InjectedContext, "context"),
    (InjectedConfig, "config"),
    (InjectedStore, "store"),
    (InjectedStreamWriter, "stream_writer"),
)

_STRING_KINDS: dict[str, str] = {
    "ToolRuntime": "runtime",
    "InjectedToolCallId": "tool_call_id",
    "InjectedState": "state",
    "InjectedContext": "context",
    "InjectedConfig": "config",
    "InjectedStore": "store",
    "InjectedStreamWriter": "stream_writer",
}


def _is_marker(candidate: Any, marker: type) -> bool:
    if isinstance(candidate, marker):
        return True
    return isinstance(candidate, type) and issubclass(candidate, marker)


def injected_param_kind(annotation: Any, name: str | None = None) -> str | None:
    """Return the injection kind for ``annotation``, or ``None`` if not injected.

    Possible kinds: ``"runtime"``, ``"tool_call_id"``, ``"state"``,
    ``"context"``, ``"config"``, ``"store"``, ``"stream_writer"``, or
    ``"unsupported"`` for a generic :class:`InjectedToolArg` with an unknown
    parameter name.
    """
    if annotation is ToolRuntime:
        return "runtime"
    if isinstance(annotation, str):
        stripped = annotation.strip().strip("'\"")
        if stripped in _STRING_KINDS:
            return _STRING_KINDS[stripped]
        # Common Annotated string form, e.g. "Annotated[str, InjectedToolCallId]".
        for marker_name, kind in _STRING_KINDS.items():
            if marker_name != "ToolRuntime" and marker_name in annotation:
                return kind
        if "InjectedToolArg" in annotation:
            return name if name in _NAME_KINDS else "unsupported"
        return None

    metadata: tuple[Any, ...] = ()
    base = annotation
    if Annotated is not None and get_origin(annotation) is Annotated:
        args = get_args(annotation)
        if args:
            base = args[0]
            metadata = tuple(args[1:])

    if base is ToolRuntime:
        return "runtime"

    candidates: list[Any] = [*metadata, base, annotation]
    for candidate in candidates:
        for marker, kind in _SPECIFIC_MARKERS:
            if _is_marker(candidate, marker):
                return kind

    for candidate in candidates:
        if _is_marker(candidate, InjectedToolArg):
            return name if name in _NAME_KINDS else "unsupported"

    return None
