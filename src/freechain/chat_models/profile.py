"""Model capability profile (AGENTS.md Q70).

A :class:`ModelProfile` is a structured declaration of what a chat model can
do: provider / model metadata, context window, and whether it supports tools,
streaming, vision, reasoning and which structured-output strategies.  Adapters
declare it (on the instance, typically in ``__init__``); users may override it
(``model.profile = ModelProfile(...)``).  When left ``None`` a profile is
derived from the M1 ``capabilities`` tag frozenset.

Capability tags understood by :func:`profile_from_capabilities`:

* ``"tools"``, ``"streaming"``, ``"vision"``, ``"reasoning"``;
* ``"structured_output:<method>"`` with method in ``json_schema`` /
  ``json_object`` / ``tool_calling``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

__all__ = [
    "ModelProfile",
    "StructuredOutputMethod",
    "capabilities_from_profile",
    "profile_from_capabilities",
    "select_structured_output_method",
]

#: Structured-output strategies (Q70).
StructuredOutputMethod = Literal["json_schema", "json_object", "tool_calling"]

#: Preference order used for automatic strategy selection.
METHOD_PREFERENCE: tuple[StructuredOutputMethod, ...] = (
    "json_schema",
    "json_object",
    "tool_calling",
)


@dataclass(frozen=True)
class ModelProfile:
    """Structured capability declaration for a chat model (Q70).

    Attributes:
        provider: provider identifier (e.g. ``"openai-compatible"``).
        model_name: model identifier.
        context_window: maximum input context size in tokens, when known.
        max_output_tokens: maximum output tokens, when known.
        supports_tools: whether the model accepts tool / function schemas.
        supports_streaming: whether ``stream`` / ``astream`` are supported.
        supports_vision: whether image content blocks are understood.
        supports_reasoning: whether reasoning content blocks are produced.
        structured_output_methods: supported structured-output strategies, in
            preference order (personal preference: ``(json_schema,
            json_object, tool_calling)``).
    """

    provider: str = ""
    model_name: str = ""
    context_window: int | None = None
    max_output_tokens: int | None = None
    supports_tools: bool = False
    supports_streaming: bool = False
    supports_vision: bool = False
    supports_reasoning: bool = False
    structured_output_methods: tuple[StructuredOutputMethod, ...] = ()


def profile_from_capabilities(model_name: str, capabilities: frozenset[str]) -> ModelProfile:
    """Derive a :class:`ModelProfile` from the M1 capability-tag frozenset."""
    methods: list[StructuredOutputMethod] = []
    for method in METHOD_PREFERENCE:
        if f"structured_output:{method}" in capabilities:
            methods.append(method)
    return ModelProfile(
        model_name=model_name,
        supports_tools="tools" in capabilities,
        supports_streaming="streaming" in capabilities,
        supports_vision="vision" in capabilities,
        supports_reasoning="reasoning" in capabilities,
        structured_output_methods=tuple(methods),
    )


def capabilities_from_profile(profile: ModelProfile) -> frozenset[str]:
    """Render a :class:`ModelProfile` into the M1 capability-tag frozenset."""
    tags: set[str] = set()
    if profile.supports_tools:
        tags.add("tools")
    if profile.supports_streaming:
        tags.add("streaming")
    if profile.supports_vision:
        tags.add("vision")
    if profile.supports_reasoning:
        tags.add("reasoning")
    for method in profile.structured_output_methods:
        tags.add(f"structured_output:{method}")
    return frozenset(tags)


def select_structured_output_method(
    profile: ModelProfile,
    method: StructuredOutputMethod | None,
) -> StructuredOutputMethod:
    """Resolve the structured-output strategy: explicit or auto by profile.

    An explicit ``method`` is trusted (user override).  Automatic selection
    picks the first declared method in preference order, falling back to
    ``tool_calling`` when the model declares tool support; a model that declares
    neither raises a clear error.
    """
    if method is not None:
        if method not in METHOD_PREFERENCE:
            raise ValueError(
                f"unknown structured output method {method!r}; expected one of {METHOD_PREFERENCE}"
            )
        return method
    declared = set(profile.structured_output_methods)
    for candidate in METHOD_PREFERENCE:
        if candidate in declared:
            return candidate
    if profile.supports_tools:
        return "tool_calling"
    raise ValueError(
        "model does not declare structured output capability; pass method=... "
        "explicitly or set a ModelProfile with structured_output_methods / supports_tools"
    )
