"""Feature demo 16: tool search lazy loading (offline)."""

from __future__ import annotations

from _common import banner, done

from freechain.agents import create_agent
from freechain.agents.middleware import ToolSearchMiddleware
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import tool


@tool
def get_weather(city: str) -> str:
    """Return the weather for a city."""
    return f"{city}: sunny"


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


def main() -> None:
    banner("tool search: only tool_search bound until searched")
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "s1", "name": "tool_search", "args": {"query": "weather"}}],
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "get_weather", "args": {"city": "Paris"}}],
            ),
            AIMessage(content="sunny"),
        ]
    )
    agent = create_agent(
        model,
        [get_weather, add],
        middleware=[ToolSearchMiddleware(searchable_tools=["get_weather"])],
    )
    agent.invoke({"messages": [HumanMessage("weather?")]})
    before = [t["function"]["name"] for t in model.calls[0]["kwargs"]["tools"]]
    after = [t["function"]["name"] for t in model.calls[1]["kwargs"]["tools"]]
    print(f"  before search: {before}")
    print(f"  after search:  {after}")
    assert "tool_search" in before and "get_weather" not in before
    assert "get_weather" in after
    done("16_tool_search")


if __name__ == "__main__":
    main()
