"""Provider adapter contract and conformance kit (AGENTS.md Q64).

Every provider adapter (built-in or external) targets a stable adapter
contract: :data:`CONTRACT_VERSION` plus the :class:`~freechain.chat_models.base.BaseChatModel`
surface, :class:`~freechain.chat_models.profile.ModelProfile` and the unified
:mod:`~freechain.chat_models.errors` family.  Adapters declare what they
implement through an :class:`AdapterDeclaration` (``model.adapter_declaration``):

* the adapter-contract version they target;
* the freechain version range they are compatible with;
* their capability list (expressed through ``ModelProfile`` / capability tags);
* optional external SDK version constraints (adapter-side only — freechain core
  ships no vendor SDK, Q65).

:func:`check_adapter_declaration` validates a declaration;
:func:`check_model_conformance` runs the shared behavioural suite against a
model instance.  Adapter test suites reuse both helpers with recorded fixtures
or mocked transports; core CI runs them against :class:`FakeChatModel` and the
mocked OpenAI-compatible adapter.  Real-API smoke tests stay on the adapter
side (Q64).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import anyio
from pydantic import BaseModel

from freechain.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    aggregate_message_chunks,
)

from .base import BaseChatModel
from .profile import ModelProfile, capabilities_from_profile

__all__ = [
    "CONTRACT_VERSION",
    "AdapterDeclaration",
    "ConformanceError",
    "check_adapter_declaration",
    "check_model_conformance",
]

#: Version of the provider-adapter contract (Q64).  Bump on breaking changes to
#: the adapter-facing contract (``BaseChatModel`` hooks, ``ModelProfile``,
#: error family).
CONTRACT_VERSION = "1"

#: Default compatible freechain range for adapters built against this contract.
FREECHAIN_VERSION_RANGE = ">=0.0.1,<0.1"


class ConformanceError(AssertionError):
    """Raised when an adapter violates the conformance contract (Q64)."""


@dataclass(frozen=True)
class AdapterDeclaration:
    """Self-declaration of a provider adapter (Q64).

    Attributes:
        name: provider / adapter identifier (e.g. ``"openai-compatible"``).
        contract_version: adapter-contract version implemented
            (:data:`CONTRACT_VERSION`).
        freechain_requires: supported freechain version range — comma-separated
            clauses with ``>=`` / ``<=`` / ``>`` / ``<`` / ``==`` and dotted
            numeric versions (e.g. ``">=0.0.1,<0.1"``).
        external_sdk_requires: optional vendor-SDK constraints (adapter-side
            only; freechain core ships no vendor SDK — Q65), e.g.
            ``{"anthropic": ">=0.40,<1"}``.  Empty for zero-SDK adapters.
    """

    name: str
    contract_version: str = CONTRACT_VERSION
    freechain_requires: str = FREECHAIN_VERSION_RANGE
    external_sdk_requires: dict[str, str] = field(default_factory=dict)


def _freechain_version() -> str:
    from freechain import __version__

    return __version__


def _parse_version(text: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", text)
    if not parts:
        raise ConformanceError(f"invalid version string {text!r}")
    return tuple(int(part) for part in parts)


def _version_satisfies(version: str, spec: str) -> bool:
    """Minimal comma-separated version-range matcher (no packaging dependency)."""
    current = _parse_version(version)
    clauses = [clause.strip() for clause in spec.split(",") if clause.strip()]
    if not clauses:
        raise ConformanceError(f"empty version range {spec!r}")
    for clause in clauses:
        match = re.fullmatch(r"(>=|<=|==|>|<)\s*(\S+)", clause)
        if match is None:
            raise ConformanceError(f"unsupported version specifier clause {clause!r}")
        operator, target_raw = match.group(1), match.group(2)
        target = _parse_version(target_raw)
        length = max(len(current), len(target))
        left = current + (0,) * (length - len(current))
        right = target + (0,) * (length - len(target))
        checks = {
            ">=": left >= right,
            "<=": left <= right,
            "==": left == right,
            ">": left > right,
            "<": left < right,
        }
        if not checks[operator]:
            return False
    return True


def check_adapter_declaration(
    declaration: AdapterDeclaration,
    *,
    freechain_version: str | None = None,
) -> None:
    """Validate an adapter's self-declaration against the current contract (Q64)."""
    if not declaration.name.strip():
        raise ConformanceError("adapter declaration name must not be empty")
    if declaration.contract_version != CONTRACT_VERSION:
        raise ConformanceError(
            f"adapter {declaration.name!r} targets contract version "
            f"{declaration.contract_version!r}, expected {CONTRACT_VERSION!r}"
        )
    version = freechain_version or _freechain_version()
    if not _version_satisfies(version, declaration.freechain_requires):
        raise ConformanceError(
            f"adapter {declaration.name!r} requires freechain "
            f"{declaration.freechain_requires}, current version is {version}"
        )
    for sdk, spec in declaration.external_sdk_requires.items():
        if not sdk.strip() or not spec.strip():
            raise ConformanceError(
                f"adapter {declaration.name!r} has an invalid external_sdk_requires "
                f"entry {sdk!r}: {spec!r}"
            )


class _ConformanceProbe(BaseModel):
    """Minimal structured-output schema used by the conformance suite."""

    answer: str


def check_model_conformance(
    model: BaseChatModel,
    *,
    messages: list[BaseMessage] | None = None,
    exercise_async: bool = True,
    exercise_streaming: bool | None = None,
) -> None:
    """Run the shared behavioural conformance checks against ``model`` (Q64).

    Checks the declaration (when present), profile/capability coherence,
    structured-output wiring, ``bind_tools``, ``invoke``, streaming (when the
    profile declares it or ``exercise_streaming=True``) and the async entry
    points.  Raises :class:`ConformanceError` on the first violation.

    Adapters run this in their own test suites with recorded fixtures or mocked
    transports — the checks perform real model calls and must never run against
    a live endpoint in core CI.
    """
    if not isinstance(model, BaseChatModel):
        raise ConformanceError(
            f"adapter model must be a freechain BaseChatModel, got {type(model).__name__}"
        )
    declaration = model.adapter_declaration
    if declaration is not None:
        check_adapter_declaration(declaration)

    profile = model.model_profile
    if not isinstance(profile, ModelProfile):
        raise ConformanceError("model_profile must be a ModelProfile instance")
    if profile.model_name and model.model_name and profile.model_name != model.model_name:
        raise ConformanceError(
            f"profile.model_name {profile.model_name!r} does not match "
            f"model.model_name {model.model_name!r}"
        )
    derived_caps = capabilities_from_profile(profile)
    if model.capabilities != derived_caps:
        raise ConformanceError(
            f"capability tags {sorted(model.capabilities)} disagree with the profile "
            f"(expected {sorted(derived_caps)})"
        )

    # structured-output wiring must match the declared capability
    declares_structured = bool(profile.structured_output_methods) or profile.supports_tools
    try:
        structured = model.with_structured_output(_ConformanceProbe)
    except ValueError:
        if declares_structured:
            raise ConformanceError(
                "profile declares structured output / tool support but "
                "with_structured_output failed"
            ) from None
    else:
        if not declares_structured:
            raise ConformanceError(
                "model does not declare structured output capability but "
                "with_structured_output succeeded"
            )
        allowed = structured.method in profile.structured_output_methods or (
            structured.method == "tool_calling" and profile.supports_tools
        )
        if not allowed:
            raise ConformanceError(
                f"auto-selected structured-output method {structured.method!r} "
                "is not declared in the profile"
            )

    bound = model.bind_tools([])
    if not isinstance(bound, BaseChatModel):
        raise ConformanceError("bind_tools() must return a BaseChatModel")

    probe_messages: list[BaseMessage] = (
        list(messages) if messages is not None else [HumanMessage("Reply with the single word: ok")]
    )
    response = model.invoke(probe_messages)
    if not isinstance(response, AIMessage):
        raise ConformanceError(f"invoke() must return AIMessage, got {type(response).__name__}")
    if response.type != "ai":
        raise ConformanceError(
            f"invoke() returned AIMessage with type {response.type!r}, expected 'ai'"
        )

    streaming = profile.supports_streaming if exercise_streaming is None else exercise_streaming
    if streaming:
        chunks = list(model.stream(probe_messages))
        if not chunks:
            raise ConformanceError("stream() yielded no chunks although streaming is declared")
        for chunk in chunks:
            if not isinstance(chunk, AIMessageChunk):
                raise ConformanceError(
                    f"stream() must yield AIMessageChunk, got {type(chunk).__name__}"
                )
        aggregate_message_chunks(chunks)

    if exercise_async:

        async def _check_async() -> None:
            async_response = await model.ainvoke(probe_messages)
            if not isinstance(async_response, AIMessage):
                raise ConformanceError(
                    f"ainvoke() must return AIMessage, got {type(async_response).__name__}"
                )
            if streaming:
                async_chunks = [chunk async for chunk in model.astream(probe_messages)]
                if not async_chunks:
                    raise ConformanceError(
                        "astream() yielded no chunks although streaming is declared"
                    )
                for chunk in async_chunks:
                    if not isinstance(chunk, AIMessageChunk):
                        raise ConformanceError(
                            f"astream() must yield AIMessageChunk, got {type(chunk).__name__}"
                        )

        anyio.run(_check_async)
