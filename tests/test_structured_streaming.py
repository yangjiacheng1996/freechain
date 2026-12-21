"""M2 follow-up contract tests: streaming structured output (Q70).

Pins ``StructuredOutputModel.stream`` / ``astream``: partial JSON objects are
yielded as they become parseable, followed by the validated structured result
as the final item.  Covers both strategies (provider-native and tool_calling),
sync + async, the OpenAI-compatible adapter over mocked SSE, and error paths.
"""

from __future__ import annotations

import anyio
import httpx
import pytest
from pydantic import BaseModel

from freechain.chat_models import (
    FakeChatModel,
    ModelProfile,
    OpenAIChatModel,
    StructuredOutputError,
)
from freechain.chat_models.structured import _extract_partial_json
from freechain.messages import AIMessageChunk, HumanMessage


class Person(BaseModel):
    """A person record."""

    name: str
    age: int


# ---------------------------------------------------------------------------
# Partial JSON extraction helper
# ---------------------------------------------------------------------------


def test_extract_partial_json_handles_complete_and_truncated_payloads() -> None:
    assert _extract_partial_json('{"a": 1}') == {"a": 1}
    assert _extract_partial_json("") is None
    assert _extract_partial_json("no json here") is None
    assert _extract_partial_json('{"a": "b", "c": [1, 2') == {"a": "b", "c": [1, 2]}
    assert _extract_partial_json('{"a": 1, "b": ') == {"a": 1}
    assert _extract_partial_json('{"items": [{"x": 1}, {"x": 2') == {"items": [{"x": 1}, {"x": 2}]}
    # prose / code-fence prefix is skipped
    assert _extract_partial_json('Here: {"a": 1') == {"a": 1}
    assert _extract_partial_json('```json\n{"a": 1}\n```') == {"a": 1}
    # cut points inside a string literal are skipped
    assert _extract_partial_json('{"name": "Ad') == {}


# ---------------------------------------------------------------------------
# Provider-native streaming (json_object / json_schema)
# ---------------------------------------------------------------------------


def test_stream_native_yields_partials_then_validated_model() -> None:
    model = FakeChatModel(
        [
            [
                AIMessageChunk(content='{"name": "Ada", '),
                AIMessageChunk(content='"age": 36}'),
            ]
        ],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    structured = model.with_structured_output(Person)
    items = list(structured.stream([HumanMessage("who?")]))
    assert items == [
        {"name": "Ada"},
        {"name": "Ada", "age": 36},
        Person(name="Ada", age=36),
    ]
    assert model.calls[0]["kwargs"]["response_format"] == {"type": "json_object"}


def test_stream_adapter_sse_structured_output_json_schema() -> None:
    sse = (
        'data: {"id": "c1", "model": "m", "choices": [{"delta": '
        '{"content": "{\\"name\\": \\"Ada\\", "}, "finish_reason": null}]}\n'
        'data: {"id": "c1", "model": "m", "choices": [{"delta": '
        '{"content": "\\"age\\": 36}"}, "finish_reason": "stop"}]}\n'
        "data: [DONE]\n\n"
    )
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            content=sse.encode("utf-8"),
            headers={"content-type": "text/event-stream"},
        )

    profile = ModelProfile(
        provider="openai-compatible",
        model_name="m",
        supports_tools=True,
        supports_streaming=True,
        structured_output_methods=("json_schema", "json_object", "tool_calling"),
    )
    model = OpenAIChatModel(
        "m",
        base_url="https://api.example.test/v1",
        profile=profile,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    structured = model.with_structured_output(Person)
    assert structured.method == "json_schema"
    items = list(structured.stream([HumanMessage("who?")]))
    assert items == [
        {"name": "Ada"},
        {"name": "Ada", "age": 36},
        Person(name="Ada", age=36),
    ]
    import json as _json

    body = _json.loads(seen[0].content)
    assert body["stream"] is True
    assert body["response_format"]["type"] == "json_schema"


# ---------------------------------------------------------------------------
# Tool-calling streaming
# ---------------------------------------------------------------------------


def test_stream_tool_calling_yields_partials_then_validated_model() -> None:
    model = FakeChatModel(
        [
            [
                AIMessageChunk(
                    tool_call_chunks=[
                        {"index": 0, "id": "c1", "name": "Person", "args": '{"name": "Bob", '}
                    ]
                ),
                AIMessageChunk(tool_call_chunks=[{"index": 0, "args": '"age": 40}'}]),
            ]
        ],
        capabilities=frozenset({"tools"}),
    )
    structured = model.with_structured_output(Person)
    assert structured.method == "tool_calling"
    items = list(structured.stream([HumanMessage("who?")]))
    assert items == [
        {"name": "Bob"},
        {"name": "Bob", "age": 40},
        Person(name="Bob", age=40),
    ]
    kwargs = model.calls[0]["kwargs"]
    assert kwargs["tool_choice"] == {"type": "function", "function": {"name": "Person"}}


# ---------------------------------------------------------------------------
# Async streaming
# ---------------------------------------------------------------------------


def test_astream_native_yields_partials_and_final_model() -> None:
    model = FakeChatModel(
        [
            [
                AIMessageChunk(content='{"name": "Ada", '),
                AIMessageChunk(content='"age": 36}'),
            ]
        ],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    structured = model.with_structured_output(Person)

    async def run() -> list[object]:
        return [item async for item in structured.astream([HumanMessage("who?")])]

    assert anyio.run(run) == [
        {"name": "Ada"},
        {"name": "Ada", "age": 36},
        Person(name="Ada", age=36),
    ]


def test_astream_tool_calling_yields_partials_and_final_model() -> None:
    model = FakeChatModel(
        [
            [
                AIMessageChunk(
                    tool_call_chunks=[
                        {"index": 0, "id": "c1", "name": "Person", "args": '{"name": "Bob", '}
                    ]
                ),
                AIMessageChunk(tool_call_chunks=[{"index": 0, "args": '"age": 40}'}]),
            ]
        ],
        capabilities=frozenset({"tools"}),
    )
    structured = model.with_structured_output(Person)

    async def run() -> list[object]:
        return [item async for item in structured.astream([HumanMessage("who?")])]

    assert anyio.run(run) == [
        {"name": "Bob"},
        {"name": "Bob", "age": 40},
        Person(name="Bob", age=40),
    ]


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


def test_stream_native_invalid_json_raises_structured_error() -> None:
    model = FakeChatModel(
        [[AIMessageChunk(content='{"name": '), AIMessageChunk(content="oops")]],
        capabilities=frozenset({"structured_output:json_object"}),
    )
    structured = model.with_structured_output(Person)
    with pytest.raises(StructuredOutputError):
        list(structured.stream([HumanMessage("who?")]))


def test_stream_tool_calling_missing_tool_call_raises() -> None:
    model = FakeChatModel(
        [[AIMessageChunk(content="plain text, no tool call")]],
        capabilities=frozenset({"tools"}),
    )
    structured = model.with_structured_output(Person)
    with pytest.raises(StructuredOutputError, match="did not call the structured output tool"):
        list(structured.stream([HumanMessage("who?")]))
