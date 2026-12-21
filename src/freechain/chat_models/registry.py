"""Provider registry, presets and ``init_chat_model`` (AGENTS.md Q60-Q62).

Resolution is **explicit**: ``init_chat_model("provider:model", ...)`` (or
``model_provider=...``) looks up the provider in

1. the explicit registration table (:func:`register_chat_model`), then
2. the tiny built-in OpenAI-compatible preset table (:data:`PROVIDER_PRESETS`
   — provider prefix → generic adapter + default base URL / profile).

Unknown or missing providers raise a clear error; nothing is auto-installed,
no plugin is discovered implicitly and no request is made at construction time
(Q61 / Q68).  Credentials and endpoint overrides are passed explicitly (Q66).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from .base import BaseChatModel
from .openai_compatible import DEFAULT_BASE_URL, OpenAIChatModel
from .profile import ModelProfile, StructuredOutputMethod

__all__ = [
    "PROVIDER_PRESETS",
    "ProviderPreset",
    "init_chat_model",
    "list_providers",
    "register_chat_model",
    "unregister_chat_model",
]

#: Factory called as ``factory(model_name, **kwargs) -> BaseChatModel``.
ChatModelFactory = Callable[..., BaseChatModel]


@dataclass(frozen=True)
class ProviderPreset:
    """Built-in preset for a well-known OpenAI-compatible endpoint (Q62).

    A preset only carries defaults for the generic adapter: base URL and the
    structured-output strategies the provider is known to support.  No vendor
    SDK is involved.
    """

    base_url: str
    structured_output_methods: tuple[StructuredOutputMethod, ...] = ("tool_calling",)
    description: str = ""


#: Tiny built-in OpenAI-compatible provider preset table (Q62).  Keep it small:
#: unknown / native-protocol providers are added via explicit adapters
#: (``register_chat_model``) or by passing a model instance directly.
PROVIDER_PRESETS: dict[str, ProviderPreset] = {
    "openai": ProviderPreset(
        base_url=DEFAULT_BASE_URL,
        structured_output_methods=("json_schema", "json_object", "tool_calling"),
        description="OpenAI public API",
    ),
    "deepseek": ProviderPreset(
        base_url="https://api.deepseek.com/v1",
        structured_output_methods=("json_object", "tool_calling"),
        description="DeepSeek OpenAI-compatible API",
    ),
    "minimax": ProviderPreset(
        base_url="https://api.minimaxi.com/v1",
        structured_output_methods=("tool_calling",),
        description="MiniMax OpenAI-compatible API",
    ),
}

_REGISTERED: dict[str, ChatModelFactory] = {}


def register_chat_model(
    provider: str,
    factory: ChatModelFactory,
    *,
    replace: bool = False,
) -> None:
    """Register an explicit provider factory for ``init_chat_model`` (Q61).

    Args:
        provider: provider name (case-insensitive, matched against the
            ``provider:`` prefix or ``model_provider=``).
        factory: called as ``factory(model_name, **kwargs)`` and must return a
            :class:`~freechain.chat_models.base.BaseChatModel`.
        replace: allow overriding an existing registration (or a preset name).
            Default ``False`` raises on collision.

    Registration is local and explicit: no plugin discovery happens and no
    network call is made.
    """
    name = provider.strip().lower()
    if not name:
        raise ValueError("provider name must not be empty")
    if name in _REGISTERED and not replace:
        raise ValueError(f"provider {name!r} is already registered; pass replace=True to override")
    _REGISTERED[name] = factory


def unregister_chat_model(provider: str) -> None:
    """Remove a previously registered provider factory (no-op if absent)."""
    _REGISTERED.pop(provider.strip().lower(), None)


def list_providers() -> tuple[str, ...]:
    """Known provider names: presets plus registered factories (sorted)."""
    return tuple(sorted({*PROVIDER_PRESETS, *_REGISTERED}))


def _split_model_spec(model: str, model_provider: str | None) -> tuple[str | None, str]:
    prefix: str | None = None
    model_name = model
    if ":" in model:
        candidate, rest = model.split(":", 1)
        if candidate and rest:
            prefix = candidate.strip().lower()
            model_name = rest
    if model_provider is not None:
        provider = model_provider.strip().lower()
        if prefix is not None and prefix != provider:
            raise ValueError(
                f"conflicting providers: model prefix {prefix!r} vs "
                f"model_provider {model_provider!r}"
            )
        return provider, model_name
    return prefix, model_name


def init_chat_model(
    model: str,
    *,
    model_provider: str | None = None,
    configurable_fields: Sequence[str] | None = None,
    **kwargs: Any,
) -> BaseChatModel:
    """Initialise a chat model from a ``provider:model`` spec (Q60/Q61).

    Args:
        model: ``"provider:model"`` (e.g. ``"openai:gpt-4o"``,
            ``"deepseek:deepseek-flash"``).  A bare model name is accepted when
            ``model_provider`` is given.
        model_provider: explicit provider name; must agree with the prefix when
            both are present.
        configurable_fields: accepted for LangChain signature parity but not
            implemented yet — passing a non-empty value raises
            ``NotImplementedError`` (see COMPAT.md; pass explicit kwargs).
        **kwargs: forwarded to the provider factory / adapter (``api_key``,
            ``base_url``, ``headers``, ``timeout``, ``profile`` ...).

    Returns:
        A :class:`BaseChatModel` ready to invoke (no network I/O happens during
        construction — Q68).

    Raises:
        ValueError: missing provider, conflicting providers, or unknown provider
            (the message lists the known providers).
    """
    if not isinstance(model, str) or not model.strip():
        raise TypeError("init_chat_model 'model' must be a non-empty string")
    if configurable_fields:
        raise NotImplementedError(
            "configurable_fields is not supported yet (deferred — see COMPAT.md); "
            "pass explicit provider kwargs instead"
        )
    provider, model_name = _split_model_spec(model, model_provider)
    known = ", ".join(list_providers()) or "(none)"
    if provider is None:
        raise ValueError(
            f"cannot determine provider for model {model!r}; use 'provider:model' "
            f"or pass model_provider=... (known providers: {known})"
        )
    if not model_name:
        raise ValueError(f"model name must not be empty in {model!r}")
    if provider in _REGISTERED:
        return _REGISTERED[provider](model_name, **kwargs)
    preset = PROVIDER_PRESETS.get(provider)
    if preset is None:
        raise ValueError(
            f"unknown model provider {provider!r} (known providers: {known}); register "
            "an adapter with register_chat_model(...) or pass a BaseChatModel instance directly"
        )
    base_url = kwargs.pop("base_url", preset.base_url)
    profile = kwargs.pop("profile", None)
    if profile is None:
        profile = ModelProfile(
            provider=provider,
            model_name=model_name,
            supports_tools=True,
            supports_streaming=True,
            structured_output_methods=preset.structured_output_methods,
        )
    return OpenAIChatModel(
        model_name,
        base_url=base_url,
        provider=provider,
        profile=profile,
        **kwargs,
    )
