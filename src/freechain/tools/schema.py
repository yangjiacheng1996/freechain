"""Tool argument-schema generation (AGENTS.md Q50).

freechain derives a tool's argument schema from the tool function's Python
signature and type hints, using ``inspect.signature`` + :func:`pydantic.create_model`.
This deliberately avoids the deprecated ``validate_arguments`` path; the schema
is a plain Pydantic model, so validation and JSON-Schema export share the same
system used for structured output (no second schema mechanism).

Injected arguments (Q52) are excluded from the model-visible schema.

Limitations for this M1 slice (tracked for follow-up):

* Google-style per-argument docstring descriptions are not parsed yet;
* an explicit ``args_schema`` given as a raw JSON-Schema ``dict`` is not yet
  accepted — pass a Pydantic model instead.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any, get_type_hints

from pydantic import BaseModel, create_model

from .injection import injected_param_kind

__all__ = ["build_args_schema", "export_json_schema"]

#: Parameter names that are never part of the model-visible argument schema.
_FILTERED_PARAMS = frozenset({"self", "cls"})


def build_args_schema(model_name: str, func: Callable[..., Any]) -> type[BaseModel]:
    """Build a Pydantic model describing ``func``'s arguments.

    Each parameter becomes a field:

    * a parameter with a type hint keeps that type; an un-annotated parameter
      becomes :data:`typing.Any`;
    * a parameter without a default is required; one with a default is optional
      and carries that default;
    * ``self`` / ``cls`` and ``*args`` / ``**kwargs`` are excluded;
    * injected parameters (Q52 markers / ``ToolRuntime``) are excluded;
    * the function's return annotation is ignored (it describes output, not
      input).

    Type hints are resolved with :func:`typing.get_type_hints` so functions
    defined under ``from __future__ import annotations`` work; if resolution
    fails, parameters fall back to :data:`typing.Any`.
    """
    signature = inspect.signature(func)
    try:
        hints: dict[str, Any] = get_type_hints(func, include_extras=True)
    except Exception:  # pragma: no cover - defensive: unresolvable forward refs
        hints = {}

    field_definitions: dict[str, Any] = {}
    for name, param in signature.parameters.items():
        if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
            continue
        if name in _FILTERED_PARAMS:
            continue
        detection_annotation = hints.get(
            name,
            param.annotation if param.annotation is not inspect.Parameter.empty else Any,
        )
        if injected_param_kind(detection_annotation, name) is not None:
            continue
        annotation = hints.get(name, Any)
        if param.default is inspect.Parameter.empty:
            field_definitions[name] = (annotation, ...)  # required
        else:
            field_definitions[name] = (annotation, param.default)

    # ``create_model`` needs a non-empty field dict; a zero-arg tool still gets
    # a valid (fieldless) model.
    return create_model(model_name, **field_definitions)


def export_json_schema(schema: type[BaseModel]) -> dict[str, Any]:
    """Export a Pydantic argument schema as a JSON-Schema dict."""
    return schema.model_json_schema()
