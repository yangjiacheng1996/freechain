"""Feature demo 04: structured output (offline)."""

from __future__ import annotations

from _common import banner, done
from pydantic import BaseModel

from freechain.chat_models import FakeChatModel, ModelProfile
from freechain.messages import AIMessage, HumanMessage


class Answer(BaseModel):
    """A scored answer."""

    score: int
    reason: str


def main() -> None:
    banner("structured output: json_object strategy -> validated instance")
    model = FakeChatModel(
        [AIMessage(content='{"score": 5, "reason": "demo"}')],
        profile=ModelProfile(structured_output_methods=("json_object",)),
    )
    structured = model.with_structured_output(Answer)
    value = structured.invoke([HumanMessage("score?")])
    print(f"  -> {type(value).__name__}: score={value.score} reason={value.reason!r}")
    assert isinstance(value, Answer)
    done("04_structured_output")


if __name__ == "__main__":
    main()
