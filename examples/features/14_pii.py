"""Feature demo 14: PII redaction (offline)."""

from __future__ import annotations

from _common import banner, done, show

from freechain.agents import create_agent
from freechain.agents.middleware import PIIMiddleware
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage


def main() -> None:
    banner("pii: input redaction before the model sees it")
    model = FakeChatModel([AIMessage(content="ok")])
    result = create_agent(model, middleware=[PIIMiddleware("email", strategy="redact")]).invoke(
        {"messages": [HumanMessage("mail me at dev@example.com")]}
    )
    show(result["messages"])
    sent = model.calls[0]["messages"][0].content
    print(f"  model saw: {sent!r}")
    assert "[REDACTED_EMAIL]" in sent
    assert "[REDACTED_EMAIL]" in result["messages"][0].content
    done("14_pii")


if __name__ == "__main__":
    main()
