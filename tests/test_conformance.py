"""M2 follow-up contract tests: provider adapter contract + conformance kit (Q64).

Pins ``CONTRACT_VERSION`` / ``AdapterDeclaration`` validation and the shared
``check_model_conformance`` behavioural suite.  Runs against the mocked
OpenAI-compatible adapter and ``FakeChatModel`` — fully offline.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterator, Sequence
from types import SimpleNamespace
from typing import Any, TypedDict

import httpx
import pytest

from freechain.chat_models import (
    CONTRACT_VERSION,
    AdapterDeclaration,
    BaseChatModel,
    ConformanceError,
    FakeChatModel,
    ModelProfile,
    OpenAIChatModel,
    check_adapter_declaration,
    check_model_conformance,
)
from freechain.messages import AIMessage, AIMessageChunk, BaseMessage, HumanMessage

# ---------------------------------------------------------------------------
# Declaration validation (Q64)
# ---------------------------------------------------------------------------


def test_declaration_valid_passes() -> None:
    check_adapter_declaration(AdapterDeclaration(name="openai-compatible"))
    check_adapter_declaration(
        AdapterDeclaration(
            name="sdk-adapter",
            external_sdk_requires={"anthropic": ">=0.40,<1"},
        ),
        freechain_version="0.0.9",
    )


def test_declaration_contract_version_mismatch_raises() -> None:
    with pytest.raises(ConformanceError, match="contract version"):
        check_adapter_declaration(
            AdapterDeclaration(name="x", contract_version="0"),
        )


def test_declaration_empty_name_raises() -> None:
    with pytest.raises(ConformanceError, match="name must not be empty"):
        check_adapter_declaration(AdapterDeclaration(name="   "))


@pytest.mark.parametrize("version", ["0.0.0", "0.1.0", "1.0.0"])
def test_declaration_freechain_version_out_of_range_raises(version: str) -> None:
    with pytest.raises(ConformanceError, match="requires freechain"):
        check_adapter_declaration(
            AdapterDeclaration(name="x"),
            freechain_version=version,
        )


@pytest.mark.parametrize("version", ["0.0.1", "0.0.5", "0.0.99"])
def test_declaration_freechain_version_in_range_passes(version: str) -> None:
    check_adapter_declaration(AdapterDeclaration(name="x"), freechain_version=version)


def test_declaration_invalid_specifier_raises() -> None:
    with pytest.raises(ConformanceError, match="unsupported version specifier"):
        check_adapter_declaration(
            AdapterDeclaration(name="x", freechain_requires="~=0.0.1"),
        )
    with pytest.raises(ConformanceError, match="empty version range"):
        check_adapter_declaration(
            AdapterDeclaration(name="x", freechain_requires=" "),
        )


def test_declaration_invalid_sdk_entry_raises() -> None:
    with pytest.raises(ConformanceError, match="external_sdk_requires"):
        check_adapter_declaration(
            AdapterDeclaration(name="x", external_sdk_requires={"anthropic": " "}),
        )


def test_contract_version_constant_exposed() -> None:
    assert CONTRACT_VERSION == "1"


# ---------------------------------------------------------------------------
# Model conformance — positive paths
# ---------------------------------------------------------------------------


def _fake_ok_model() -> FakeChatModel:
    # invoke + stream + ainvoke + astream consume 4 scripted responses
    return FakeChatModel([AIMessage(content="ok") for _ in range(4)])


def test_fake_model_passes_conformance_without_structured_capability() -> None:
    check_model_conformance(_fake_ok_model())


def test_fake_model_passes_conformance_with_structured_and_tools() -> None:
    model = FakeChatModel(
        [AIMessage(content="ok") for _ in range(4)],
        capabilities=frozenset({"streaming", "tools", "structured_output:json_object"}),
    )
    check_model_conformance(model)


def test_fake_model_passes_conformance_without_streaming() -> None:
    model = FakeChatModel(
        [AIMessage(content="ok") for _ in range(2)],
        capabilities=frozenset(),
    )
    check_model_conformance(model)


def _adapter_handler(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    if body.get("stream"):
        sse = (
            'data: {"id": "c1", "model": "m", "choices": [{"delta": {"content": "o"}, '
            '"finish_reason": null}]}\n'
            'data: {"id": "c1", "model": "m", "choices": [{"delta": {"content": "k"}, '
            '"finish_reason": "stop"}]}\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(
            200, content=sse.encode(), headers={"content-type": "text/event-stream"}
        )
    return httpx.Response(
        200,
        json={
            "id": "c1",
            "model": "m",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "ok"},
                    "finish_reason": "stop",
                }
            ],
        },
    )


def test_openai_adapter_declaration_and_passes_conformance() -> None:
    model = OpenAIChatModel(
        "m",
        api_key="sk-test",
        base_url="https://api.example.test/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(_adapter_handler)),
        async_http_client=httpx.AsyncClient(transport=httpx.MockTransport(_adapter_handler)),
    )
    declaration = model.adapter_declaration
    assert declaration is not None
    assert declaration.name == "openai-compatible"
    check_model_conformance(model)


# ---------------------------------------------------------------------------
# Model conformance — negative paths
# ---------------------------------------------------------------------------


def test_conformance_rejects_capability_profile_mismatch() -> None:
    model = FakeChatModel([AIMessage(content="ok")], capabilities=frozenset({"streaming"}))
    model.profile = ModelProfile(
        model_name=model.model_name,
        supports_tools=True,
        supports_streaming=True,
    )
    with pytest.raises(ConformanceError, match="capability tags"):
        check_model_conformance(model)


def test_conformance_rejects_bad_stream_chunks() -> None:
    class BadStreamModel(BaseChatModel):
        capabilities: frozenset[str] = frozenset({"streaming"})

        def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
            return AIMessage(content="ok")

        def _stream(
            self, messages: Sequence[BaseMessage], **kwargs: Any
        ) -> Iterator[AIMessageChunk]:
            yield "not-a-chunk"  # type: ignore[misc]

    with pytest.raises(ConformanceError, match="AIMessageChunk"):
        check_model_conformance(BadStreamModel())


def test_conformance_rejects_non_ai_invoke_result() -> None:
    class BadInvokeModel(BaseChatModel):
        capabilities: frozenset[str] = frozenset()

        def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
            return HumanMessage(content="oops")  # type: ignore[return-value]

    with pytest.raises(ConformanceError, match="invoke\\(\\) must return AIMessage"):
        check_model_conformance(BadInvokeModel(), exercise_async=False)


def test_conformance_rejects_bad_async_stream_chunks() -> None:
    class BadAsyncModel(BaseChatModel):
        capabilities: frozenset[str] = frozenset({"streaming"})

        def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
            return AIMessage(content="ok")

        def _stream(
            self, messages: Sequence[BaseMessage], **kwargs: Any
        ) -> Iterator[AIMessageChunk]:
            yield AIMessageChunk(content="ok")

        async def _astream(
            self, messages: Sequence[BaseMessage], **kwargs: Any
        ) -> AsyncIterator[AIMessageChunk]:
            yield "bad"  # type: ignore[misc]

    with pytest.raises(ConformanceError, match="astream\\(\\) must yield AIMessageChunk"):
        check_model_conformance(BadAsyncModel())


def test_conformance_rejects_invalid_declaration_on_model() -> None:
    model = _fake_ok_model()
    model.adapter_declaration = AdapterDeclaration(name="x", contract_version="0")
    with pytest.raises(ConformanceError, match="contract version"):
        check_model_conformance(model)


def test_conformance_rejects_structured_wiring_mismatch() -> None:
    class ClaimingModel(BaseChatModel):
        capabilities: frozenset[str] = frozenset({"structured_output:json_object"})

        def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
            return AIMessage(content="ok")

        def with_structured_output(self, schema: Any, **kwargs: Any) -> Any:
            raise ValueError("not implemented")

    with pytest.raises(ConformanceError, match="with_structured_output failed"):
        check_model_conformance(ClaimingModel(), exercise_async=False)


def test_conformance_rejects_undeclared_structured_method() -> None:
    class MismatchModel(BaseChatModel):
        capabilities: frozenset[str] = frozenset({"streaming", "structured_output:json_object"})

        def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
            return AIMessage(content="ok")

        def with_structured_output(self, schema: Any, **kwargs: Any) -> Any:
            return SimpleNamespace(method="tool_calling")

    with pytest.raises(ConformanceError, match="not declared in the profile"):
        check_model_conformance(MismatchModel(), exercise_async=False)


def test_conformance_checks_structured_output_returns_structured_model() -> None:
    class Probe(TypedDict):
        answer: str

    model = FakeChatModel(
        [AIMessage(content="ok") for _ in range(2)],
        capabilities=frozenset({"streaming", "structured_output:json_object"}),
    )
    structured = model.with_structured_output(Probe)
    assert structured.method == "json_object"
    check_model_conformance(model, exercise_async=False)
