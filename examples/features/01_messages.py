"""Feature demo 01: messages & reducers (offline)."""

from __future__ import annotations

from _common import banner, done

from freechain.messages import (
    AIMessage,
    HumanMessage,
    ToolMessage,
    convert_to_messages,
    message_to_dict,
)


def main() -> None:
    banner("messages: types / ids / content_blocks / dict round-trip")
    human = HumanMessage("北京天气？")
    ai = AIMessage(content="", tool_calls=[{"id": "1", "name": "w", "args": {}}])
    tool = ToolMessage(content="sunny", tool_call_id="1")
    for message in (human, ai, tool):
        ident = (message.id or "-")[:8]
        print(f"  {message.type:5s} id={ident} content={str(message.content)[:24]!r}")
    text_blocks = AIMessage(content="hi").content_blocks
    print(f"  content_blocks[0] = {text_blocks[0]}")
    parsed = convert_to_messages([{"role": "user", "content": "hi"}])[0]
    dumped = message_to_dict(human)
    print(f"  convert_to_messages: {parsed.type} {parsed.content!r}")
    print(f"  message_to_dict envelope keys: {sorted(dumped)}")
    done("01_messages")


if __name__ == "__main__":
    main()
