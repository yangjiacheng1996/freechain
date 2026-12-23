"""Feature demo 05: streaming (offline)."""

from __future__ import annotations

from _common import banner, done

from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessageChunk, HumanMessage, aggregate_message_chunks


def main() -> None:
    banner("streaming: chunk deltas -> aggregation")
    model = FakeChatModel([[AIMessageChunk(content="he"), AIMessageChunk(content="llo")]])
    chunks = list(model.stream([HumanMessage("q")]))
    print(f"  chunks: {[c.content for c in chunks]}")
    full = aggregate_message_chunks(chunks)
    print(f"  aggregated: {full.content!r}")
    assert full.content == "hello"
    done("05_streaming")


if __name__ == "__main__":
    main()
