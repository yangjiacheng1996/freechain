"""Tests for the generic user-interaction protocol (shared interaction module)."""

from __future__ import annotations

from typing import Any, TypedDict

import anyio
import pytest
from freegraph.contracts import Command
from freegraph.graph import END, START, StateGraph
from freegraph.persistence import MemorySaver

from freechain.agents.middleware import (
    INTERACTION_PROTOCOL_VERSION,
    InteractionValidationError,
    answer_values,
    make_interaction_request,
    make_interaction_response,
    request_interaction,
    resume_with_interaction,
    validate_interaction_request,
    validate_interaction_response,
)

QUESTIONS = [
    {
        "id": "color",
        "label": "Pick a color",
        "type": "single_select",
        "options": [
            {"value": "red", "label": "Red", "description": "warm"},
            {"value": "blue", "label": "Blue"},
        ],
    },
    {
        "id": "tags",
        "label": "Pick tags",
        "type": "multi_select",
        "options": [{"value": "a", "label": "A"}, {"value": "b", "label": "B"}],
        "allow_custom": True,
    },
    {"id": "note", "label": "Add a note", "type": "text", "required": False, "default": "n/a"},
    {"id": "confirm", "label": "Confirm?", "type": "boolean"},
]


def _request(**overrides: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "kind": "question",
        "questions": QUESTIONS,
        "title": "Form",
        "metadata": {"source": "test"},
    }
    kwargs.update(overrides)
    return make_interaction_request(**kwargs)


def test_request_builder_and_validation() -> None:
    request = _request()
    assert request["version"] == INTERACTION_PROTOCOL_VERSION
    assert request["kind"] == "question"
    assert request["id"].startswith("int-")
    # deterministic id: rebuilding the same request yields the same id
    assert _request()["id"] == request["id"]
    validate_interaction_request(request)
    assert _request(interaction_id="fixed")["id"] == "fixed"
    assert _request(kind="tool_approval")["kind"] == "tool_approval"

    bad_versions = dict(request, version=99)
    with pytest.raises(InteractionValidationError, match="version"):
        validate_interaction_request(bad_versions)
    with pytest.raises(InteractionValidationError, match="kind"):
        validate_interaction_request(dict(request, kind="bogus"))
    with pytest.raises(InteractionValidationError, match="'id'"):
        validate_interaction_request(dict(request, id=""))
    with pytest.raises(InteractionValidationError, match="title"):
        validate_interaction_request(dict(request, title=""))
    with pytest.raises(InteractionValidationError, match="questions"):
        validate_interaction_request(dict(request, questions=[]))
    with pytest.raises(InteractionValidationError, match="metadata"):
        validate_interaction_request(dict(request, metadata="nope"))
    dup = [
        {"id": "x", "label": "X", "type": "text"},
        {"id": "x", "label": "Y", "type": "text"},
    ]
    with pytest.raises(InteractionValidationError, match="duplicate"):
        make_interaction_request(kind="question", questions=dup, title="T")
    with pytest.raises(InteractionValidationError, match="unsupported type"):
        make_interaction_request(
            kind="question", questions=[{"id": "q", "label": "Q", "type": "slider"}], title="T"
        )
    with pytest.raises(InteractionValidationError, match="at least one option"):
        make_interaction_request(
            kind="question",
            questions=[{"id": "q", "label": "Q", "type": "single_select", "options": []}],
            title="T",
        )
    with pytest.raises(InteractionValidationError, match="take no options"):
        make_interaction_request(
            kind="question",
            questions=[
                {
                    "id": "q",
                    "label": "Q",
                    "type": "text",
                    "options": [{"value": "a", "label": "A"}],
                }
            ],
            title="T",
        )
    with pytest.raises(InteractionValidationError, match="duplicate option"):
        make_interaction_request(
            kind="question",
            questions=[
                {
                    "id": "q",
                    "label": "Q",
                    "type": "single_select",
                    "options": [{"value": "a", "label": "A"}, {"value": "a", "label": "B"}],
                }
            ],
            title="T",
        )


def test_response_validation_all_question_types() -> None:
    request = _request()
    answers = {"color": "blue", "tags": ["a", "custom-tag"], "confirm": True}
    response = make_interaction_response(request, answers=answers)
    validate_interaction_response(request, response)
    assert response == {
        "version": INTERACTION_PROTOCOL_VERSION,
        "id": request["id"],
        "cancelled": False,
        "answers": answers,
    }
    # optional question omitted is valid; answer_values fills its default
    assert answer_values(request, response)["note"] == "n/a"
    assert answer_values(request, response)["color"] == "blue"
    # default used only for absent optional fields
    assert answer_values(request, make_interaction_response(request, answers=answers))["note"] == (
        "n/a"
    )


def test_response_validation_errors() -> None:
    request = _request()
    cases: list[tuple[dict[str, Any], str]] = [
        ({"color": "red", "tags": ["a"], "confirm": True, "note": "ok", "extra": 1}, "unknown"),
        ({"tags": ["a"], "confirm": True}, "missing required answer 'color'"),
        ({"color": "green", "tags": ["a"], "confirm": True}, "invalid"),
        ({"color": "red", "tags": ["a"], "confirm": "yes"}, "invalid"),
        ({"color": "red", "tags": ["a", "a"], "confirm": True}, "invalid"),
        ({"color": "", "tags": ["a"], "confirm": True}, "invalid"),
    ]
    for answers, match in cases:
        with pytest.raises(InteractionValidationError, match=match):
            make_interaction_response(request, answers=answers)
    required_text = make_interaction_request(
        kind="question",
        questions=[{"id": "q", "label": "Q", "type": "text"}],
        title="T",
    )
    with pytest.raises(InteractionValidationError, match="must not be empty"):
        make_interaction_response(required_text, answers={"q": ""})
    with pytest.raises(InteractionValidationError, match="version"):
        validate_interaction_response(
            request, {"version": 9, "id": request["id"], "cancelled": False, "answers": {}}
        )
    with pytest.raises(InteractionValidationError, match="does not match"):
        validate_interaction_response(
            request,
            {"version": 1, "id": "other", "cancelled": False, "answers": {}},
        )
    with pytest.raises(InteractionValidationError, match="must be a mapping"):
        validate_interaction_response(request, ["not", "a", "mapping"])
    with pytest.raises(InteractionValidationError, match="'cancelled'"):
        validate_interaction_response(
            request,
            {"version": 1, "id": request["id"], "cancelled": "yes", "answers": {}},
        )


def test_cancelled_response() -> None:
    request = _request()
    response = make_interaction_response(request, cancelled=True)
    assert response["cancelled"] is True
    assert answer_values(request, response) == {}
    # malformed response without answers when cancelled is fine
    validate_interaction_response(
        request,
        {"version": 1, "id": request["id"], "cancelled": True},
    )


class _State(TypedDict, total=False):
    answer: dict[str, Any]


def _sync_agent() -> Any:
    def ask(state: dict[str, Any]) -> dict[str, Any]:
        request = make_interaction_request(
            kind="question",
            questions=[
                {
                    "id": "color",
                    "label": "Pick a color",
                    "type": "single_select",
                    "options": [
                        {"value": "red", "label": "Red"},
                        {"value": "blue", "label": "Blue"},
                    ],
                }
            ],
            title="Color",
        )
        return {"answer": request_interaction(request)}

    builder = StateGraph(_State)
    builder.add_node("ask", ask)
    builder.add_edge(START, "ask")
    builder.add_edge("ask", END)
    return builder.compile(checkpointer=MemorySaver())


def test_request_interaction_pause_and_resume_sync() -> None:
    graph = _sync_agent()
    cfg = {"configurable": {"thread_id": "t1"}}
    graph.invoke({}, config=cfg)
    state = graph.get_state(cfg)
    assert len(state.interrupts) == 1
    payload = state.interrupts[0].value
    validate_interaction_request(payload)
    assert payload["kind"] == "question"
    response = make_interaction_response(payload, answers={"color": "blue"})
    result = graph.invoke(resume_with_interaction(response), config=cfg)
    assert result["answer"]["answers"] == {"color": "blue"}
    assert result["answer"]["id"] == payload["id"]


def test_request_interaction_invalid_resume_raises() -> None:
    graph = _sync_agent()
    cfg = {"configurable": {"thread_id": "t2"}}
    graph.invoke({}, config=cfg)
    state = graph.get_state(cfg)
    payload = state.interrupts[0].value
    bad = make_interaction_response(payload, answers={"color": "red"})
    bad["answers"] = {"color": "chartreuse"}
    with pytest.raises(InteractionValidationError, match="invalid"):
        graph.invoke(Command(resume=bad), config=cfg)


def test_request_interaction_pause_and_resume_async() -> None:
    async def run() -> Any:
        async def ask(state: dict[str, Any]) -> dict[str, Any]:
            request = make_interaction_request(
                kind="question",
                questions=[{"id": "note", "label": "Note", "type": "text"}],
                title="Note",
            )
            return {"answer": request_interaction(request)}

        builder = StateGraph(_State)
        builder.add_node("ask", ask)
        builder.add_edge(START, "ask")
        builder.add_edge("ask", END)
        graph = builder.compile(checkpointer=MemorySaver())
        cfg = {"configurable": {"thread_id": "a1"}}
        await graph.ainvoke({}, config=cfg)
        state = await graph.aget_state(cfg)
        assert state is not None
        assert len(state.interrupts) == 1
        payload = state.interrupts[0].value
        response = make_interaction_response(payload, answers={"note": "hello"})
        result = await graph.ainvoke(resume_with_interaction(response), config=cfg)
        return result["answer"]

    answer = anyio.run(run)
    assert answer["answers"] == {"note": "hello"}


def test_default_values_are_validated() -> None:
    request = make_interaction_request(
        kind="question",
        questions=[
            {
                "id": "color",
                "label": "C",
                "type": "single_select",
                "options": [{"value": "a", "label": "A"}, {"value": "b", "label": "B"}],
                "default": "a",
            },
            {
                "id": "tags",
                "label": "T",
                "type": "multi_select",
                "options": [{"value": "x", "label": "X"}],
                "allow_custom": True,
                "default": ["x", "custom"],
            },
            {"id": "note", "label": "N", "type": "text", "required": False, "default": ""},
            {"id": "flag", "label": "F?", "type": "boolean", "default": True},
        ],
        title="T",
    )
    assert request["questions"][0]["default"] == "a"
    assert request["questions"][1]["default"] == ["x", "custom"]
    # a None default is normalized away (no default recorded)
    none_default = make_interaction_request(
        kind="question",
        questions=[{"id": "n", "label": "N", "type": "text", "required": False, "default": None}],
        title="T",
    )
    assert "default" not in none_default["questions"][0]
    bad_defaults: list[dict[str, Any]] = [
        {
            "id": "q",
            "label": "Q",
            "type": "single_select",
            "options": [{"value": "a", "label": "A"}],
            "default": "z",
        },
        {
            "id": "q",
            "label": "Q",
            "type": "multi_select",
            "options": [{"value": "a", "label": "A"}],
            "default": ["a", "a"],
        },
        {"id": "q", "label": "Q", "type": "text", "default": ""},
        {"id": "q", "label": "Q", "type": "boolean", "default": "yes"},
    ]
    for question in bad_defaults:
        with pytest.raises(InteractionValidationError, match="default"):
            make_interaction_request(kind="question", questions=[question], title="T")
