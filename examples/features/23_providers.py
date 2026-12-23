"""Feature demo 23: provider layer (offline construction only, no network)."""

from __future__ import annotations

from _common import banner, done

from freechain.chat_models import PROVIDER_PRESETS, init_chat_model, list_providers


def main() -> None:
    banner("providers: init_chat_model construction (no network call)")
    model = init_chat_model("openai:gpt-4o", api_key="sk-demo-not-used")
    print(f"  model: {type(model).__name__} name={model.model_name}")
    profile = model.model_profile
    print(f"  profile: provider={profile.provider} ctx={profile.context_window}")
    names = list_providers()
    print(f"  presets: {names}")
    assert "openai" in names and PROVIDER_PRESETS["openai"].base_url
    done("23_providers")


if __name__ == "__main__":
    main()
