"""Feature demo 02: tool system (offline)."""

from __future__ import annotations

from _common import banner, done

from freechain.agents import create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import Tool, tool


@tool
def get_weather(city: str) -> str:
    """Return the weather for a city."""
    return f"{city}: sunny"


@tool
def boom() -> str:
    """Always fails."""
    raise ValueError("kaput")


def main() -> None:
    banner("tools: @tool schema / direct invoke / error -> ToolMessage")
    schema = get_weather.tool_schema()
    params = list(schema["function"]["parameters"]["properties"])
    print(f"  schema: {schema['function']['name']} params={params}")
    print(f"  direct invoke: {get_weather.invoke({'city': 'Beijing'})!r}")
    model = FakeChatModel(
        [
            AIMessage(content="", tool_calls=[{"id": "1", "name": "boom", "args": {}}]),
            AIMessage(content="done"),
        ]
    )
    result = create_agent(model, [boom, get_weather]).invoke({"messages": [HumanMessage("go")]})
    tool_msg = next(m for m in result["messages"] if m.type == "tool")
    print(f"  failing tool -> {tool_msg.status}: {tool_msg.content[:40]!r}")
    assert isinstance(get_weather, Tool)
    done("02_tools")


if __name__ == "__main__":
    main()
