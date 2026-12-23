"""Feature demo 11: call limits (offline)."""

from __future__ import annotations

from _common import banner, done

from freechain.agents import create_agent
from freechain.agents.middleware import (
    ModelCallLimitMiddleware,
    ToolCallLimitMiddleware,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import tool


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


def main() -> None:
    banner("call limits: model run limit + tool call limit")
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "1", "name": "add", "args": {"a": 1, "b": 2}}]
            ),
            AIMessage(content="never"),
        ]
    )
    result = create_agent(model, [add], middleware=[ModelCallLimitMiddleware(run_limit=1)]).invoke(
        {"messages": [HumanMessage("go")]}
    )
    print(f"  model limit: {result['messages'][-1].content!r}")

    model2 = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "1", "name": "add", "args": {"a": 1, "b": 2}},
                    {"id": "2", "name": "add", "args": {"a": 3, "b": 4}},
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    result2 = create_agent(model2, [add], middleware=[ToolCallLimitMiddleware(run_limit=1)]).invoke(
        {"messages": [HumanMessage("go")]}
    )
    tool_msgs = [m for m in result2["messages"] if m.type == "tool"]
    print(f"  tool limit: {[(m.status, m.content[:24]) for m in tool_msgs]}")
    done("11_call_limits")


if __name__ == "__main__":
    main()
