"""Feature demo 06: create_agent & ReAct loop (offline)."""

from __future__ import annotations

from _common import banner, done, show

from freechain.agents import create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import tool


@tool
def get_weather(city: str) -> str:
    """Return the weather for a city."""
    return f"{city}: sunny"


def main() -> None:
    banner("agents: ReAct loop tool call -> ToolMessage -> final answer")
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "1", "name": "get_weather", "args": {"city": "Beijing"}}],
            ),
            AIMessage(content="Beijing is sunny"),
        ]
    )
    agent = create_agent(model, [get_weather])
    result = agent.invoke({"messages": [HumanMessage("北京天气？")]})
    show(result["messages"])
    assert result["messages"][-1].content == "Beijing is sunny"
    done("06_agents")


if __name__ == "__main__":
    main()
