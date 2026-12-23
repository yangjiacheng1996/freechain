"""Feature demo 17: subagent delegation (offline)."""

from __future__ import annotations

from _common import banner, done

from freechain.agents import create_agent
from freechain.agents.middleware import SubAgentMiddleware, SubAgentSpec
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import tool


@tool
def mul(a: int, b: int) -> int:
    """Multiply two integers."""
    return a * b


def main() -> None:
    banner("subagent: task tool delegates to isolated subagent")
    sub_model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "s1", "name": "mul", "args": {"a": 6, "b": 7}}]
            ),
            AIMessage(content="42"),
        ]
    )
    main_model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "task",
                        "args": {"subagent_type": "math", "description": "6*7"},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(
        main_model,
        middleware=[
            SubAgentMiddleware(
                [SubAgentSpec(name="math", description="math", model=sub_model, tools=[mul])]
            )
        ],
    )
    result = agent.invoke({"messages": [HumanMessage("compute 6*7")]})
    tool_msg = next(m for m in result["messages"] if m.type == "tool")
    print(f"  task result: {tool_msg.content!r}; final={result['messages'][-1].content!r}")
    assert tool_msg.content == "42"
    done("17_subagent")


if __name__ == "__main__":
    main()
