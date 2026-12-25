"""Tests for AskUserQuestionMiddleware (agent-initiated structured questions)."""

from __future__ import annotations

import json
from typing import Any

import anyio
import pytest
from freegraph.persistence import MemorySaver

from freechain.agents import create_agent
from freechain.agents.middleware import (
    AskUserQuestionMiddleware,
    make_interaction_response,
    resume_with_interaction,
    validate_interaction_request,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.tools import tool


@tool
async def async_noop() -> str:
    """Async no-op tool (forces the async agent graph path)."""
    return "ok"


QUESTIONS = [
    {
        "id": "color",
        "label": "Pick a color",
        "type": "single_select",
        "options": [{"value": "red", "label": "Red"}, {"value": "blue", "label": "Blue"}],
    },
    {
        "id": "tags",
        "label": "Pick tags",
        "type": "multi_select",
        "options": [{"value": "a", "label": "A"}, {"value": "b", "label": "B"}],
        "allow_custom": True,
    },
    {"id": "note", "label": "Add a note", "type": "text", "required": False},
    {"id": "confirm", "label": "Confirm?", "type": "boolean"},
]


def _cfg(thread_id: str = "ask") -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _ask_model(questions: list[Any], tool_id: str = "q1") -> FakeChatModel:
    return FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": tool_id, "name": "ask_user_question", "args": {"questions": questions}}
                ],
            ),
            AIMessage(content="done"),
        ]
    )


def _content_json(message: ToolMessage) -> Any:
    assert isinstance(message.content, str)
    return json.loads(message.content)


def _ask_agent(model: FakeChatModel, extra_tools: list[Any] | None = None) -> Any:
    return create_agent(
        model,
        list(extra_tools or []),
        middleware=[AskUserQuestionMiddleware()],
        checkpointer=MemorySaver(),
    )


def test_tool_registration_and_config() -> None:
    mw = AskUserQuestionMiddleware()
    assert [tool.name for tool in mw.tools] == ["ask_user_question"]
    assert mw.requires_checkpointer is True
    assert mw.per_call_tools is True
    schema = mw.tools[0].args_schema
    assert schema is not None
    named = AskUserQuestionMiddleware("question")
    assert [tool.name for tool in named.tools] == ["question"]
    with pytest.raises(ValueError, match="tool_name"):
        AskUserQuestionMiddleware("")


def test_requires_checkpointer() -> None:
    with pytest.raises(ValueError, match="checkpointer"):
        create_agent(FakeChatModel([]), [], middleware=[AskUserQuestionMiddleware()])


def test_ask_user_question_pauses_and_returns_structured_answers() -> None:
    agent = _ask_agent(_ask_model(QUESTIONS))
    cfg = _cfg("ask-main")
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    state = agent.get_state(cfg)
    assert len(state.interrupts) == 1
    payload = state.interrupts[0].value
    validate_interaction_request(payload)
    assert payload["kind"] == "question"
    assert payload["title"] == "Agent question"
    assert [q["id"] for q in payload["questions"]] == ["color", "tags", "note", "confirm"]
    assert payload["metadata"]["question_count"] == 4
    assert payload["metadata"]["tool_call_id"] == "q1"
    answers = {"color": "blue", "tags": ["a", "custom-tag"], "confirm": True}
    response = make_interaction_response(payload, answers=answers)
    result = agent.invoke(resume_with_interaction(response), config=cfg)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert _content_json(tool_message) == {"answers": answers}
    assert result["messages"][-1].content == "done"


def test_ask_user_question_cancelled() -> None:
    agent = _ask_agent(_ask_model([{"id": "x", "label": "X?", "type": "text"}]))
    cfg = _cfg("ask-cancel")
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    response = make_interaction_response(payload, cancelled=True)
    result = agent.invoke(resume_with_interaction(response), config=cfg)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert _content_json(tool_message) == {"cancelled": True}
    assert result["messages"][-1].content == "done"


def test_ask_user_question_invalid_resume_raises() -> None:
    agent = _ask_agent(_ask_model(QUESTIONS))
    cfg = _cfg("ask-invalid")
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    bad = {
        "version": 1,
        "id": payload["id"],
        "cancelled": False,
        "answers": {"color": "green", "tags": ["a"], "confirm": True},
    }
    with pytest.raises(ValueError, match="invalid"):
        agent.invoke(resume_with_interaction(bad), config=cfg)


def test_two_asks_in_one_batch_run_sequentially() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "q1",
                        "name": "ask_user_question",
                        "args": {"questions": [{"id": "a", "label": "A?", "type": "text"}]},
                    },
                    {
                        "id": "q2",
                        "name": "ask_user_question",
                        "args": {"questions": [{"id": "b", "label": "B?", "type": "text"}]},
                    },
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _ask_agent(model)
    cfg = _cfg("ask-batch")
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    state = agent.get_state(cfg)
    assert len(state.interrupts) == 1  # only one pending interaction at a time
    payload1 = state.interrupts[0].value
    assert payload1["questions"][0]["id"] == "a"
    agent.invoke(
        resume_with_interaction(make_interaction_response(payload1, answers={"a": "x"})),
        config=cfg,
    )
    state2 = agent.get_state(cfg)
    assert len(state2.interrupts) == 1
    payload2 = state2.interrupts[0].value
    assert payload2["questions"][0]["id"] == "b"
    result = agent.invoke(
        resume_with_interaction(make_interaction_response(payload2, answers={"b": "y"})),
        config=cfg,
    )
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    contents = [_content_json(m) for m in tool_messages]
    assert {"answers": {"a": "x"}} in contents
    assert {"answers": {"b": "y"}} in contents
    assert result["messages"][-1].content == "done"


def test_invalid_or_duplicate_questions_become_error_tool_message() -> None:
    # empty questions list fails pydantic args validation -> error ToolMessage
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "q1", "name": "ask_user_question", "args": {"questions": []}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _ask_agent(model)
    cfg = _cfg("ask-bad-args")
    result = agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.status == "error"
    assert agent.get_state(cfg).interrupts == ()
    assert result["messages"][-1].content == "done"

    # duplicate question ids fail protocol validation -> ToolException -> error message
    duplicate = [
        {"id": "x", "label": "X?", "type": "text"},
        {"id": "x", "label": "X again?", "type": "text"},
    ]
    agent2 = _ask_agent(_ask_model(duplicate))
    cfg2 = _cfg("ask-duplicate")
    result2 = agent2.invoke({"messages": [HumanMessage("go")]}, config=cfg2)
    tool_message2 = next(m for m in result2["messages"] if isinstance(m, ToolMessage))
    assert tool_message2.status == "error"
    assert "duplicate" in tool_message2.content
    assert agent2.get_state(cfg2).interrupts == ()


def test_async_ask_user_question_interrupt_and_resume() -> None:
    async def run() -> Any:
        model = FakeChatModel(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "q1",
                            "name": "ask_user_question",
                            "args": {
                                "questions": [
                                    {
                                        "id": "x",
                                        "label": "X?",
                                        "type": "single_select",
                                        "options": [
                                            {"value": "yes", "label": "Yes"},
                                            {"value": "no", "label": "No"},
                                        ],
                                    }
                                ]
                            },
                        }
                    ],
                ),
                AIMessage(content="done"),
            ]
        )
        agent = _ask_agent(model, extra_tools=[async_noop])
        cfg = _cfg("ask-async")
        await agent.ainvoke({"messages": [HumanMessage("go")]}, config=cfg)
        state = await agent.aget_state(cfg)
        assert len(state.interrupts) == 1
        payload = state.interrupts[0].value
        response = make_interaction_response(payload, answers={"x": "yes"})
        return await agent.ainvoke(resume_with_interaction(response), config=cfg)

    result = anyio.run(run)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert _content_json(tool_message) == {"answers": {"x": "yes"}}
    assert result["messages"][-1].content == "done"
