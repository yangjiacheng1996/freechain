"""Feature demo 07: mandatory Goal review (offline)."""

from __future__ import annotations

from _common import banner, done, show

from freechain.agents import GoalReviewer, Verdict, create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage


class FlakyReviewer(GoalReviewer):
    """Continue once, then accept — proves continuation injection."""

    def __init__(self) -> None:
        self.calls = 0

    def review(self, messages, objective) -> Verdict:  # type: ignore[no-untyped-def]
        self.calls += 1
        if self.calls == 1:
            return Verdict(status="continue", reason="evidence incomplete", next_step="retry")
        return Verdict(status="done", reason="accepted")


def main() -> None:
    banner("goal: continue verdict injects continuation, then done")
    reviewer = FlakyReviewer()
    model = FakeChatModel([AIMessage(content="first"), AIMessage(content="second")])
    agent = create_agent(model, goal_reviewer=reviewer)
    result = agent.invoke({"messages": [HumanMessage("do the work")]})
    show(result["messages"])
    continuations = [
        m
        for m in result["messages"]
        if getattr(m.additional_kwargs, "get", lambda k: None)("freechain_goal_continuation")
    ]
    print(f"  reviewer calls={reviewer.calls}; continuation messages={len(continuations)}")
    assert reviewer.calls == 2 and len(continuations) == 1
    done("07_goal")


if __name__ == "__main__":
    main()
