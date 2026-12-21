"""freechain quickstart — the minimal ReAct closed loop (Q6 acceptance scenario).

Runs fully offline: no network, no accounts, no API keys, no LangChain.

Run from the repository root::

    uv run python examples/quickstart.py

What it demonstrates
--------------------
1. ``@tool``        — a plain Python function becomes an agent tool;
2. ``create_agent`` — the ReAct loop compiled onto a freegraph ``StateGraph``:
                      user input -> model ``tool_calls`` -> tool execution ->
                      ``ToolMessage`` backfill -> model final answer;
3. Middleware       — node-track hooks (``before_model`` / ``after_model``)
                      observing the loop;
4. Mandatory Goal   — the idle-boundary reviewer runs on every finish attempt
                      (silent here: ``FakeChatModel`` auto-confirms reviews);
5. Checkpointer     — turn 2 on the same thread remembers turn 1.
"""

from __future__ import annotations

from freegraph.persistence import MemorySaver

from freechain.agents import AgentMiddleware, create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import tool


@tool
def get_weather(city: str) -> str:
    """Get the current weather for a city (demo tool: deterministic)."""
    return f"{city} is sunny and 22°C"


class TraceMiddleware(AgentMiddleware):
    """Smallest possible middleware: observes the loop via node-track hooks."""

    def before_model(self, state, runtime):
        print(f"  [middleware] before_model ({len(state['messages'])} messages in state)")
        return None

    def after_model(self, state, runtime):
        print("  [middleware] after_model")
        return None


def main() -> None:
    # Scripted fake model (offline fixture, Q95):
    #   response 1 — asks for the tool call;  response 2 — final answer built
    #   from the tool result;  response 3 — the turn-2 answer.  The mandatory
    #   Goal reviewer's review calls are answered automatically by the fixture
    #   (they never consume this queue and never appear in the transcript).
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "call_1", "name": "get_weather", "args": {"city": "Beijing"}},
                ],
            ),
            AIMessage(content="The weather in Beijing is sunny and 22°C."),
            AIMessage(content="As I said earlier: sunny and 22°C in Beijing."),
        ]
    )

    agent = create_agent(
        model,
        [get_weather],
        middleware=[TraceMiddleware()],
        checkpointer=MemorySaver(),
    )

    config = {"configurable": {"thread_id": "demo-thread"}}

    print("Turn 1 — question -> tool call -> tool result -> final answer:")
    result = agent.invoke(
        {"messages": [HumanMessage("What's the weather in Beijing?")]},
        config=config,
    )
    for message in result["messages"]:
        print(f"  {message.type:>6} | {message.content}")

    print("\nTurn 2 — same thread_id: the checkpointer restored the history:")
    result = agent.invoke({"messages": [HumanMessage("And now?")]}, config=config)
    print(f"  history now holds {len(result['messages'])} messages")
    print(f"  final answer: {result['messages'][-1].content}")

    print("\nQUICKSTART OK")


if __name__ == "__main__":
    main()
