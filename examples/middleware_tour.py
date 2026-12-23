"""Offline tour of the M3 built-in middleware (zero network, zero keys).

Run with::

    uv run python examples/middleware_tour.py

Each section assembles one small agent on top of ``create_agent`` with a
scripted :class:`FakeChatModel` and prints what the middleware did:

1. PII redaction + todo planning;
2. client-side tool search with lazy tool loading;
3. human-in-the-loop approval with interrupt / resume;
4. conversation summarization at the idle boundary;
5. model call limits ending the run.
"""

from __future__ import annotations

from freegraph.contracts import Command
from freegraph.persistence import MemorySaver

from freechain.agents import create_agent
from freechain.agents.middleware import (
    HumanInTheLoopMiddleware,
    ModelCallLimitMiddleware,
    PIIMiddleware,
    SummarizationMiddleware,
    TodoListMiddleware,
    ToolSearchMiddleware,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.tools import tool


@tool
def weather(city: str) -> str:
    """Return the weather for a city."""
    return f"{city}: sunny"


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


@tool
def delete_file(path: str) -> str:
    """Delete a file."""
    return f"deleted {path}"


def _banner(title: str) -> None:
    print(f"\n=== {title} ===")


def _show(messages: object) -> None:
    for message in messages:  # type: ignore[union-attr]
        if isinstance(message, ToolMessage):
            print(f"  [tool {message.tool_call_id}] {str(message.content)[:70]!r}")
        elif isinstance(message, AIMessage):
            calls = ",".join(call["name"] for call in message.tool_calls) or "-"
            print(f"  [ai calls={calls}] {str(message.content)[:60]!r}")
        else:
            print(f"  [{message.type}] {str(message.content)[:60]!r}")


def pii_and_todo_tour() -> None:
    _banner("1. PII redaction + todo planning")
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "write_todos",
                        "args": {"todos": [{"content": "plan", "status": "in_progress"}]},
                    }
                ],
            ),
            AIMessage(content="planned"),
        ]
    )
    agent = create_agent(model, middleware=[PIIMiddleware("email"), TodoListMiddleware()])
    result = agent.invoke(
        {"messages": [HumanMessage("email me at dev@example.com and plan the work")]}
    )
    _show(result["messages"])
    print(f"  todos={result['todos']}")
    assert result["messages"][0].content.count("@") == 0  # redacted in state


def tool_search_tour() -> None:
    _banner("2. tool search + lazy loading")
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "s1",
                        "name": "tool_search",
                        "args": {"query": "weather forecast"},
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "weather", "args": {"city": "Paris"}}],
            ),
            AIMessage(content="sunny in Paris"),
        ]
    )
    agent = create_agent(
        model,
        [weather, add],
        middleware=[ToolSearchMiddleware(searchable_tools=["weather", "add"])],
    )
    result = agent.invoke({"messages": [HumanMessage("how is Paris?")]})
    first = model.calls[0]["kwargs"]["tools"]
    second = model.calls[1]["kwargs"]["tools"]
    print(f"  before search: {[t['function']['name'] for t in first]}")
    print(f"  after search:  {[t['function']['name'] for t in second]}")
    _show(result["messages"])
    assert [t["function"]["name"] for t in first] == ["tool_search"]
    assert "weather" in [t["function"]["name"] for t in second]


def hitl_tour() -> None:
    _banner("3. human-in-the-loop interrupt / resume")
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "d1",
                        "name": "delete_file",
                        "args": {"path": "report.txt"},
                    }
                ],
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
    cfg = {"configurable": {"thread_id": "tour"}}
    agent.invoke({"messages": [HumanMessage("delete report.txt")]}, config=cfg)
    state = agent.get_state(cfg)
    payload = state.interrupts[0].value
    print(f"  interrupt: name={payload['name']} args={payload['args']}")
    result = agent.invoke(Command(resume={"type": "approve"}), config=cfg)
    _show(result["messages"])
    assert any(m.content == "deleted report.txt" for m in result["messages"])


def summarization_tour() -> None:
    _banner("4. summarization at the idle boundary")
    model = FakeChatModel([AIMessage(content="after summary")])
    seed = [HumanMessage(f"note {i}") for i in range(1, 7)]
    agent = create_agent(
        model,
        middleware=[
            SummarizationMiddleware(
                model,
                trigger=("messages", 4),
                keep=("messages", 2),
                summarizer=lambda msgs: f"summary of {len(msgs)} messages",
            )
        ],
    )
    result = agent.invoke({"messages": seed})
    print(f"  first message: {str(result['messages'][0].content)[:70]!r}")
    assert str(result["messages"][0].content).startswith(
        "Here is a summary of the conversation to date:"
    )


def call_limit_tour() -> None:
    _banner("5. model call limit ends the run")
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "a1", "name": "add", "args": {"a": 1, "b": 2}}],
            ),
            AIMessage(content="never"),
        ]
    )
    agent = create_agent(
        model,
        [add],
        middleware=[ModelCallLimitMiddleware(run_limit=1)],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    print(f"  final: {result['messages'][-1].content!r}")
    assert "Model call limits exceeded" in str(result["messages"][-1].content)


def main() -> None:
    pii_and_todo_tour()
    tool_search_tour()
    hitl_tour()
    summarization_tour()
    call_limit_tour()
    print("\nMIDDLEWARE TOUR OK")


if __name__ == "__main__":
    main()
