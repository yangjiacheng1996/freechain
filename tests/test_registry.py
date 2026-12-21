"""M2 slice-3 contract tests: provider registry, presets, ``init_chat_model``.

Pins AGENTS.md Q60-Q62: ``provider:model`` resolution through explicit
registration + the tiny OpenAI-compatible preset table, clear errors for
unregistered providers (no auto-install, no implicit network), and explicit
credential/endpoint overrides (Q66).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest

from freechain.chat_models import (
    PROVIDER_PRESETS,
    BaseChatModel,
    ConfigurableChatModel,
    OpenAIChatModel,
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
