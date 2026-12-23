"""Feature demo 03: model contract & FakeChatModel (offline)."""

from __future__ import annotations

from _common import banner, done

from freechain.chat_models import FakeChatModel, ModelProfile
from freechain.chat_models.errors import ModelAuthenticationError
from freechain.messages import AIMessage, HumanMessage


def main() -> None:
    banner("models: replay / call recording / profile / error family")
    model = FakeChatModel(
        [AIMessage(content="ok"), ModelAuthenticationError("bad key")],
        profile=ModelProfile(model_name="demo", supports_tools=True),
    )
    first = model.invoke([HumanMessage("q")])
    print(f"  invoke -> {first.content!r}; model_name={model.model_name}")
    print(f"  profile: tools={model.model_profile.supports_tools}")
    print(f"  recorded calls: {len(model.calls)}")
    try:
        model.invoke([HumanMessage("q2")])
    except ModelAuthenticationError as exc:
        print(f"  error family: {type(exc).__name__}: {exc}")
    done("03_models")


if __name__ == "__main__":
    main()
