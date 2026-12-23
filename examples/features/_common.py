"""Shared helpers for the feature demos (offline, zero keys, no network)."""

from __future__ import annotations

from typing import Any

from freechain.messages import AIMessage, ToolMessage


def banner(title: str) -> None:
    print(f"\n=== {title} ===")


def show(messages: Any) -> None:
    for message in messages:
        if isinstance(message, ToolMessage):
            print(f"  [tool {message.tool_call_id} {message.status}] {str(message.content)[:60]!r}")
        elif isinstance(message, AIMessage):
            calls = ",".join(call["name"] for call in message.tool_calls) or "-"
            print(f"  [ai calls={calls}] {str(message.content)[:50]!r}")
        else:
            print(f"  [{message.type}] {str(message.content)[:50]!r}")


def done(slug: str) -> None:
    print(f"[OK] {slug}")


def tc(name: str, args: dict[str, Any], call_id: str = "c1") -> dict[str, Any]:
    return {"id": call_id, "name": name, "args": args, "type": "tool_call"}
