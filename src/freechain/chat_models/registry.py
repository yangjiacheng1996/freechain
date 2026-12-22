"""Provider registry, presets and ``init_chat_model`` (AGENTS.md Q60-Q62).

Resolution is **explicit**: ``init_chat_model("provider:model", ...)`` (or
``model_provider=...``) looks up the provider in

1. the explicit registration table (:func:`register_chat_model`), then
2. the tiny built-in OpenAI-compatible preset table (:data:`PROVIDER_PRESETS`
   — provider prefix → generic adapter + default base URL / profile).

Unknown or missing providers raise a clear error; nothing is auto-installed,
no plugin is discovered implicitly and no request is made at construction time
(Q61 / Q68).  Credentials and endpoint overrides are passed explicitly (Q66).

``configurable_fields=[...]`` (or ``"any"``) returns a
:class:`ConfigurableChatModel` whose construction parameters can be overridden
per call through LangChain-compatible runtime config::

    model = init_chat_model("deepseek:deepseek-flash", api_key=key,
                            configurable_fields=["model", "temperature"])
    model.invoke(messages, config={"configurable": {"model": "deepseek-v4-pro"}})

Third-party provider plugins are **never discovered implicitly**: call
:func:`discover_providers` explicitly to load them from the
``freechain.providers`` entry-point group, optionally narrowed to an explicit
trusted distribution allowlist (Q61).
"""

from __future__ import annotations

import importlib.metadata
from collections.abc import AsyncIterator, Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from freechain.messages import AIMessage, AIMessageChunk, BaseMessage

from .base import BaseChatModel
from .openai_compatible import DEFAULT_BASE_URL, OpenAIChatModel
from .profile import ModelProfile, StructuredOutputMethod

__all__ = [
    "PROVIDER_ENTRY_POINT_GROUP",
    "PROVIDER_PRESETS",
    "ConfigurableChatModel",
    "ProviderPreset",
    "discover_providers",
    "init_chat_model",
    "list_providers",
    "register_chat_model",
    "unregister_chat_model",
]

#: Entry-point group that provider plugins declare to advertise themselves;
#: :func:`discover_providers` loads from it only when called explicitly (Q61).
PROVIDER_ENTRY_POINT_GROUP = "freechain.providers"

#: Factory called as ``factory(model_name, **kwargs) -> BaseChatModel``.
ChatModelFactory = Callable[..., BaseChatModel]


@dataclass(frozen=True)
class ProviderPreset:
    """Built-in preset for a well-known OpenAI-compatible endpoint (Q62 / Q70).

    A preset carries defaults for the generic adapter: base URL, the
    structured-output strategies the provider is known to support, and — where
    the vendor documents them — provider-level model metadata (context window,
    vision / reasoning support).  These are *defaults*: callers may override
    everything by passing an explicit ``profile=`` to ``init_chat_model``.
    No vendor SDK is involved.
    """

    base_url: str
    structured_output_methods: tuple[StructuredOutputMethod, ...] = ("tool_calling",)
    description: str = ""
    context_window: int | None = None
    max_output_tokens: int | None = None
    supports_vision: bool = False
    supports_reasoning: bool = False


#: Tiny built-in OpenAI-compatible provider preset table (Q62).  Keep it small:
#: unknown / native-protocol providers are added via explicit adapters
#: (``register_chat_model``) or by passing a model instance directly.
#:
#: Model metadata below are provider-level defaults taken from the vendors'
#: published docs (DeepSeek / MiniMax); they describe the flagship models and
#: may differ per model — override with ``profile=`` when needed.  OpenAI is
#: left conservative (metadata varies widely across its model family).
PROVIDER_PRESETS: dict[str, ProviderPreset] = {
    "openai": ProviderPreset(
        base_url=DEFAULT_BASE_URL,
        structured_output_methods=("json_schema", "json_object", "tool_calling"),
        description="OpenAI public API",
    ),
    "deepseek": ProviderPreset(
        base_url="https://api.deepseek.com/v1",
        structured_output_methods=("json_schema", "json_object", "tool_calling"),
        description="DeepSeek OpenAI-compatible API",
        context_window=1_000_000,
        max_output_tokens=384_000,
        supports_vision=True,
        supports_reasoning=True,
    ),
    "minimax": ProviderPreset(
        base_url="https://api.minimaxi.com/v1",
        structured_output_methods=("json_object", "tool_calling"),
        description="MiniMax OpenAI-compatible API",
        context_window=1_024_000,
        supports_vision=True,
        supports_reasoning=True,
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


def _normalized(name: str) -> str:
    """Normalise a provider / distribution name for comparison."""
    return name.strip().lower()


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


def _create_chat_model(
    model: str, model_provider: str | None, kwargs: dict[str, Any]
) -> BaseChatModel:
    """Build a concrete chat model from a spec via the registry / presets."""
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
    call_kwargs = dict(kwargs)
    base_url = call_kwargs.pop("base_url", preset.base_url)
    profile = call_kwargs.pop("profile", None)
    if profile is None:
        profile = ModelProfile(
            provider=provider,
            model_name=model_name,
            context_window=preset.context_window,
            max_output_tokens=preset.max_output_tokens,
            supports_tools=True,
            supports_streaming=True,
            supports_vision=preset.supports_vision,
            supports_reasoning=preset.supports_reasoning,
            structured_output_methods=preset.structured_output_methods,
        )
    return OpenAIChatModel(
        model_name,
        base_url=base_url,
        provider=provider,
        profile=profile,
        **call_kwargs,
    )


def discover_providers(
    *,
    allow: Sequence[str] | None = None,
    deny: Sequence[str] = (),
    group: str = PROVIDER_ENTRY_POINT_GROUP,
) -> list[str]:
    """Discover and load provider plugins from installed entry points (Q61).

    Trust model: discovery is **never implicit** — it only happens when this
    function is called.  Each entry point in ``group`` must resolve to a
    zero-argument callable that registers providers via
    :func:`register_chat_model` (a module that registers on import also works:
    loading it is the side effect).  ``allow`` narrows loading to entry points
    whose owning distribution is listed — the explicit trusted scope; ``deny``
    removes distributions.  Returns the provider names newly registered.
    """
    allowed = {_normalized(name) for name in allow} if allow is not None else None
    denied = {_normalized(name) for name in deny}
    before = set(_REGISTERED)
    for entry_point in importlib.metadata.entry_points(group=group):
        dist_name = _normalized(getattr(getattr(entry_point, "dist", None), "name", "") or "")
        if allowed is not None and dist_name not in allowed:
            continue
        if dist_name in denied:
            continue
        hook = entry_point.load()
        if callable(hook):
            hook()
    return sorted(set(_REGISTERED) - before)


class ConfigurableChatModel(BaseChatModel):
    """A chat model whose construction parameters are overridable per call (Q60).

    Returned by ``init_chat_model(..., configurable_fields=[...])``.  The listed
    fields (including ``model`` / ``model_provider`` when listed) can be
    overridden for a single call via LangChain-compatible runtime config::

        model.invoke(
            messages,
            config={"configurable": {"model": "deepseek-v4-pro", "temperature": 0.2}},
        )

    Construction parameters act as defaults; a model is built for each call
    that carries overrides (building performs no network I/O).  Unknown or
    non-configurable fields raise a clear ``ValueError``.  Passing
    ``configurable_fields="any"`` allows overriding any field.  ``bind_tools``
    and ``with_structured_output`` work as on any other model (the runtime
    ``config`` flows through).
    """

    def __init__(
        self,
        *,
        resolver: Callable[[str, str | None, dict[str, Any]], BaseChatModel],
        model: str,
        model_provider: str | None,
        defaults: dict[str, Any],
        configurable_fields: frozenset[str] | None,
    ) -> None:
        self._resolver = resolver
        self._model_spec = model
        self._model_provider = model_provider
        self._defaults = dict(defaults)
        #: ``None`` means "any field is configurable".
        self._configurable_fields = configurable_fields
        resolved_provider, _ = _split_model_spec(model, model_provider)
        self._resolved_provider = resolved_provider
        default_model = resolver(model, model_provider, dict(defaults))
        self._default_model = default_model
        self.model_name = default_model.model_name
        self.capabilities = default_model.capabilities
        self.profile = default_model.profile

    # -- configuration resolution ------------------------------------------

    @staticmethod
    def _overrides(config: Mapping[str, Any] | None) -> dict[str, Any]:
        if config is None:
            return {}
        if not isinstance(config, Mapping):
            raise TypeError("config must be a mapping, e.g. {'configurable': {...}}")
        raw = config.get("configurable")
        if raw is None:
            return {}
        if not isinstance(raw, Mapping):
            raise TypeError("config['configurable'] must be a mapping")
        return dict(raw)

    def _for_config(self, config: Mapping[str, Any] | None) -> BaseChatModel:
        overrides = self._overrides(config)
        if not overrides:
            return self._default_model
        kwargs = dict(self._defaults)
        spec = self._model_spec
        provider = self._resolved_provider
        provider_overridden = False
        for key, value in overrides.items():
            if self._configurable_fields is not None and key not in self._configurable_fields:
                allowed = ", ".join(sorted(self._configurable_fields)) or "(none)"
                raise ValueError(
                    f"field {key!r} is not configurable; configurable_fields: {allowed}"
                )
            if key == "model":
                if not isinstance(value, str) or not value.strip():
                    raise ValueError("configurable 'model' override must be a non-empty string")
                spec = value
            elif key == "model_provider":
                if value is not None and not isinstance(value, str):
                    raise ValueError(
                        "configurable 'model_provider' override must be a string or None"
                    )
                provider = value
                provider_overridden = True
            else:
                kwargs[key] = value
        if "model" in overrides and not provider_overridden:
            provider = None if ":" in spec else self._resolved_provider
        elif provider_overridden and "model" not in overrides and ":" in spec:
            # provider switched explicitly: drop the old prefix from the spec
            spec = spec.split(":", 1)[1]
        return self._resolver(spec, provider, kwargs)

    # -- public API ---------------------------------------------------------

    def invoke(
        self,
        messages: Sequence[BaseMessage],
        *,
        config: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> AIMessage:
        return self._for_config(config).invoke(messages, **kwargs)

    async def ainvoke(
        self,
        messages: Sequence[BaseMessage],
        *,
        config: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> AIMessage:
        return await self._for_config(config).ainvoke(messages, **kwargs)

    def stream(
        self,
        messages: Sequence[BaseMessage],
        *,
        config: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Iterator[AIMessageChunk]:
        return self._for_config(config).stream(messages, **kwargs)

    async def astream(
        self,
        messages: Sequence[BaseMessage],
        *,
        config: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[AIMessageChunk]:
        async for chunk in self._for_config(config).astream(messages, **kwargs):
            yield chunk

    # -- generation hooks (delegate to the resolved concrete model) ---------

    def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        config = kwargs.pop("config", None)
        return self._for_config(config).invoke(messages, **kwargs)

    async def _agenerate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        config = kwargs.pop("config", None)
        return await self._for_config(config).ainvoke(messages, **kwargs)

    def _stream(self, messages: Sequence[BaseMessage], **kwargs: Any) -> Iterator[AIMessageChunk]:
        config = kwargs.pop("config", None)
        return self._for_config(config).stream(messages, **kwargs)

    async def _astream(
        self, messages: Sequence[BaseMessage], **kwargs: Any
    ) -> AsyncIterator[AIMessageChunk]:
        config = kwargs.pop("config", None)
        async for chunk in self._for_config(config).astream(messages, **kwargs):
            yield chunk


def init_chat_model(
    model: str,
    *,
    model_provider: str | None = None,
    configurable_fields: Sequence[str] | Literal["any"] | None = None,
    **kwargs: Any,
) -> BaseChatModel:
    """Initialise a chat model from a ``provider:model`` spec (Q60/Q61).

    Args:
        model: ``"provider:model"`` (e.g. ``"openai:gpt-4o"``,
            ``"deepseek:deepseek-flash"``).  A bare model name is accepted when
            ``model_provider`` is given.
        model_provider: explicit provider name; must agree with the prefix when
            both are present.
        configurable_fields: when provided (a non-empty sequence of constructor
            field names, or ``"any"``), returns a
            :class:`ConfigurableChatModel` whose fields can be overridden per
            call via ``config={"configurable": {...}}``.  Empty / ``None``
            returns a concrete model.
        **kwargs: forwarded to the provider factory / adapter (``api_key``,
            ``base_url``, ``headers``, ``timeout``, ``profile`` ...).

    Returns:
        A :class:`BaseChatModel` ready to invoke (no network I/O happens during
        construction — Q68).

    Raises:
        TypeError: ``model`` is not a non-empty string (or ``config`` shapes
            are wrong at invoke time).
        ValueError: missing provider, conflicting providers, or unknown provider
            (the message lists the known providers).
    """
    if not isinstance(model, str) or not model.strip():
        raise TypeError("init_chat_model 'model' must be a non-empty string")

    is_configurable = False
    configurable_set: frozenset[str] | None = None
    if configurable_fields is not None:
        if isinstance(configurable_fields, str):
            if configurable_fields != "any":
                raise ValueError('configurable_fields must be a sequence of field names or "any"')
            is_configurable = True
            configurable_set = None
        else:
            fields = [str(name) for name in configurable_fields]
            if fields:
                is_configurable = True
                configurable_set = frozenset(fields)

    if not is_configurable:
        return _create_chat_model(model, model_provider, dict(kwargs))
    return ConfigurableChatModel(
        resolver=_create_chat_model,
        model=model,
        model_provider=model_provider,
        defaults=dict(kwargs),
        configurable_fields=configurable_set,
    )
