"""M2 slice-3 contract tests: provider registry, presets, ``init_chat_model``.

Pins AGENTS.md Q60-Q62: ``provider:model`` resolution through explicit
registration + the tiny OpenAI-compatible preset table, clear errors for
unregistered providers (no auto-install, no implicit network), and explicit
credential/endpoint overrides (Q66).
"""

from __future__ import annotations

import importlib.metadata
from collections.abc import Callable, Sequence
from typing import Any

import pytest

from freechain.chat_models import (
    PROVIDER_ENTRY_POINT_GROUP,
    PROVIDER_PRESETS,
    BaseChatModel,
    ConfigurableChatModel,
    ModelProfile,
    OpenAIChatModel,
    discover_providers,
    init_chat_model,
    list_providers,
    register_chat_model,
    unregister_chat_model,
)
from freechain.messages import AIMessage, BaseMessage


class _CustomModel(BaseChatModel):
    def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        return AIMessage(content=f"custom:{self.model_name}")


def _custom_factory(model_name: str, **kwargs: Any) -> BaseChatModel:
    instance = _CustomModel()
    instance.model_name = model_name
    return instance


# ---------------------------------------------------------------------------
# init_chat_model with presets
# ---------------------------------------------------------------------------


def test_init_chat_model_parses_provider_prefix() -> None:
    model = init_chat_model("deepseek:deepseek-flash", api_key="sk-test")
    assert isinstance(model, OpenAIChatModel)
    assert model.model_name == "deepseek-flash"
    profile = model.model_profile
    assert profile.provider == "deepseek"
    assert profile.model_name == "deepseek-flash"
    assert profile.structured_output_methods == (
        "json_schema",
        "json_object",
        "tool_calling",
    )
    assert model.base_url == PROVIDER_PRESETS["deepseek"].base_url


def test_init_chat_model_openai_preset_methods() -> None:
    model = init_chat_model("openai:gpt-4o", api_key="sk-test")
    assert isinstance(model, OpenAIChatModel)
    assert model.base_url == PROVIDER_PRESETS["openai"].base_url
    assert model.model_profile.structured_output_methods == (
        "json_schema",
        "json_object",
        "tool_calling",
    )


def test_init_chat_model_minimax_preset() -> None:
    model = init_chat_model("minimax:MiniMax-M4", api_key="sk-test")
    assert isinstance(model, OpenAIChatModel)
    assert model.base_url == "https://api.minimaxi.com/v1"
    assert model.model_profile.structured_output_methods == (
        "json_object",
        "tool_calling",
    )


def test_init_chat_model_model_provider_param() -> None:
    model = init_chat_model("gpt-4o", model_provider="openai", api_key="sk-test")
    assert isinstance(model, OpenAIChatModel)
    assert model.model_name == "gpt-4o"
    assert model.model_profile.provider == "openai"


def test_init_chat_model_model_name_with_colons_after_prefix() -> None:
    model = init_chat_model("openai:ft:gpt-4o:acme", api_key="sk-test")
    assert isinstance(model, OpenAIChatModel)
    assert model.model_name == "ft:gpt-4o:acme"


def test_init_chat_model_base_url_override_and_extra_kwargs() -> None:
    model = init_chat_model(
        "deepseek:deepseek-flash",
        api_key="sk-test",
        base_url="https://proxy.example.test/v1",
        timeout=5.0,
        organization="org-x",
    )
    assert isinstance(model, OpenAIChatModel)
    assert model.base_url == "https://proxy.example.test/v1"


def test_list_providers_includes_presets() -> None:
    assert {"openai", "deepseek", "minimax"} <= set(list_providers())


# ---------------------------------------------------------------------------
# Errors (Q61)
# ---------------------------------------------------------------------------


def test_init_chat_model_conflicting_providers_raises() -> None:
    with pytest.raises(ValueError, match="conflicting providers"):
        init_chat_model("openai:gpt-4o", model_provider="deepseek")


def test_init_chat_model_missing_provider_raises() -> None:
    with pytest.raises(ValueError, match="cannot determine provider"):
        init_chat_model("gpt-4o")


def test_init_chat_model_unknown_provider_raises_with_hint() -> None:
    with pytest.raises(ValueError, match="unknown model provider") as info:
        init_chat_model("acme:acme-1")
    message = str(info.value)
    assert "register_chat_model" in message
    assert "openai" in message


def test_init_chat_model_empty_model_raises() -> None:
    with pytest.raises(TypeError):
        init_chat_model("")
    with pytest.raises(TypeError):
        init_chat_model("   ")


def test_init_chat_model_configurable_fields_returns_configurable_model() -> None:
    model = init_chat_model("openai:gpt-4o", api_key="sk-test", configurable_fields=["model"])
    assert isinstance(model, ConfigurableChatModel)


# ---------------------------------------------------------------------------
# Explicit registration (Q61)
# ---------------------------------------------------------------------------


def test_register_chat_model_factory_used() -> None:
    seen: list[tuple[str, dict[str, Any]]] = []

    def factory(model_name: str, **kwargs: Any) -> BaseChatModel:
        seen.append((model_name, kwargs))
        return _custom_factory(model_name)

    register_chat_model("acme-test", factory)
    try:
        model = init_chat_model("acme-test:acme-1", temperature=0.1)
        assert isinstance(model, _CustomModel)
        assert model.model_name == "acme-1"
        assert seen == [("acme-1", {"temperature": 0.1})]
        assert "acme-test" in list_providers()
    finally:
        unregister_chat_model("acme-test")
    assert "acme-test" not in list_providers()


def test_register_chat_model_duplicate_requires_replace() -> None:
    register_chat_model("dup-test", _custom_factory)
    try:
        with pytest.raises(ValueError, match="already registered"):
            register_chat_model("dup-test", _custom_factory)
        register_chat_model("dup-test", _custom_factory, replace=True)
    finally:
        unregister_chat_model("dup-test")


def test_register_chat_model_empty_name_raises() -> None:
    with pytest.raises(ValueError):
        register_chat_model("  ", _custom_factory)


def test_registered_provider_takes_precedence_over_preset() -> None:
    register_chat_model("deepseek", _custom_factory, replace=True)
    try:
        custom = init_chat_model("deepseek:deepseek-flash")
        assert isinstance(custom, _CustomModel)
    finally:
        unregister_chat_model("deepseek")
    # after unregistering, the built-in preset is back
    preset_model = init_chat_model("deepseek:deepseek-flash", api_key="sk-test")
    assert isinstance(preset_model, OpenAIChatModel)


# ---------------------------------------------------------------------------
# Preset model metadata (Q70)
# ---------------------------------------------------------------------------


def test_preset_metadata_deepseek_and_minimax() -> None:
    deepseek = init_chat_model("deepseek:deepseek-flash", api_key="sk-test")
    profile = deepseek.model_profile
    assert profile.context_window == 1_000_000
    assert profile.max_output_tokens == 384_000
    assert profile.supports_vision is True
    assert profile.supports_reasoning is True

    minimax = init_chat_model("minimax:MiniMax-M4", api_key="sk-test")
    mp = minimax.model_profile
    assert mp.context_window == 1_024_000
    assert mp.supports_vision is True
    assert mp.supports_reasoning is True

    # OpenAI metadata varies across its model family: conservative default,
    # callers override with profile=
    openai = init_chat_model("openai:gpt-4o", api_key="sk-test")
    assert openai.model_profile.context_window is None


def test_preset_metadata_overridable_by_profile() -> None:
    override = ModelProfile(
        provider="deepseek",
        model_name="custom",
        context_window=128_000,
        supports_vision=False,
        supports_reasoning=False,
        supports_tools=True,
        supports_streaming=True,
        structured_output_methods=("tool_calling",),
    )
    model = init_chat_model("deepseek:deepseek-flash", api_key="sk-test", profile=override)
    assert model.model_profile.context_window == 128_000
    assert model.model_profile.supports_vision is False


# ---------------------------------------------------------------------------
# Provider plugin discovery (Q61) — explicit, entry-point based, allow/deny
# ---------------------------------------------------------------------------


class _FakeDist:
    def __init__(self, name: str) -> None:
        self.name = name


class _FakeEntryPoint:
    def __init__(self, name: str, dist_name: str, loader: Callable[[], Any]) -> None:
        self.name = name
        self.dist = _FakeDist(dist_name)
        self._loader = loader

    def load(self) -> Any:
        return self._loader()


def test_discover_providers_loads_and_registers(monkeypatch: pytest.MonkeyPatch) -> None:
    loaded: list[str] = []

    def register_acme() -> None:
        loaded.append("acme")
        register_chat_model("acme-disc", _custom_factory)

    def entry_points(group: str) -> list[_FakeEntryPoint]:
        assert group == PROVIDER_ENTRY_POINT_GROUP
        return [_FakeEntryPoint("acme", "acme-dist", register_acme)]

    monkeypatch.setattr(importlib.metadata, "entry_points", entry_points)
    try:
        names = discover_providers()
        assert names == ["acme-disc"]
        assert loaded == ["acme"]
        assert "acme-disc" in list_providers()
    finally:
        unregister_chat_model("acme-disc")


def test_discover_providers_allow_and_deny(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[str] = []

    def register_a() -> None:
        called.append("a")

    def register_b() -> None:
        called.append("b")

    def entry_points(group: str) -> list[_FakeEntryPoint]:
        return [
            _FakeEntryPoint("a", "dist-a", register_a),
            _FakeEntryPoint("b", "dist-b", register_b),
        ]

    monkeypatch.setattr(importlib.metadata, "entry_points", entry_points)
    discover_providers(allow=["dist-a"])
    assert called == ["a"]
    discover_providers(deny=["dist-a"])
    assert called == ["a", "b"]
    discover_providers(allow=["dist-zz"])
    assert called == ["a", "b"]


def test_discover_providers_module_side_effect(monkeypatch: pytest.MonkeyPatch) -> None:
    # a non-callable entry-point value: loading imports the module, whose
    # import side effect registers the provider
    def register_on_import() -> object:
        register_chat_model("acme-mod", _custom_factory)
        return object()

    def entry_points(group: str) -> list[_FakeEntryPoint]:
        return [_FakeEntryPoint("acme-mod", "acme-dist", register_on_import)]

    monkeypatch.setattr(importlib.metadata, "entry_points", entry_points)
    try:
        assert discover_providers() == ["acme-mod"]
    finally:
        unregister_chat_model("acme-mod")


def test_discover_providers_no_entry_points(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(importlib.metadata, "entry_points", lambda group: [])
    assert discover_providers() == []
