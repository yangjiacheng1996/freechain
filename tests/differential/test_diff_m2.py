"""Differential scenarios for the M2 provider layer (Q92).

Verdicts (SAME / STRICTER / DIFF) match COMPAT.md §3 registrations verbatim.
Upstream anchors: langchain 1.7.1 / langchain-core 1.9.6 (see COMPAT.md
differential-baseline).  When the ``differential`` dependency group is not
installed the whole module skips (Q86): ``uv sync``.
"""

from __future__ import annotations

from typing import Any

import pytest

pytest.importorskip(
    "langchain_core",
    reason="differential group not installed; run: uv sync",
)
pytest.importorskip(
    "langchain",
    reason="differential group not installed; run: uv sync",
)

from langchain_core.language_models import BaseChatModel as LCBaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage as LCAIMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402
from langchain_core.utils.function_calling import convert_to_openai_tool  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from freechain.chat_models import (  # noqa: E402
    FakeChatModel,
    ModelProfile,
    init_chat_model,
)
from freechain.chat_models.structured import build_schema_tool, resolve_schema  # noqa: E402
from freechain.messages import AIMessage, HumanMessage  # noqa: E402


class _LCMinimal(LCBaseChatModel):
    """Bare LangChain chat model: only the required `_generate` hook."""

    @property
    def _llm_type(self) -> str:
        return "minimal"

    def _generate(
        self,
        messages: list[Any],
        stop: Any = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=LCAIMessage(content="ok"))])


class Person(BaseModel):
    """A person record."""

    name: str
    age: int


def test_diff_with_structured_output_default() -> None:
    """DIFF (COMPAT §3 with_structured_output row): LangChain's base class
    raises ``NotImplementedError`` (adapters must implement it); freechain's
    ``BaseChatModel`` provides a generic default implementation — any model
    that declares a structured-output capability works.
    """
    lc_model = _LCMinimal()
    with pytest.raises(NotImplementedError):
        lc_model.with_structured_output(Person)

    fc_model = FakeChatModel(
        [AIMessage(content='{"name": "A", "age": 1}')],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    structured = fc_model.with_structured_output(Person)
    assert structured.method == "json_object"
    assert structured.invoke([HumanMessage("who?")]).name == "A"


def test_diff_init_chat_model_unknown_provider() -> None:
    """SAME (COMPAT §3 init_chat_model row): an unknown provider and an
    underivable provider both raise ``ValueError`` on each side (message text
    differs; neither auto-installs or touches the network).
    """
    from langchain.chat_models import init_chat_model as lc_init

    with pytest.raises(ValueError):
        lc_init("whatever-model", model_provider="unknown-provider-xyz", api_key="k")
    with pytest.raises(ValueError):
        lc_init("whatever-model", api_key="k")
    with pytest.raises(ValueError):
        init_chat_model("whatever-model", model_provider="unknown-provider-xyz", api_key="k")
    with pytest.raises(ValueError):
        init_chat_model("whatever-model", api_key="k")


def test_diff_structured_output_schema_tool() -> None:
    """SAME（语义）/ DIFF（schema 修饰键）(COMPAT §3 structured-schema-tool row):
    tool name / description / required / property types agree; LangChain strips
    pydantic ``title`` keywords from the parameter schema while freechain keeps
    the raw pydantic JSON schema.
    """
    lc_tool = convert_to_openai_tool(Person)
    fc_tool = build_schema_tool(resolve_schema(Person)).tool_schema()

    assert lc_tool["type"] == fc_tool["type"] == "function"
    assert lc_tool["function"]["name"] == fc_tool["function"]["name"] == "Person"
    assert (
        lc_tool["function"]["description"]
        == fc_tool["function"]["description"]
        == "A person record."
    )
    lc_params = lc_tool["function"]["parameters"]
    fc_params = fc_tool["function"]["parameters"]
    assert lc_params["required"] == fc_params["required"] == ["name", "age"]
    assert set(lc_params["properties"]) == set(fc_params["properties"]) == {"name", "age"}
    for key in ("name", "age"):
        assert lc_params["properties"][key]["type"] == fc_params["properties"][key]["type"]
    # registered DIFF nuance: pydantic schema keywords retained on the freechain side
    assert "title" not in lc_params
    assert "title" in fc_params
    assert "title" not in lc_params["properties"]["name"]
    assert "title" in fc_params["properties"]["name"]


def test_diff_profile_attribute_defaults() -> None:
    """DIFF (COMPAT §3 capability-profile row): LangChain exposes only a
    ``profile`` attribute (``None`` by default, no derived view); freechain
    keeps ``profile`` (``None`` by default) and always provides a derived
    ``model_profile`` property.
    """
    lc_model = _LCMinimal()
    fc_model = FakeChatModel([AIMessage(content="ok")], capabilities=frozenset({"streaming"}))
    assert lc_model.profile is None
    assert fc_model.profile is None
    assert not hasattr(lc_model, "model_profile")
    profile = fc_model.model_profile
    assert isinstance(profile, ModelProfile)
    assert profile.supports_streaming is True
