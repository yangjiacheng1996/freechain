"""Feature demo 10: retry & fallback (offline)."""

from __future__ import annotations

from _common import banner, done

from freechain.agents import create_agent
from freechain.agents.middleware import ModelFallbackMiddleware, ModelRetryMiddleware
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage


def main() -> None:
    banner("retry / fallback: transient recovery + backup model")
    model = FakeChatModel([ValueError("flaky"), AIMessage(content="ok")])
    result = create_agent(
        model, middleware=[ModelRetryMiddleware(max_retries=2, initial_delay=0)]
    ).invoke({"messages": [HumanMessage("hi")]})
    print(f"  retry: final={result['messages'][-1].content!r} calls={len(model.calls)}")

    primary = FakeChatModel([RuntimeError("down")])
    backup = FakeChatModel([AIMessage(content="from backup")])
    result2 = create_agent(primary, middleware=[ModelFallbackMiddleware(backup)]).invoke(
        {"messages": [HumanMessage("hi")]}
    )
    print(f"  fallback: final={result2['messages'][-1].content!r}")
    done("10_retry_fallback")


if __name__ == "__main__":
    main()
