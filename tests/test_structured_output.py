"""M2 slice-1 contract tests: capability profile, model errors, structured output.

Pins AGENTS.md Q69 (unified model error family) and Q70 (model profile +
structured output strategies, schema validation, structured error types and
retry hooks), all offline via ``FakeChatModel``.
"""

from __future__ import annotations

from typing import Any, TypedDict

import anyio
import pytest
from pydantic import BaseModel

from freechain.chat_models import (
    FakeChatModel,
    ModelAuthenticationError,
    ModelConnectionError,
    ModelContentRefusalError,
    ModelContextLengthError,
    ModelError,
    ModelProfile,
    ModelRateLimitError,
    ModelServerError,
    ModelTimeoutError,
    ModelToolCallError,
    ModelUnknownError,
    StructuredOutputError,
    StructuredOutputModel,
)
from freechain.messages import AIMessage, HumanMessage, SystemMessage


class Person(BaseModel):
    """A person record."""

    name: str
    age: int


class AnswerTD(TypedDict):
    answer: str


# ---------------------------------------------------------------------------
# ModelProfile (Q70)
# ---------------------------------------------------------------------------


def test_model_profile_derived_from_capabilities() -> None:
    model = FakeChatModel(
        [],
        model_name="m1",
        capabilities=frozenset(
            {
                "tools",
                "streaming",
                "vision",
                "reasoning",
                "structured_output:json_object",
            }
        ),
    )
    profile = model.model_profile
    assert isinstance(profile, ModelProfile)
    assert profile.model_name == "m1"
    assert profile.supports_tools is True
    assert profile.supports_streaming is True
    assert profile.supports_vision is True
    assert profile.supports_reasoning is True
    assert profile.structured_output_methods == ("json_object",)


def test_model_profile_explicit_override() -> None:
    model = FakeChatModel([])
    assert isinstance(model.model_profile, ModelProfile)
    override = ModelProfile(provider="p", model_name="x", supports_tools=True, context_window=1000)
    model.profile = override
    assert model.model_profile is override


# ---------------------------------------------------------------------------
# Structured output — strategy selection (Q70)
# ---------------------------------------------------------------------------


def test_with_structured_output_auto_selects_json_schema() -> None:
    model = FakeChatModel(
        [AIMessage(content='{"name": "Ada", "age": 36}')],
        capabilities=frozenset({"structured_output:json_schema", "structured_output:tool_calling"}),
    )
    structured = model.with_structured_output(Person)
    assert isinstance(structured, StructuredOutputModel)
    assert structured.method == "json_schema"

    person = structured.invoke([HumanMessage("who?")])
    assert isinstance(person, Person)
    assert person.name == "Ada"
    assert person.age == 36

    sent = model.calls[0]["kwargs"]["response_format"]
    assert sent["type"] == "json_schema"
    assert sent["json_schema"]["name"] == "Person"
    assert sent["json_schema"]["schema"]["required"] == ["name", "age"]


def test_with_structured_output_auto_selects_json_object() -> None:
    model = FakeChatModel(
        [AIMessage(content='{"name": "Bob", "age": 40}')],
        capabilities=frozenset({"structured_output:json_object", "structured_output:tool_calling"}),
    )
    structured = model.with_structured_output(Person)
    assert structured.method == "json_object"
    assert structured.invoke([HumanMessage("who?")]).name == "Bob"
    assert model.calls[0]["kwargs"]["response_format"] == {"type": "json_object"}


def test_with_structured_output_tool_calling_fallback_from_tools_capability() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "Person", "args": {"name": "Cy", "age": 28}}],
            )
        ],
        capabilities=frozenset({"tools"}),
    )
    structured = model.with_structured_output(Person)
    assert structured.method == "tool_calling"

    person = structured.invoke([HumanMessage("who?")])
    assert person.name == "Cy"

    kwargs = model.calls[0]["kwargs"]
    assert kwargs["tools"][0]["function"]["name"] == "Person"
    assert kwargs["tool_choice"] == {"type": "function", "function": {"name": "Person"}}


def test_with_structured_output_explicit_method_overrides_profile() -> None:
    model = FakeChatModel([AIMessage(content='{"name": "D", "age": 1}')])
    structured = model.with_structured_output(Person, method="json_object")
    assert structured.method == "json_object"
    assert structured.invoke([HumanMessage("x")]).name == "D"


def test_with_structured_output_without_capability_raises() -> None:
    model = FakeChatModel([])
    with pytest.raises(ValueError, match="does not declare structured output capability"):
        model.with_structured_output(Person)


def test_with_structured_output_unknown_method_raises() -> None:
    model = FakeChatModel([])
    with pytest.raises(ValueError, match="unknown structured output method"):
        model.with_structured_output(Person, method="bogus")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Structured output — validation and error type (Q70)
# ---------------------------------------------------------------------------


def test_structured_output_invalid_json_raises_structured_error() -> None:
    model = FakeChatModel(
        [AIMessage(content="not json")],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    structured = model.with_structured_output(Person)
    with pytest.raises(StructuredOutputError) as info:
        structured.invoke([HumanMessage("x")])
    error = info.value
    assert isinstance(error, ModelError)
    assert error.raw_output == "not json"
    assert error.validation_error is not None
    assert error.schema is not None


def test_structured_output_validation_failure_raises_structured_error() -> None:
    model = FakeChatModel(
        [AIMessage(content='{"name": "NoAge"}')],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    structured = model.with_structured_output(Person)
    with pytest.raises(StructuredOutputError, match="failed schema validation") as info:
        structured.invoke([HumanMessage("x")])
    assert info.value.raw_output == {"name": "NoAge"}
    assert info.value.validation_error is not None


def test_structured_output_tool_calling_missing_call_raises() -> None:
    model = FakeChatModel(
        [AIMessage(content="plain answer")],
        capabilities=frozenset({"tools"}),
    )
    structured = model.with_structured_output(Person)
    with pytest.raises(StructuredOutputError, match="did not call the structured output tool"):
        structured.invoke([HumanMessage("x")])


def test_structured_output_result_exposes_raw_message() -> None:
    model = FakeChatModel(
        [AIMessage(content='{"name": "Z", "age": 5}')],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    structured = model.with_structured_output(Person)
    result = structured.invoke_result([HumanMessage("x")])
    assert result.parsed.name == "Z"
    assert isinstance(result.message, AIMessage)


# ---------------------------------------------------------------------------
# Structured output — retries + hook (Q70)
# ---------------------------------------------------------------------------


def test_structured_output_retries_on_validation_failure() -> None:
    model = FakeChatModel(
        [AIMessage(content="oops"), AIMessage(content='{"name": "Eve", "age": 30}')],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    structured = model.with_structured_output(Person, max_retries=1)
    person = structured.invoke([HumanMessage("who?")])
    assert person.name == "Eve"
    assert len(model.calls) == 2
    retry_messages = model.calls[1]["messages"]
    assert "did not match the required schema" in retry_messages[-1].text


def test_structured_output_retries_exhausted_raises() -> None:
    model = FakeChatModel(
        [AIMessage(content="bad-1"), AIMessage(content="bad-2")],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    structured = model.with_structured_output(Person, max_retries=1)
    with pytest.raises(StructuredOutputError):
        structured.invoke([HumanMessage("x")])
    assert len(model.calls) == 2


def test_structured_output_retry_hook_can_veto() -> None:
    seen: list[tuple[int, str]] = []

    def hook(error: StructuredOutputError, attempt: int) -> bool:
        seen.append((attempt, type(error).__name__))
        return False

    model = FakeChatModel(
        [AIMessage(content="bad"), AIMessage(content='{"name": "F", "age": 2}')],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    structured = model.with_structured_output(Person, max_retries=3, retry_hook=hook)
    with pytest.raises(StructuredOutputError):
        structured.invoke([HumanMessage("x")])
    assert seen == [(1, "StructuredOutputError")]
    assert len(model.calls) == 1


# ---------------------------------------------------------------------------
# Structured output — async + alternative schema inputs
# ---------------------------------------------------------------------------


def test_structured_output_ainvoke() -> None:
    model = FakeChatModel(
        [AIMessage(content='{"name": "G", "age": 9}')],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    structured = model.with_structured_output(Person)

    async def run() -> Any:
        return await structured.ainvoke([HumanMessage("x")])

    assert anyio.run(run).name == "G"


def test_structured_output_typeddict_schema() -> None:
    model = FakeChatModel(
        [AIMessage(content='{"answer": "42"}')],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    result = model.with_structured_output(AnswerTD).invoke([HumanMessage("q")])
    assert result == {"answer": "42"}


def test_structured_output_json_schema_dict_schema() -> None:
    schema = {
        "title": "Answer",
        "type": "object",
        "properties": {"answer": {"type": "string"}},
        "required": ["answer"],
    }
    model = FakeChatModel(
        [AIMessage(content='{"answer": "42"}')],
        capabilities=frozenset({"structured_output:json_schema"}),
    )
    structured = model.with_structured_output(schema)
    assert structured.method == "json_schema"
    assert structured.invoke([HumanMessage("q")]) == {"answer": "42"}


def test_structured_output_native_prepends_schema_instruction() -> None:
    model = FakeChatModel(
        [AIMessage(content='{"answer": "42"}')],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    model.with_structured_output(AnswerTD).invoke([HumanMessage("q")])
    sent = model.calls[0]["messages"]
    assert isinstance(sent[0], SystemMessage)
    assert "valid JSON object" in sent[0].text
    assert "answer" in sent[0].text
    assert isinstance(sent[-1], HumanMessage)


def test_structured_output_tool_calling_has_no_schema_instruction() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "Person", "args": {"name": "A", "age": 1}}],
            )
        ],
        capabilities=frozenset({"tools"}),
    )
    model.with_structured_output(Person).invoke([HumanMessage("q")])
    sent = model.calls[0]["messages"]
    assert all(not isinstance(message, SystemMessage) for message in sent)


# ---------------------------------------------------------------------------
# Unified error family (Q69)
# ---------------------------------------------------------------------------


def test_model_error_family_preserves_context() -> None:
    error = ModelRateLimitError(
        "slow down",
        provider="p",
        model="m",
        status_code=429,
        body={"error": {"message": "slow"}},
        raw_response={"a": 1},
    )
    assert isinstance(error, ModelError)
    assert error.status_code == 429
    assert error.provider == "p"
    assert error.model == "m"
    assert error.body == {"error": {"message": "slow"}}
    assert error.raw_response == {"a": 1}

    for cls in (
        ModelAuthenticationError,
        ModelTimeoutError,
        ModelConnectionError,
        ModelContextLengthError,
        ModelContentRefusalError,
        ModelToolCallError,
        ModelServerError,
        ModelUnknownError,
    ):
        assert issubclass(cls, ModelError)
