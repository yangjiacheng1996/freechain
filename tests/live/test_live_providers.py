"""Live smoke tests against real OpenAI-compatible providers (Q64 / Q91).

**Opt-in**: every test skips unless the provider API key is exported in the
environment.  Credentials are read from the environment only for this test
process and are never written anywhere.  Core CI runs without these variables
(real network / real API keys are forbidden there — Q91), so this suite only
runs when explicitly enabled by a developer or an adapter-side job.

Environment variables::

    FREECHAIN_LIVE_DEEPSEEK_API_KEY   (required for deepseek tests)
    FREECHAIN_LIVE_DEEPSEEK_MODEL     (optional, default: deepseek-flash)
    FREECHAIN_LIVE_MINIMAX_API_KEY    (required for minimax tests)
    FREECHAIN_LIVE_MINIMAX_MODEL      (optional, default: MiniMax-M4)

Run::

    FREECHAIN_LIVE_DEEPSEEK_API_KEY=... FREECHAIN_LIVE_MINIMAX_API_KEY=... \\
        uv run pytest tests/live -v
"""

from __future__ import annotations

import os
from typing import TypedDict

import anyio
import pytest
from pydantic import BaseModel

from freechain.agents import DefaultGoalReviewer, ModelGoalReviewer, create_agent
from freechain.chat_models import (
    ModelAuthenticationError,
    ModelProfile,
    OpenAIChatModel,
    init_chat_model,
)
from freechain.messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    ToolMessage,
    aggregate_message_chunks,
)
from freechain.tools import tool

_LIVE_TIMEOUT = 180.0

_PROVIDERS: dict[str, tuple[str, str, str]] = {
    "deepseek": (
        "FREECHAIN_LIVE_DEEPSEEK_API_KEY",
        "FREECHAIN_LIVE_DEEPSEEK_MODEL",
        "deepseek-flash",
    ),
    "minimax": (
        "FREECHAIN_LIVE_MINIMAX_API_KEY",
        "FREECHAIN_LIVE_MINIMAX_MODEL",
        "MiniMax-M4",
    ),
}

pytestmark = pytest.mark.parametrize("provider", ["deepseek", "minimax"])


def _api_key(provider: str) -> str:
    key_env, _model_env, _default_model = _PROVIDERS[provider]
    api_key = os.environ.get(key_env)
    if not api_key:
        pytest.skip(f"{key_env} is not set; live provider test skipped")
    return api_key


def _model_name(provider: str) -> str:
    _key_env, model_env, default_model = _PROVIDERS[provider]
    return os.environ.get(model_env) or default_model


def _live_model(provider: str) -> OpenAIChatModel:
    model = init_chat_model(
        f"{provider}:{_model_name(provider)}",
        api_key=_api_key(provider),
        timeout=_LIVE_TIMEOUT,
    )
    assert isinstance(model, OpenAIChatModel)
    return model


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


@tool
def get_weather(city: str) -> str:
    """Get the current weather for a city."""
    return f"{city} is sunny and 22°C"


class Answer(BaseModel):
    """The answer to a question."""

    answer: str


class SumResult(BaseModel):
    """The result of an arithmetic computation."""

    result: int


class AnswerTD(TypedDict):
    answer: str


# ---------------------------------------------------------------------------
# Model contract: invoke / stream / async
# ---------------------------------------------------------------------------


def test_live_invoke_returns_message_with_metadata(provider: str) -> None:
    model = _live_model(provider)
    response = model.invoke([HumanMessage("Reply with the single word: pong. No other text.")])
    assert isinstance(response, AIMessage)
    assert "pong" in response.text.lower()
    assert response.response_metadata.get("raw")
    assert response.response_metadata.get("finish_reason")
    assert response.usage_metadata is not None
    assert isinstance(response.usage_metadata.get("total_tokens"), int)
    assert response.usage_metadata["total_tokens"] > 0


def test_live_stream_yields_chunks_and_aggregates(provider: str) -> None:
    model = _live_model(provider)
    chunks = list(model.stream([HumanMessage("Reply with the single word: pong. No other text.")]))
    assert chunks
    assert all(isinstance(chunk, AIMessageChunk) for chunk in chunks)
    assert "pong" in aggregate_message_chunks(chunks).text.lower()


def test_live_async_invoke_and_stream(provider: str) -> None:
    model = _live_model(provider)

    async def run() -> tuple[AIMessage, list[AIMessageChunk]]:
        response = await model.ainvoke([HumanMessage("Reply with the single word: pong.")])
        chunks = [
            chunk
            async for chunk in model.astream([HumanMessage("Reply with the single word: pong.")])
        ]
        return response, chunks

    response, chunks = anyio.run(run)
    assert "pong" in response.text.lower()
    assert chunks
    assert "pong" in aggregate_message_chunks(chunks).text.lower()


# ---------------------------------------------------------------------------
# Tool calling
# ---------------------------------------------------------------------------


def test_live_tool_calling(provider: str) -> None:
    model = _live_model(provider)
    bound = model.bind_tools([get_weather])
    response = bound.invoke(
        [HumanMessage("Use the get_weather tool for Beijing. Do not answer from memory.")]
    )
    assert response.tool_calls
    call = response.tool_calls[0]
    assert call["name"] == "get_weather"
    assert isinstance(call["args"], dict)
    assert "city" in call["args"]

    forced = bound.invoke(
        [HumanMessage("Weather in Beijing?")],
        tool_choice={"type": "function", "function": {"name": "get_weather"}},
    )
    assert forced.tool_calls
    assert forced.tool_calls[0]["name"] == "get_weather"


# ---------------------------------------------------------------------------
# Structured output (Q70)
# ---------------------------------------------------------------------------


def test_live_structured_output_auto(provider: str) -> None:
    model = _live_model(provider)
    structured = model.with_structured_output(Answer)
    assert structured.method in model.model_profile.structured_output_methods
    result = structured.invoke(
        [HumanMessage("What is 2 + 2? Put the result digits in the answer field.")]
    )
    assert isinstance(result, Answer)
    assert "4" in result.answer


def test_live_structured_output_json_object(provider: str) -> None:
    model = _live_model(provider)
    structured = model.with_structured_output(Answer, method="json_object")
    result = structured.invoke(
        [
            HumanMessage(
                'What is 2 + 2? Reply with a JSON object like {"answer": "..."} '
                "whose answer field contains the result digits."
            )
        ]
    )
    assert isinstance(result, Answer)
    assert "4" in result.answer


def test_live_structured_output_tool_calling(provider: str) -> None:
    model = _live_model(provider)
    structured = model.with_structured_output(Answer, method="tool_calling")
    assert structured.method == "tool_calling"
    result = structured.invoke(
        [HumanMessage("What is 2 + 2? Put the result digits in the answer field.")]
    )
    assert isinstance(result, Answer)
    assert "4" in result.answer


def test_live_structured_output_stream(provider: str) -> None:
    model = _live_model(provider)
    structured = model.with_structured_output(Answer)
    items = list(
        structured.stream(
            [HumanMessage("What is 2 + 2? Put the result digits in the answer field.")]
        )
    )
    assert items
    final = items[-1]
    assert isinstance(final, Answer)
    assert "4" in final.answer
    assert all(isinstance(item, dict | Answer) for item in items)


def test_live_typeddict_schema(provider: str) -> None:
    model = _live_model(provider)
    result = model.with_structured_output(AnswerTD).invoke(
        [HumanMessage("What is 2 + 2? Put the result digits in the answer field.")]
    )
    assert isinstance(result, dict)
    assert "4" in str(result["answer"])


# ---------------------------------------------------------------------------
# Agent loop, response_format, Goal reviewer (Q71-Q73 / Q75)
# ---------------------------------------------------------------------------


def test_live_agent_tool_loop(provider: str) -> None:
    model = _live_model(provider)
    agent = create_agent(model, [add], goal_reviewer=DefaultGoalReviewer())
    result = agent.invoke(
        {"messages": [HumanMessage("Use the add tool to compute 2 + 3, then tell me the result.")]}
    )
    messages = result["messages"]
    tool_messages = [m for m in messages if isinstance(m, ToolMessage)]
    assert tool_messages, "model should have called the add tool"
    assert "5" in tool_messages[0].text
    final = messages[-1]
    assert isinstance(final, AIMessage)
    assert "5" in final.text


def test_live_agent_response_format(provider: str) -> None:
    model = _live_model(provider)
    agent = create_agent(
        model,
        [add],
        response_format=SumResult,
        goal_reviewer=DefaultGoalReviewer(),
    )
    result = agent.invoke(
        {
            "messages": [
                HumanMessage(
                    "Use the add tool to compute 2 + 3, then return the structured result."
                )
            ]
        }
    )
    structured = result.get("structured_response")
    assert isinstance(structured, SumResult)
    assert structured.result == 5
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages and "5" in tool_messages[0].text


def test_live_agent_response_format_tool_calling_strategy(provider: str) -> None:
    model = _live_model(provider)
    model.profile = ModelProfile(
        provider=provider,
        model_name=model.model_name,
        supports_tools=True,
        supports_streaming=True,
        structured_output_methods=("tool_calling",),
    )
    agent = create_agent(
        model,
        [add],
        response_format=SumResult,
        goal_reviewer=DefaultGoalReviewer(),
    )
    result = agent.invoke(
        {
            "messages": [
                HumanMessage(
                    "Use the add tool to compute 2 + 3, then return the structured result."
                )
            ]
        }
    )
    structured = result.get("structured_response")
    assert isinstance(structured, SumResult)
    assert structured.result == 5


def test_live_model_goal_reviewer(provider: str) -> None:
    model = _live_model(provider)
    reviewer = ModelGoalReviewer(model)
    done = reviewer.review(
        [HumanMessage("Say the word done."), AIMessage("done")],
        "The user asked the assistant to say the word done; the assistant replied 'done'.",
    )
    assert done.status == "done"
    pending = reviewer.review(
        [
            HumanMessage("Write a three-paragraph essay about rivers."),
            AIMessage("Rivers are nice."),
        ],
        "Write a three-paragraph essay about rivers.",
    )
    assert pending.status == "continue"


# ---------------------------------------------------------------------------
# Runtime config + error mapping
# ---------------------------------------------------------------------------


def test_live_configurable_model_temperature_override(provider: str) -> None:
    model = init_chat_model(
        f"{provider}:{_model_name(provider)}",
        api_key=_api_key(provider),
        timeout=_LIVE_TIMEOUT,
        configurable_fields=["temperature"],
    )
    response = model.invoke(
        [HumanMessage("Reply with the single word: pong.")],
        config={"configurable": {"temperature": 0}},
    )
    assert "pong" in response.text.lower()


def test_live_error_mapping_bad_key(provider: str) -> None:
    _api_key(provider)  # skip when the live provider is not enabled
    bad = init_chat_model(
        f"{provider}:{_model_name(provider)}",
        api_key="sk-invalid-key-123",
        timeout=60.0,
    )
    with pytest.raises(ModelAuthenticationError) as info:
        bad.invoke([HumanMessage("hi")])
    assert info.value.status_code in (401, 403)
