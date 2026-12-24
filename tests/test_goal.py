"""M1 slice-4c contract tests for the mandatory Goal plugin (Q71-Q73).

Covers the idle-boundary review state machine (done / continue / blocked /
paused / wait), continuation-message injection, the ``max_rounds`` guardrail,
objective resolution, and the model-based reviewer.
"""

from __future__ import annotations

from freechain.agents import AgentMiddleware, create_agent
from freechain.agents.goal import (
    CONTINUATION_MARKER,
    DefaultGoalReviewer,
    GoalStatus,
    ModelGoalReviewer,
    Verdict,
    build_continuation_message,
    count_continuations,
    extract_objective,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import GOAL_REVIEW_MARKER, AIMessage, HumanMessage, SystemMessage


class ScriptedReviewer:
    """Returns a fixed sequence of verdicts (last one repeats)."""

    def __init__(self, verdicts: list[Verdict]) -> None:
        self.verdicts = verdicts
        self.calls = 0

    def review(self, messages: object, objective: str) -> Verdict:
        verdict = self.verdicts[min(self.calls, len(self.verdicts) - 1)]
        self.calls += 1
        return verdict


def test_default_reviewer_finishes_without_continuation() -> None:
    model = FakeChatModel([AIMessage(content="final answer")])
    agent = create_agent(model)
    result = agent.invoke({"messages": [HumanMessage("do thing")]})
    # user + final answer; no continuation injected
    assert len(result["messages"]) == 2
    assert count_continuations(result["messages"]) == 0
    assert result["messages"][-1].content == "final answer"


def test_default_reviewer_is_model_based_and_isolated_from_calls() -> None:
    """Q1=B: the default reviewer is ``ModelGoalReviewer`` — it makes a real
    review call, but ``FakeChatModel`` answers it from the review channel and
    keeps it out of ``model.calls`` so main-loop assertions stay clean.
    """
    model = FakeChatModel([AIMessage(content="final answer")])
    agent = create_agent(model)  # default goal_reviewer = ModelGoalReviewer(model)
    result = agent.invoke({"messages": [HumanMessage("do thing")]})
    assert len(model.review_calls) == 1  # the mandatory model review happened
    assert len(model.calls) == 1  # review is not counted as a main-loop call
    assert result["messages"][-1].content == "final answer"
    assert count_continuations(result["messages"]) == 0


def test_custom_reviewer_continue_then_done() -> None:
    reviewer = ScriptedReviewer(
        [
            Verdict(status="continue", reason="not done yet", next_step="keep going"),
            Verdict(status="done", reason="all done"),
        ]
    )
    model = FakeChatModel([AIMessage(content="partial"), AIMessage(content="finished")])
    agent = create_agent(model, goal_reviewer=reviewer)
    result = agent.invoke({"messages": [HumanMessage("task")]})

    assert count_continuations(result["messages"]) == 1
    assert reviewer.calls == 2
    contents = [m.content for m in result["messages"]]
    assert "partial" in contents
    assert "finished" in contents
    assert result["messages"][-1].content == "finished"


def test_continuation_message_carries_reason_and_next_step() -> None:
    reviewer = ScriptedReviewer(
        [
            Verdict(status="continue", reason="missing X", next_step="do X"),
            Verdict(status="done"),
        ]
    )
    model = FakeChatModel([AIMessage(content="a"), AIMessage(content="b")])
    agent = create_agent(model, goal_reviewer=reviewer)
    result = agent.invoke({"messages": [HumanMessage("task")]})

    continuations = [
        m
        for m in result["messages"]
        if getattr(m, "additional_kwargs", {}).get(CONTINUATION_MARKER)
    ]
    assert len(continuations) == 1
    text = continuations[0].text
    assert "missing X" in text
    assert "do X" in text


def test_max_rounds_guardrail_stops_infinite_continue() -> None:
    reviewer = ScriptedReviewer([Verdict(status="continue", reason="never satisfied")])
    model = FakeChatModel([AIMessage(content=f"step {i}") for i in range(10)])
    agent = create_agent(model, goal_reviewer=reviewer, max_rounds=2)
    result = agent.invoke({"messages": [HumanMessage("loop")]})
    # the guardrail caps continuations even though the reviewer always continues
    assert count_continuations(result["messages"]) == 2


def test_blocked_and_paused_verdicts_finish() -> None:
    statuses: list[GoalStatus] = ["blocked", "paused", "wait"]
    for status in statuses:
        reviewer = ScriptedReviewer([Verdict(status=status, reason="stop here")])
        model = FakeChatModel([AIMessage(content="halted")])
        agent = create_agent(model, goal_reviewer=reviewer)
        result = agent.invoke({"messages": [HumanMessage("task")]})
        # finishes without injecting a continuation
        assert count_continuations(result["messages"]) == 0
        assert result["messages"][-1].content == "halted"


def test_explicit_objective_is_used() -> None:
    captured: list[str] = []

    class CapturingReviewer:
        def review(self, messages: object, objective: str) -> Verdict:
            captured.append(objective)
            return Verdict(status="done")

    model = FakeChatModel([AIMessage(content="ok")])
    agent = create_agent(model, goal_reviewer=CapturingReviewer(), objective="custom goal")
    agent.invoke({"messages": [HumanMessage("ignored")]})
    assert captured == ["custom goal"]


def test_default_objective_is_first_human_message() -> None:
    captured: list[str] = []

    class CapturingReviewer:
        def review(self, messages: object, objective: str) -> Verdict:
            captured.append(objective)
            return Verdict(status="done")

    model = FakeChatModel([AIMessage(content="ok")])
    agent = create_agent(model, goal_reviewer=CapturingReviewer())
    agent.invoke({"messages": [HumanMessage("my real request"), AIMessage(content="hi")]})
    assert captured == ["my real request"]


def test_goal_loops_through_middleware_before_model() -> None:
    before_model_calls: list[int] = []

    class Recorder(AgentMiddleware):
        def before_model(self, state: object, runtime: object) -> dict[str, object] | None:
            before_model_calls.append(len(state["messages"]))  # type: ignore[index]
            return None

    reviewer = ScriptedReviewer(
        [Verdict(status="continue", reason="again"), Verdict(status="done")]
    )
    model = FakeChatModel([AIMessage(content="a"), AIMessage(content="b")])
    agent = create_agent(model, goal_reviewer=reviewer, middleware=[Recorder()])
    result = agent.invoke({"messages": [HumanMessage("task")]})

    # before_model runs once initially and once more after the continuation
    assert len(before_model_calls) == 2
    assert count_continuations(result["messages"]) == 1


def test_extract_objective_helper() -> None:
    messages = [AIMessage(content="hi"), HumanMessage("the goal"), HumanMessage("x")]
    assert extract_objective(messages) == "the goal"
    assert extract_objective([AIMessage(content="no human")]) == ""


def test_build_continuation_message_helper() -> None:
    msg = build_continuation_message(Verdict(status="continue", reason="because", next_step="then"))
    assert msg.additional_kwargs[CONTINUATION_MARKER] is True
    assert "because" in msg.text
    assert "then" in msg.text


def test_count_continuations_helper() -> None:
    msgs = [HumanMessage("a"), build_continuation_message(Verdict(status="continue"))]
    assert count_continuations(msgs) == 1
    assert count_continuations([HumanMessage("a")]) == 0


def test_model_goal_reviewer_continue() -> None:
    model = FakeChatModel(review_response=AIMessage(content="CONTINUE: more work needed"))
    reviewer = ModelGoalReviewer(model)
    verdict = reviewer.review([HumanMessage("task")], "objective")
    assert verdict.status == "continue"


def test_model_goal_reviewer_done() -> None:
    model = FakeChatModel(review_response=AIMessage(content="DONE: objective met"))
    reviewer = ModelGoalReviewer(model)
    verdict = reviewer.review([HumanMessage("task")], "objective")
    assert verdict.status == "done"


def test_model_goal_reviewer_prefix_aligns_with_system() -> None:
    """Review call shares the agent's leading system messages so vendor
    prefix KV caches hit (only the review suffix is prefilled fresh)."""
    model = FakeChatModel(review_response=AIMessage(content="DONE"))
    system = SystemMessage("be helpful")
    reviewer = ModelGoalReviewer(model, system_messages=[system])
    reviewer.review([HumanMessage("task")], "objective")
    sent = model.review_calls[-1]["messages"]
    assert sent[0].content == "be helpful"
    assert sent[0].type == "system"
    assert sent[-1].additional_kwargs.get(GOAL_REVIEW_MARKER) is True


def test_default_goal_reviewer_is_done() -> None:
    verdict = DefaultGoalReviewer().review([HumanMessage("task")], "objective")
    assert verdict.status == "done"
