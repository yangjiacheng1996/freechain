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
from langchain_core.messages import HumanMessage as LCHumanMessage
from langchain_core.messages import convert_to_openai_messages as lc_convert_to_openai_messages
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402
from langchain_core.utils.function_calling import convert_to_openai_tool  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from freechain.chat_models import (  # noqa: E402
    FakeChatModel,
    ModelProfile,
    init_chat_model,
)
from freechain.chat_models.structured import build_schema_tool, resolve_schema  # noqa: E402
from freechain.messages import AIMessage, HumanMessage, convert_to_openai_messages  # noqa: E402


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


def test_diff_convert_to_openai_messages_multimodal() -> None:
    """SAME (COMPAT §1 convert_to_openai_messages row): multimodal content-block
    translation matches LangChain's OpenAI mapping (text / image_url /
    input_audio / file), including ``text_format="block"`` (both sides
    translate blocks); unsupported video raises ``ValueError`` on both sides.
    Registered DIFF nuance: LangChain appends a placeholder ``filename`` to
    every file part (even ``file_id`` ones) while freechain keeps ``file_id``
    parts clean.
    """
    image_block: dict[str, Any] = {
        "type": "image",
        "url": "https://example.test/a.png",
        "extras": {"detail": "high"},
    }
    image_blocks: list[Any] = [image_block]
    blocks: list[Any] = [
        {"type": "text", "text": "describe"},
        image_block,
        {"type": "audio", "base64": "ZGF0YQ==", "mime_type": "audio/wav"},
    ]

    lc_out = lc_convert_to_openai_messages([LCHumanMessage(content=blocks)])
    fc_out = convert_to_openai_messages([HumanMessage(content=blocks)])
    assert lc_out == fc_out

    # file blocks: LangChain appends a placeholder filename to *every* file
    # part (even ``file_id`` ones); freechain keeps ``file_id`` parts clean —
    # registered DIFF nuance, pinned explicitly below.
    file_blocks: list[Any] = [{"type": "file", "file_id": "file-1"}]
    lc_file = lc_convert_to_openai_messages([LCHumanMessage(content=file_blocks)])
    fc_file = convert_to_openai_messages([HumanMessage(content=file_blocks)])
    assert isinstance(fc_file, list)
    assert lc_file[0]["content"] == [
        {"type": "file", "file": {"file_id": "file-1", "filename": "LC_AUTOGENERATED"}}
    ]
    assert fc_file[0]["content"] == [{"type": "file", "file": {"file_id": "file-1"}}]

    # unsupported video raises ValueError on both sides
    video: list[Any] = [{"type": "video", "url": "https://example.test/v.mp4"}]
    with pytest.raises(ValueError):
        lc_convert_to_openai_messages([LCHumanMessage(content=video)])
    with pytest.raises(ValueError):
        convert_to_openai_messages([HumanMessage(content=video)])

    # text_format="block": both sides translate blocks into OpenAI parts
    # (identical behaviour; the only format difference is string joining).
    expected_part = {
        "type": "image_url",
        "image_url": {"url": "https://example.test/a.png", "detail": "high"},
    }
    lc_blocks = lc_convert_to_openai_messages(
        [LCHumanMessage(content=image_blocks)], text_format="block"
    )
    fc_blocks = convert_to_openai_messages(
        [HumanMessage(content=image_blocks)], text_format="block"
    )
    assert isinstance(fc_blocks, list)
    assert lc_blocks[0]["content"] == [expected_part]
    assert fc_blocks[0]["content"] == [expected_part]
