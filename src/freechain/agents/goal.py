"""The mandatory Goal plugin (AGENTS.md Q71-Q73).

The Goal plugin reviews the conversation at the **idle boundary** — the moment
the model tries to finish (no ``tool_calls``) — and decides whether the
objective is actually met.  Verdicts are ``done`` / ``continue`` / ``blocked``
/ ``paused`` / ``wait``; on ``continue`` a synthetic continuation message is
injected and the inner ReAct loop runs again.  A ``max_rounds`` guardrail
bounds how many continuations one run may inject.

The reviewer is pluggable (Q72): ``create_agent`` accepts any
:class:`GoalReviewer`.  The default reviewer is the model-based
:class:`ModelGoalReviewer` (Q73) driving the agent's model (one extra review
call per idle boundary); :class:`DefaultGoalReviewer` is a conservative
"confirm done" reviewer that adds no extra model call and can be selected to
opt out of review.  ``ModelGoalReviewer`` parsing is lenient until structured
output lands (M2).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from freechain.chat_models import BaseChatModel
from freechain.messages import GOAL_REVIEW_MARKER, AIMessage, BaseMessage, HumanMessage

__all__ = [
    "CONTINUATION_MARKER",
    "DefaultGoalReviewer",
    "GoalReviewer",
    "GoalStatus",
    "ModelGoalReviewer",
    "Verdict",
    "build_continuation_message",
    "count_continuations",
    "extract_objective",
    "make_goal_node",
]

#: Verdict statuses (Q71).
GoalStatus = Literal["done", "continue", "blocked", "paused", "wait"]

#: Marker key injected into a continuation message's ``additional_kwargs`` so
#: the guardrail can count how many continuations have been injected.
CONTINUATION_MARKER = "freechain_goal_continuation"


@dataclass
class Verdict:
    """A goal review outcome (Q71/Q73)."""

    status: GoalStatus
    reason: str = ""
    next_step: str | None = None


class GoalReviewer(Protocol):
    """Reviews the conversation and decides whether to continue (Q72)."""

    def review(self, messages: Sequence[BaseMessage], objective: str) -> Verdict: ...


class DefaultGoalReviewer:
    """Conservative opt-out reviewer: confirms ``done``.

    Adds no extra model call.  Select it (or any custom judge) in place of the
    model-based :class:`ModelGoalReviewer` default when review is not wanted.
    """

    def review(self, messages: Sequence[BaseMessage], objective: str) -> Verdict:
        return Verdict(status="done", reason="objective accepted (opt-out reviewer)")


class ModelGoalReviewer:
    """Model-based goal reviewer (Q73).

    Makes an independent model call over the conversation evidence and the
    objective, then parses a verdict.  Because structured output is not yet
    available, parsing is lenient: the reviewer looks for an explicit
    ``continue`` signal and otherwise treats the objective as met.
    """

    def __init__(
        self,
        model: BaseChatModel,
        system_messages: Sequence[BaseMessage] | None = None,
    ) -> None:
        self._model = model
        # Prefix-align the review call with the agent's own model calls
        # (same leading system messages) so vendor prefix KV caches hit:
        # the review input then shares the exact prefix of the loop's last
        # request and only the review suffix is prefilled fresh.
        self._system = list(system_messages or ())

    def review(self, messages: Sequence[BaseMessage], objective: str) -> Verdict:
        prompt = (
            "You are a strict goal reviewer. Given the objective and the "
            "conversation evidence, decide whether the objective is complete.\n\n"
            f"Objective: {objective}\n\n"
            "If more work is required, start your reply with CONTINUE and say "
            "why and the next step. Otherwise reply DONE."
        )
        # The review request is flagged with GOAL_REVIEW_MARKER so test fixtures
        # (FakeChatModel) can recognise it; providers never see the marker
        # because OpenAI conversion drops additional_kwargs.
        review_request = HumanMessage(
            content=prompt,
            additional_kwargs={GOAL_REVIEW_MARKER: True},
        )
        response = self._model.invoke([*self._system, *messages, review_request])
        text = response.text if isinstance(response, AIMessage) else str(response.content)
        if "continue" in text.lower():
            return Verdict(status="continue", reason=text)
        return Verdict(status="done", reason=text)


def extract_objective(messages: Sequence[BaseMessage]) -> str:
    """Default objective source: the first human message (Q71)."""
    for message in messages:
        if isinstance(message, HumanMessage):
            return message.text
    return ""


def build_continuation_message(verdict: Verdict) -> HumanMessage:
    """Build the synthetic continuation message injected on ``continue``."""
    parts = ["Continue working toward the objective."]
    if verdict.reason:
        parts.append(f"Reason: {verdict.reason}")
    if verdict.next_step:
        parts.append(f"Next step: {verdict.next_step}")
    return HumanMessage(
        content="\n".join(parts),
        additional_kwargs={CONTINUATION_MARKER: True},
    )


def count_continuations(messages: Sequence[Any]) -> int:
    """Count continuation messages already present (guardrail input)."""
    count = 0
    for message in messages:
        additional_kwargs = getattr(message, "additional_kwargs", None)
        if isinstance(additional_kwargs, dict) and additional_kwargs.get(CONTINUATION_MARKER):
            count += 1
    return count


def make_goal_node(
    reviewer: GoalReviewer,
    *,
    objective: str | None = None,
    max_rounds: int = 8,
    loop_target: str = "model",
    finish_target: str = "__end__",
) -> Any:
    """Build the goal-review node.

    The node reviews at the idle boundary and returns a freegraph ``Command``:

    * ``continue`` (and under ``max_rounds``) -> goto ``loop_target`` with an
      injected continuation message;
    * ``continue`` but ``max_rounds`` reached -> finish with a guardrail reason;
    * ``done`` / ``blocked`` / ``paused`` / ``wait`` -> goto ``finish_target``.
    """
    # Imported here to avoid a circular import at module load.
    from freegraph.graph import Command

    def goal_node(state: dict[str, Any]) -> Any:
        messages = state["messages"]
        resolved_objective = objective if objective is not None else extract_objective(messages)
        verdict = reviewer.review(messages, resolved_objective)

        if verdict.status == "continue":
            if count_continuations(messages) >= max_rounds:
                return Command(goto=finish_target)
            continuation = build_continuation_message(verdict)
            return Command(goto=loop_target, update={"messages": [continuation]})

        return Command(goto=finish_target)

    return goal_node
