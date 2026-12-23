"""Feature demo 12: summarization & context editing (offline)."""

from __future__ import annotations

from _common import banner, done

from freechain.agents import create_agent
from freechain.agents.middleware import (
    ClearToolUsesEdit,
    ContextEditingMiddleware,
    SummarizationMiddleware,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage


def main() -> None:
    banner("context: summarization trigger + ClearToolUsesEdit")
    model = FakeChatModel([AIMessage(content="after summary")])
    seed = [HumanMessage(f"note {i}") for i in range(1, 7)]
    result = create_agent(
        model,
        middleware=[
            SummarizationMiddleware(
                model,
                trigger=("messages", 4),
                keep=("messages", 2),
                summarizer=lambda msgs: f"summary of {len(msgs)}",
            )
        ],
    ).invoke({"messages": seed})
    print(f"  summarized head: {str(result['messages'][0].content)[:60]!r}")

    history = [
        AIMessage(content="", tool_calls=[{"id": "1", "name": "x", "args": {}}]),
        ToolMessage(content="old result", tool_call_id="1"),
    ]
    edit = ClearToolUsesEdit(trigger=1, keep=0)
    edit.apply(history, count_tokens=lambda msgs: 100)
    print(f"  cleared tool result: {history[1].content!r}")
    assert history[1].content == "[cleared]"
    assert ContextEditingMiddleware is not None
    done("12_context")


if __name__ == "__main__":
    main()
