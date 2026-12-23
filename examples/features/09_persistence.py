"""Feature demo 09: persistence / checkpoint / history (offline)."""

from __future__ import annotations

from _common import banner, done
from freegraph.persistence import MemorySaver

from freechain.agents import create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage


def main() -> None:
    banner("persistence: cross-turn memory + state history")
    model = FakeChatModel([AIMessage(content="one"), AIMessage(content="two")])
    agent = create_agent(model, checkpointer=MemorySaver())
    cfg = {"configurable": {"thread_id": "demo"}}
    agent.invoke({"messages": [HumanMessage("q1")]}, config=cfg)
    second = agent.invoke({"messages": [HumanMessage("q2")]}, config=cfg)
    contents = [m.content for m in second["messages"]]
    print(f"  turn-2 history: {contents}")
    history = agent.get_state_history(cfg)
    print(f"  checkpoints: {len(list(history))}")
    assert contents == ["q1", "one", "q2", "two"]
    done("09_persistence")


if __name__ == "__main__":
    main()
