"""Feature demo 15: todo planning (offline)."""

from __future__ import annotations

from _common import banner, done

from freechain.agents import create_agent
from freechain.agents.middleware import TodoListMiddleware
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage


def main() -> None:
    banner("todo: write_todos updates state; parallel calls rejected")
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "1",
                        "name": "write_todos",
                        "args": {"todos": [{"content": "plan", "status": "in_progress"}]},
                    }
                ],
            ),
            AIMessage(content="planned"),
        ]
    )
    result = create_agent(model, middleware=[TodoListMiddleware()]).invoke(
        {"messages": [HumanMessage("plan the work")]}
    )
    print(f"  todos: {result['todos']}")
    assert result["todos"][0]["content"] == "plan"
    done("15_todo")


if __name__ == "__main__":
    main()
