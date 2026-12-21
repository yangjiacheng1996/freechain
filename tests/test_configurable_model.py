"""M2 follow-up contract tests: ``init_chat_model(configurable_fields=...)``.

Pins Q60: ``configurable_fields`` returns a :class:`ConfigurableChatModel`
whose constructor fields can be overridden per call via LangChain-compatible
runtime config ``{"configurable": {...}}``; construction parameters act as
defaults.  All offline (registered fake provider).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, TypedDict

import anyio
import pytest

from freechain.chat_models import (
    ConfigurableChatModel,
    FakeChatModel,
    init_chat_model,
    register_chat_model,
    unregister_chat_model,
)
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import tool


class Answer(TypedDict):
    answer: str


def _fake_factory(
    created: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> Any:
    def factory(model_name: str, **kwargs: Any) -> FakeChatModel:
        recorded = dict(kwargs)
        content = (
            recorded.pop("content", None)
            or f"{model_name}|{recorded.get('temperature', 'default')}"
        )
        model = FakeChatModel(
            [AIMessage(content=content)],
            model_name=model_name,
            capabilities=frozenset({"streaming", "tools", "structured_output:json_object"}),
        )
        created.append((model_name, recorded, model))
        return model

    return factory


@pytest.fixture()
def cfg_provider() -> Iterator[list[tuple[str, dict[str, Any], FakeChatModel]]]:
    created: list[tuple[str, dict[str, Any], FakeChatModel]] = []
    register_chat_model("cfg-test", _fake_factory(created), replace=True)
    try:
        yield created
    finally:
        unregister_chat_model("cfg-test")


def test_init_chat_model_without_configurable_fields_returns_concrete_model(
    cfg_provider: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> None:
    model = init_chat_model("cfg-test:base")
    assert isinstance(model, FakeChatModel)
    assert not isinstance(model, ConfigurableChatModel)
    empty = init_chat_model("cfg-test:base", configurable_fields=[])
    assert isinstance(empty, FakeChatModel)


def test_configurable_model_defaults_and_override(
    cfg_provider: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> None:
    model = init_chat_model(
        "cfg-test:base",
        temperature=0.1,
        configurable_fields=["model", "temperature"],
    )
    assert isinstance(model, ConfigurableChatModel)
    assert model.model_name == "base"
    assert model.capabilities == frozenset({"streaming", "tools", "structured_output:json_object"})

    # default config → construction defaults (default model reused)
    assert model.invoke([HumanMessage("x")]).content == "base|0.1"
    assert len(cfg_provider) == 1

    # per-call override builds a model with overridden fields
    out = model.invoke(
        [HumanMessage("x")],
        config={"configurable": {"model": "override", "temperature": 0.9}},
    )
    assert out.content == "override|0.9"
    assert [(name, kw) for name, kw, _ in cfg_provider] == [
        ("base", {"temperature": 0.1}),
        ("override", {"temperature": 0.9}),
    ]


def test_configurable_non_configurable_field_raises(
    cfg_provider: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> None:
    model = init_chat_model("cfg-test:base", configurable_fields=["model"])
    with pytest.raises(ValueError, match="not configurable"):
        model.invoke(
            [HumanMessage("x")],
            config={"configurable": {"temperature": 0.5}},
        )


def test_configurable_any_allows_all_fields(
    cfg_provider: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> None:
    model = init_chat_model(
        "cfg-test:base",
        temperature=0.1,
        configurable_fields="any",
    )
    assert isinstance(model, ConfigurableChatModel)
    out = model.invoke(
        [HumanMessage("x")],
        config={"configurable": {"temperature": 0.7}},
    )
    assert out.content == "base|0.7"


def test_configurable_invalid_config_shapes_raise(
    cfg_provider: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> None:
    model = init_chat_model("cfg-test:base", configurable_fields=["model"])
    with pytest.raises(TypeError, match="config must be a mapping"):
        model.invoke([HumanMessage("x")], config="nope")
    with pytest.raises(TypeError, match="configurable"):
        model.invoke([HumanMessage("x")], config={"configurable": "nope"})
    with pytest.raises(ValueError, match="non-empty string"):
        model.invoke(
            [HumanMessage("x")],
            config={"configurable": {"model": ""}},
        )
    with pytest.raises(ValueError, match="non-empty string"):
        model.invoke(
            [HumanMessage("x")],
            config={"configurable": {"model": 123}},
        )


def test_configurable_model_with_prefix_switches_provider(
    cfg_provider: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> None:
    other: list[tuple[str, dict[str, Any], FakeChatModel]] = []
    register_chat_model("cfg-other", _fake_factory(other), replace=True)
    try:
        model = init_chat_model("cfg-test:base", configurable_fields=["model"])
        out = model.invoke(
            [HumanMessage("x")],
            config={"configurable": {"model": "cfg-other:other-model"}},
        )
        assert out.content == "other-model|default"
        assert other[0][0] == "other-model"
        # bare model override keeps the original provider
        out2 = model.invoke(
            [HumanMessage("x")],
            config={"configurable": {"model": "bare-model"}},
        )
        assert out2.content == "bare-model|default"
        assert [name for name, _, _ in cfg_provider] == ["base", "bare-model"]
    finally:
        unregister_chat_model("cfg-other")


def test_configurable_model_provider_override_switches_provider(
    cfg_provider: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> None:
    other: list[tuple[str, dict[str, Any], FakeChatModel]] = []
    register_chat_model("cfg-other", _fake_factory(other), replace=True)
    try:
        model = init_chat_model(
            "cfg-test:base",
            configurable_fields=["model_provider"],
        )
        out = model.invoke(
            [HumanMessage("x")],
            config={"configurable": {"model_provider": "cfg-other"}},
        )
        # prefix dropped, model name kept, other provider used
        assert out.content == "base|default"
        assert other[0][0] == "base"
    finally:
        unregister_chat_model("cfg-other")


def test_configurable_stream_and_astream_apply_config(
    cfg_provider: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> None:
    model = init_chat_model(
        "cfg-test:base",
        temperature=0.1,
        configurable_fields=["model", "temperature"],
    )
    chunks = list(model.stream([HumanMessage("x")]))
    assert [c.content for c in chunks] == ["base|0.1"]

    override_chunks = list(
        model.stream(
            [HumanMessage("x")],
            config={"configurable": {"model": "streamed", "temperature": 0.2}},
        )
    )
    assert [c.content for c in override_chunks] == ["streamed|0.2"]

    async def run() -> list[object]:
        return [
            c.content
            async for c in model.astream(
                [HumanMessage("x")],
                config={"configurable": {"model": "async-model"}},
            )
        ]

    assert anyio.run(run) == ["async-model|0.1"]
    assert cfg_provider[-1][0] == "async-model"


def test_configurable_structured_output_flows_config(
    cfg_provider: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> None:
    model = init_chat_model(
        "cfg-test:base",
        content='{"answer": "42"}',
        configurable_fields=["model"],
    )
    structured = model.with_structured_output(Answer)
    assert structured.method == "json_object"
    assert structured.invoke([HumanMessage("q")]) == {"answer": "42"}
    assert structured.invoke(
        [HumanMessage("q")],
        config={"configurable": {"model": "m2"}},
    ) == {"answer": "42"}
    assert cfg_provider[-1][0] == "m2"


def test_configurable_bind_tools_flows_config(
    cfg_provider: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> None:
    @tool
    def add(a: int, b: int) -> int:
        """Add two integers."""
        return a + b

    model = init_chat_model(
        "cfg-test:base",
        temperature=0.2,
        configurable_fields=["model"],
    )
    bound = model.bind_tools([add])
    out = bound.invoke(
        [HumanMessage("x")],
        config={"configurable": {"model": "tooled"}},
    )
    assert out.content == "tooled|0.2"
    name, _kwargs, concrete = cfg_provider[-1]
    assert name == "tooled"
    assert concrete.calls[0]["kwargs"]["tools"][0]["function"]["name"] == "add"


def test_init_chat_model_invalid_configurable_fields_string(
    cfg_provider: list[tuple[str, dict[str, Any], FakeChatModel]],
) -> None:
    with pytest.raises(ValueError, match="configurable_fields"):
        init_chat_model("cfg-test:base", configurable_fields="model")
