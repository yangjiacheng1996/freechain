"""Feature demo 24: preassembled harness factory (offline)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from _common import banner, done

from freechain.agents import create_harness_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "a.txt").write_text("hello", encoding="utf-8")
        banner("harness factory: one call assembles todo + filesystem + search")
        model = FakeChatModel([AIMessage(content="ok")])
        agent = create_harness_agent(model, root_path=tmp, todo=True, goal_reviewer=None)
        agent.invoke({"messages": [HumanMessage("hi")]})
        names = sorted(schema["function"]["name"] for schema in model.calls[0]["kwargs"]["tools"])
        print(f"  bound tools: {names}")
    done("24_harness_factory")


if __name__ == "__main__":
    main()
