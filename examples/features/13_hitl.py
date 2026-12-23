"""Feature demo 13: HITL interrupt / resume (offline)."""

from __future__ import annotations

from _common import banner, done
from freegraph.contracts import Command
from freegraph.persistence import MemorySaver

from freechain.agents import create_agent
from freechain.agents.middleware import HumanInTheLoopMiddleware
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import tool


@tool
def delete_file(path: str) -> str:
    """Delete a file."""
    return f"deleted {path}"


def main() -> None:
    banner("hitl: interrupt payload -> approve resume")
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "1", "name": "delete_file", "args": {"path": "a.txt"}}],
            ),
            AIMessage(content="removed"),
        ]
    )
    agent = create_agent(
        model,
        [delete_file],
        middleware=[HumanInTheLoopMiddleware({"delete_file": True})],
        checkpointer=MemorySaver(),
    )
    cfg = {"configurable": {"thread_id": "demo"}}
    agent.invoke({"messages": [HumanMessage("delete a.txt")]}, config=cfg)
    state = agent.get_state(cfg)
    payload = state.interrupts[0].value
    print(f"  interrupt: name={payload['name']} args={payload['args']}")
    result = agent.invoke(Command(resume={"type": "approve"}), config=cfg)
    tool_msg = next(m for m in result["messages"] if m.type == "tool")
    print(f"  after approve: {tool_msg.content!r}; final={result['messages'][-1].content!r}")
    done("13_hitl")


if __name__ == "__main__":
    main()
