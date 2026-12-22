"""M2 slice-2 contract tests: zero-SDK OpenAI-compatible HTTP adapter.

All requests go through ``httpx.MockTransport`` — fully offline, no network.
Pins request payload shape (messages / tools / response_format / headers),
response + tool-call parsing, SSE streaming, async paths, the unified error
mapping (Q69) and structured output over the adapter (Q70).
"""

from __future__ import annotations

import json
from collections.abc import Callable

import anyio
import httpx
import pytest
from pydantic import BaseModel

from freechain.chat_models import (
    ModelAuthenticationError,
    ModelConnectionError,
    ModelContentRefusalError,
    ModelContextLengthError,
    ModelProfile,
    ModelRateLimitError,
    ModelServerError,
    ModelTimeoutError,
    ModelToolCallError,
    ModelUnknownError,
    OpenAIChatModel,
)
from freechain.messages import AIMessageChunk, HumanMessage, ToolMessage, aggregate_message_chunks
from freechain.tools import tool

BASE_URL = "https://api.example.test/v1"
Handler = Callable[[httpx.Request], httpx.Response]


def _model(
    handler: Handler,
    *,
    profile: ModelProfile | None = None,
) -> tuple[OpenAIChatModel, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    client = httpx.Client(transport=httpx.MockTransport(wrapped))
    model = OpenAIChatModel(
        "test-model",
        api_key="sk-test",
        base_url=BASE_URL,
        http_client=client,
        profile=profile,
    )
    return model, seen


def _completion(
    content: str | None,
    *,
    tool_calls: list[dict[str, object]] | None = None,
    extra_message: dict[str, object] | None = None,
) -> dict[str, object]:
    message: dict[str, object] = {"role": "assistant", "content": content}
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    if extra_message:
        message.update(extra_message)
    return {
        "id": "chatcmpl-1",
        "model": "test-model",
        "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 3, "completion_tokens": 5, "total_tokens": 8},
    }


def _json_handler(payload: dict[str, object]) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    return handler


# ---------------------------------------------------------------------------
# Request payload / response parsing
# ---------------------------------------------------------------------------


def test_invoke_sends_expected_payload_and_headers() -> None:
    model, seen = _model(_json_handler(_completion("hello")))
    message = model.invoke([HumanMessage("hi")])

    assert message.content == "hello"
    assert message.response_metadata["finish_reason"] == "stop"
    assert message.response_metadata["model"] == "test-model"
    assert message.response_metadata["raw"]["id"] == "chatcmpl-1"
    assert message.usage_metadata == {
        "input_tokens": 3,
        "output_tokens": 5,
        "total_tokens": 8,
    }

    request = seen[0]
    assert str(request.url) == f"{BASE_URL}/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-test"
    assert request.headers["content-type"] == "application/json"
    body = json.loads(request.content)
    assert body["model"] == "test-model"
    assert body["messages"] == [{"role": "user", "content": "hi"}]


def test_invoke_parses_tool_calls() -> None:
    completion = _completion(
        None,
        tool_calls=[
            {
                "id": "call_1",
                "type": "function",
                "function": {"name": "get_weather", "arguments": '{"city": "Beijing"}'},
            }
        ],
    )
    model, _ = _model(_json_handler(completion))
    message = model.invoke([HumanMessage("weather?")])
    assert message.content == ""
    assert message.tool_calls == [
        {
            "type": "tool_call",
            "id": "call_1",
            "name": "get_weather",
            "args": {"city": "Beijing"},
        }
    ]
    assert message.invalid_tool_calls == []


def test_invoke_parses_invalid_tool_call_arguments() -> None:
    completion = _completion(
        None,
        tool_calls=[
            {
                "id": "call_bad",
                "type": "function",
                "function": {"name": "get_weather", "arguments": "not json"},
            }
        ],
    )
    model, _ = _model(_json_handler(completion))
    message = model.invoke([HumanMessage("x")])
    assert message.tool_calls == []
    assert len(message.invalid_tool_calls) == 1
    invalid = message.invalid_tool_calls[0]
    assert invalid["id"] == "call_bad"
    assert invalid["name"] == "get_weather"
    assert invalid["args"] == "not json"
    assert "error" in invalid


def test_vendor_specific_fields_preserved_in_response_metadata() -> None:
    completion: dict[str, object] = {
        "id": "chatcmpl-2",
        "model": "test-model",
        "system_fingerprint": "fp_123",
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "ok",
                    "reasoning_content": "thought",
                    "refusal": None,
                },
                "finish_reason": "stop",
            }
        ],
    }
    model, _ = _model(_json_handler(completion))
    message = model.invoke([HumanMessage("x")])
    assert message.response_metadata["raw"]["system_fingerprint"] == "fp_123"


def test_bind_tools_forwards_tool_schemas() -> None:
    @tool
    def add(a: int, b: int) -> int:
        """Add two integers."""
        return a + b

    model, seen = _model(_json_handler(_completion("ok")))
    model.bind_tools([add]).invoke([HumanMessage("1+2")])
    body = json.loads(seen[0].content)
    assert body["tools"] == [add.tool_schema()]
    assert body["tools"][0]["function"]["name"] == "add"


def test_tool_message_converted_to_openai_format() -> None:
    model, seen = _model(_json_handler(_completion("done")))
    tool_msg = ToolMessage("42", tool_call_id="call_1")
    model.invoke([HumanMessage("q"), tool_msg])
    body = json.loads(seen[0].content)
    assert body["messages"][1] == {
        "role": "tool",
        "content": "42",
        "tool_call_id": "call_1",
    }


def test_custom_headers_and_organization() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_completion("ok"))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    model = OpenAIChatModel(
        "m",
        api_key="k",
        base_url=BASE_URL,
        headers={"X-Custom": "1"},
        organization="org-1",
        http_client=client,
    )
    model.invoke([HumanMessage("x")])
    assert seen[0].headers["x-custom"] == "1"
    assert seen[0].headers["openai-organization"] == "org-1"
    assert seen[0].headers["authorization"] == "Bearer k"


def test_construction_performs_no_io_and_validates_args() -> None:
    called: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        called.append(request)
        raise AssertionError("network used during construction")

    model = OpenAIChatModel(
        "m",
        api_key="k",
        base_url=BASE_URL,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert model.model_name == "m"
    assert called == []
    with pytest.raises(ValueError):
        OpenAIChatModel("")
    with pytest.raises(ValueError):
        OpenAIChatModel("m", api_key="   ")
    with pytest.raises(ValueError):
        OpenAIChatModel("m", base_url="")


def test_profile_defaults_and_capabilities() -> None:
    model = OpenAIChatModel("test-model", base_url=BASE_URL)
    profile = model.model_profile
    assert profile.provider == "openai-compatible"
    assert profile.model_name == "test-model"
    assert profile.supports_tools is True
    assert profile.supports_streaming is True
    assert profile.structured_output_methods == ("tool_calling",)
    assert "tools" in model.capabilities
    assert "streaming" in model.capabilities
    assert "structured_output:tool_calling" in model.capabilities


# ---------------------------------------------------------------------------
# Structured output over the adapter (Q70)
# ---------------------------------------------------------------------------


class Person(BaseModel):
    """A person record."""

    name: str
    age: int


def test_structured_output_native_json_schema_over_adapter() -> None:
    profile = ModelProfile(
        provider="openai-compatible",
        model_name="test-model",
        supports_tools=True,
        supports_streaming=True,
        structured_output_methods=("json_schema", "json_object", "tool_calling"),
    )
    model, seen = _model(_json_handler(_completion('{"name": "Ada", "age": 36}')), profile=profile)
    structured = model.with_structured_output(Person)
    assert structured.method == "json_schema"
    person = structured.invoke([HumanMessage("who?")])
    assert person.name == "Ada"
    assert person.age == 36
    body = json.loads(seen[0].content)
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["name"] == "Person"


def test_structured_output_tool_calling_over_adapter() -> None:
    completion = _completion(
        None,
        tool_calls=[
            {
                "id": "call_s",
                "type": "function",
                "function": {"name": "Person", "arguments": '{"name": "Cy", "age": 28}'},
            }
        ],
    )
    model, seen = _model(_json_handler(completion))
    structured = model.with_structured_output(Person)
    assert structured.method == "tool_calling"
    person = structured.invoke([HumanMessage("who?")])
    assert person.name == "Cy"
    body = json.loads(seen[0].content)
    assert body["tools"][0]["function"]["name"] == "Person"
    assert body["tool_choice"] == {"type": "function", "function": {"name": "Person"}}


# ---------------------------------------------------------------------------
# Streaming (SSE)
# ---------------------------------------------------------------------------

_SSE_CONTENT = (
    'data: {"id": "c1", "model": "test-model", "choices": '
    '[{"delta": {"content": "Hel"}, "finish_reason": null}]}\n'
    'data: {"id": "c1", "model": "test-model", "choices": '
    '[{"delta": {"content": "lo"}, "finish_reason": "stop"}]}\n'
    "data: [DONE]\n\n"
)

_SSE_TOOL_CALLS = (
    'data: {"id": "c1", "model": "test-model", "choices": [{"delta": {"tool_calls": '
    '[{"index": 0, "id": "call_1", "function": {"name": "add", "arguments": "{\\"a\\":"}}]}, '
    '"finish_reason": null}]}\n'
    'data: {"id": "c1", "model": "test-model", "choices": [{"delta": {"tool_calls": '
    '[{"index": 0, "function": {"arguments": "1}"}}]}, "finish_reason": "tool_calls"}]}\n'
    "data: [DONE]\n\n"
)


def _sse_handler(sse: str) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=sse.encode("utf-8"),
            headers={"content-type": "text/event-stream"},
        )

    return handler


def test_stream_yields_content_chunks_and_aggregates() -> None:
    model, seen = _model(_sse_handler(_SSE_CONTENT))
    chunks = list(model.stream([HumanMessage("hi")]))
    assert [c.content for c in chunks] == ["Hel", "lo"]
    assert all(isinstance(c, AIMessageChunk) for c in chunks)
    assert aggregate_message_chunks(chunks).content == "Hello"
    body = json.loads(seen[0].content)
    assert body["stream"] is True


def test_stream_aggregates_tool_call_chunks() -> None:
    model, _ = _model(_sse_handler(_SSE_TOOL_CALLS))
    chunks = list(model.stream([HumanMessage("1+1")]))
    message = aggregate_message_chunks(chunks)
    assert message.tool_calls == [
        {"type": "tool_call", "id": "call_1", "name": "add", "args": {"a": 1}}
    ]
    assert message.invalid_tool_calls == []


def test_async_invoke_and_stream() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if json.loads(request.content).get("stream"):
            return httpx.Response(
                200,
                content=_SSE_CONTENT.encode("utf-8"),
                headers={"content-type": "text/event-stream"},
            )
        return httpx.Response(200, json=_completion("async-ok"))

    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    model = OpenAIChatModel(
        "test-model",
        api_key="sk-test",
        base_url=BASE_URL,
        async_http_client=async_client,
    )

    async def run() -> tuple[str, list[str]]:
        message = await model.ainvoke([HumanMessage("hi")])
        chunks = [chunk.content async for chunk in model.astream([HumanMessage("hi")])]
        return str(message.content), [str(c) for c in chunks]

    assert anyio.run(run) == ("async-ok", ["Hel", "lo"])


# ---------------------------------------------------------------------------
# Error mapping (Q69)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (401, {"error": {"message": "invalid api key"}}, ModelAuthenticationError),
        (403, {"error": {"message": "forbidden"}}, ModelAuthenticationError),
        (429, {"error": {"message": "rate limited"}}, ModelRateLimitError),
        (500, {"error": {"message": "server down"}}, ModelServerError),
        (503, {"error": {"message": "unavailable"}}, ModelServerError),
        (
            400,
            {
                "error": {
                    "message": "maximum context length exceeded",
                    "code": "context_length_exceeded",
                }
            },
            ModelContextLengthError,
        ),
        (400, {"error": {"message": "content_filter triggered"}}, ModelContentRefusalError),
        (400, {"error": {"message": "invalid tool schema"}}, ModelToolCallError),
        (400, {"error": {"message": "bad request"}}, ModelUnknownError),
    ],
)
def test_error_mapping(status: int, body: dict[str, object], expected: type[Exception]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    model, _ = _model(handler)
    with pytest.raises(expected) as info:
        model.invoke([HumanMessage("x")])
    error = info.value
    assert getattr(error, "status_code", None) == status
    assert getattr(error, "provider", None) == "openai-compatible"
    assert getattr(error, "model", None) == "test-model"
    assert getattr(error, "body", None) == body


def test_timeout_error_preserves_cause() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    model, _ = _model(handler)
    with pytest.raises(ModelTimeoutError) as info:
        model.invoke([HumanMessage("x")])
    assert isinstance(info.value.__cause__, httpx.ReadTimeout)
    assert info.value.status_code is None


def test_connection_error_preserves_cause() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    model, _ = _model(handler)
    with pytest.raises(ModelConnectionError) as info:
        model.invoke([HumanMessage("x")])
    assert isinstance(info.value.__cause__, httpx.ConnectError)


def test_stream_error_status_mapped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    model, _ = _model(handler)
    with pytest.raises(ModelAuthenticationError):
        list(model.stream([HumanMessage("x")]))


# ---------------------------------------------------------------------------
# list_models / test_connection (Q68 explicit probe endpoints)
# ---------------------------------------------------------------------------


def test_list_models_returns_sorted_ids() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/models"
        assert request.headers["authorization"] == "Bearer sk-test"
        return httpx.Response(
            200, json={"data": [{"id": "b-model"}, {"id": "a-model"}, {"id": "c"}]}
        )

    model, seen = _model(handler)
    assert model.list_models() == ["a-model", "b-model", "c"]
    assert len(seen) == 1


def test_list_models_raises_auth_error_on_401() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    model, _ = _model(handler)
    with pytest.raises(ModelAuthenticationError):
        model.list_models()


def test_list_models_rejects_missing_data_list() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": []})

    model, _ = _model(handler)
    with pytest.raises(ModelUnknownError, match="no 'data' list"):
        model.list_models()


def test_test_connection_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"id": "m1"}, {"id": "m2"}]})

    model, _ = _model(handler)
    result = model.test_connection()
    assert result.ok is True
    assert result.model_count == 2
    assert result.error is None


def test_test_connection_failure_reports_error_without_raising() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    model, _ = _model(handler)
    result = model.test_connection()
    assert result.ok is False
    assert result.model_count is None
    assert isinstance(result.error, ModelAuthenticationError)
