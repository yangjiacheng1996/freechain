"""M1 slice-1 contract tests for the freechain message system.

These pin the behavior mandated by AGENTS.md Q37-Q45: modern core message
types, the ``content`` / ``content_blocks`` dual view, freegraph reducer reuse
(``add_messages`` / ``MessagesState`` / ``RemoveMessage``), Pydantic v2
serialization, conversion helpers, and message utilities.

A few tests navigate freegraph typing quirks with ``cast``:

* freegraph's ``Message`` protocol declares a *settable* ``id: str | None``,
  while ``RemoveMessage`` is a frozen dataclass with a read-only ``id: str``.
  ``add_messages`` accepts ``RemoveMessage`` at runtime, but the static types
  do not line up, so the removal lists are cast to ``list[Message]``.
* conversion / utility helpers return ``BaseMessage | RemoveMessage`` unions,
  so ``.content`` / ``.content_blocks`` access narrows with ``isinstance``.
"""

from __future__ import annotations

import subprocess
import sys
from typing import cast

import pytest
from freegraph.contracts import REMOVE_ALL_MESSAGES
from freegraph.contracts import MessagesState as FreegraphMessagesState
from freegraph.graph import add_messages as freegraph_add_messages
from pydantic import ValidationError

from freechain.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    ContentBlock,
    HumanMessage,
    Message,
    MessagesState,
    RemoveMessage,
    SystemMessage,
    ToolMessage,
    ToolMessageChunk,
    add_messages,
    convert_to_messages,
    convert_to_openai_messages,
    filter_messages,
    merge_message_runs,
    message_from_dict,
    message_to_dict,
    messages_from_dict,
    messages_to_dict,
    trim_messages,
)

# ---------------------------------------------------------------------------
# freegraph reuse (Q37 / Q42): one reducer, re-exported not reimplemented
# ---------------------------------------------------------------------------


def test_reducer_and_state_are_freegraph_objects() -> None:
    assert add_messages is freegraph_add_messages
    assert MessagesState is FreegraphMessagesState


def test_messages_satisfy_freegraph_duck_contract() -> None:
    # freegraph add_messages only requires a readable/writable `.id`.
    msg = HumanMessage("hello")
    assert msg.id is None
    result = add_messages([], [msg])
    assert result == [msg]
    assert msg.id is not None  # id assigned in place


# ---------------------------------------------------------------------------
# construction and the content / content_blocks dual view (Q39-Q41)
# ---------------------------------------------------------------------------


def test_message_types_and_discriminators() -> None:
    assert SystemMessage("s").type == "system"
    assert HumanMessage("h").type == "human"
    assert AIMessage("a").type == "ai"
    assert ToolMessage("t", tool_call_id="c1").type == "tool"
    # chunk discriminators match LangChain v1
    assert AIMessageChunk().type == "AIMessageChunk"
    assert ToolMessageChunk("t", tool_call_id="c1").type == "ToolMessageChunk"


def test_string_content_dual_view() -> None:
    msg = HumanMessage("hi")
    assert msg.content == "hi"
    assert msg.content_blocks == [{"type": "text", "text": "hi"}]
    assert msg.text == "hi"


def test_empty_string_content_has_no_blocks() -> None:
    msg = HumanMessage("")
    assert msg.content == ""
    assert msg.content_blocks == []
    assert msg.text == ""


def test_list_content_preserved_and_blocks_derived() -> None:
    msg = HumanMessage(["a", {"type": "text", "text": "b"}])
    # content stays a faithful view of what was supplied
    assert msg.content == ["a", {"type": "text", "text": "b"}]
    assert msg.content_blocks == [
        {"type": "text", "text": "a"},
        {"type": "text", "text": "b"},
    ]
    assert msg.text == "a\nb"


def test_unknown_dict_block_wrapped_as_non_standard() -> None:
    payload = {"type": "mystery", "data": 1}
    msg = HumanMessage([payload])
    assert msg.content_blocks == [{"type": "non_standard", "value": payload}]


def test_content_blocks_constructor() -> None:
    blocks: list[ContentBlock] = [{"type": "text", "text": "z"}]
    msg = HumanMessage(content_blocks=blocks)
    assert msg.content == blocks
    assert msg.content_blocks == blocks


def test_text_joins_only_text_blocks() -> None:
    msg = AIMessage(
        content=[
            {"type": "reasoning", "reasoning": "hidden"},
            {"type": "text", "text": "visible"},
        ]
    )
    assert msg.text == "visible"


# ---------------------------------------------------------------------------
# tool calls (Q43): OpenAI-style standard structure + chunk variants
# ---------------------------------------------------------------------------


def test_tool_calls_default_type_and_shape() -> None:
    msg = AIMessage(
        content="",
        tool_calls=[{"id": "c1", "name": "foo", "args": {"a": 1}}],
    )
    assert msg.tool_calls == [{"id": "c1", "name": "foo", "args": {"a": 1}, "type": "tool_call"}]


def test_invalid_tool_calls_default_type() -> None:
    msg = AIMessage(content="", invalid_tool_calls=[{"name": "bad", "args": "{"}])
    assert msg.invalid_tool_calls[0]["type"] == "invalid_tool_call"


def test_tool_call_chunks_default_type() -> None:
    chunk = AIMessageChunk(content="", tool_call_chunks=[{"name": "foo", "args": ""}])
    assert chunk.tool_call_chunks[0]["type"] == "tool_call_chunk"


def test_tool_message_requires_tool_call_id() -> None:
    # tool_call_id is required at runtime (Pydantic), even though it flows
    # through **kwargs and is therefore not statically enforced.
    with pytest.raises(ValidationError):
        ToolMessage(content="x")


# ---------------------------------------------------------------------------
# serialization round-trip (Q44)
# ---------------------------------------------------------------------------


def test_message_round_trip_preserves_fields() -> None:
    original = AIMessage(
        content="thinking",
        tool_calls=[{"id": "c1", "name": "foo", "args": {"a": 1}}],
        id="msg-1",
        name="assistant",
        additional_kwargs={"k": "v"},
        response_metadata={"model": "fake"},
    )
    restored = message_from_dict(message_to_dict(original))
    assert isinstance(restored, AIMessage)
    assert restored.content == original.content
    assert restored.tool_calls == original.tool_calls
    assert restored.id == original.id
    assert restored.name == original.name
    assert restored.additional_kwargs == original.additional_kwargs
    assert restored.response_metadata == original.response_metadata


def test_messages_round_trip_mixed_types() -> None:
    messages: list[BaseMessage | RemoveMessage] = [
        SystemMessage("sys"),
        HumanMessage("usr"),
        AIMessage("ai", tool_calls=[{"id": "c", "name": "t", "args": {}}]),
        ToolMessage("result", tool_call_id="c"),
        RemoveMessage(id="doomed"),
    ]
    restored = messages_from_dict(messages_to_dict(messages))
    assert [type(m).__name__ for m in restored] == [
        "SystemMessage",
        "HumanMessage",
        "AIMessage",
        "ToolMessage",
        "RemoveMessage",
    ]
    assert isinstance(restored[-1], RemoveMessage)
    assert restored[-1].id == "doomed"


def test_round_trip_preserves_content_blocks_and_metadata() -> None:
    original = HumanMessage(content=[{"type": "text", "text": "a"}, {"type": "image", "url": "u"}])
    restored = message_from_dict(message_to_dict(original))
    assert isinstance(restored, HumanMessage)
    assert restored.content_blocks == original.content_blocks


# ---------------------------------------------------------------------------
# boundary conversion (Q44 / Q46): structural, never imports LangChain
# ---------------------------------------------------------------------------


def test_convert_to_messages_passes_through_freechain_objects() -> None:
    msg = HumanMessage("x", id="keep")
    rm = RemoveMessage(id="rm")
    converted = convert_to_messages([msg, rm])
    assert converted[0] is msg
    assert converted[1] is rm


def test_convert_to_messages_from_shorthand() -> None:
    assert isinstance(convert_to_messages(["plain"])[0], HumanMessage)
    assert isinstance(convert_to_messages([("user", "u")])[0], HumanMessage)
    assert isinstance(convert_to_messages([("assistant", "a")])[0], AIMessage)
    assert isinstance(convert_to_messages([{"role": "system", "content": "s"}])[0], SystemMessage)


def test_convert_to_messages_from_external_duck_object() -> None:
    class External:
        type = "human"
        content = "external"
        id = "ext-1"

    converted = convert_to_messages([External()])[0]
    assert isinstance(converted, HumanMessage)
    assert converted.content == "external"
    assert converted.id == "ext-1"


def test_convert_to_openai_messages_roles_and_tool_calls() -> None:
    messages = [
        SystemMessage("s"),
        HumanMessage("hi"),
        AIMessage(content="", tool_calls=[{"id": "c1", "name": "foo", "args": {"a": 1}}]),
        ToolMessage("done", tool_call_id="c1"),
    ]
    out = convert_to_openai_messages(messages)
    assert isinstance(out, list)
    assert [m["role"] for m in out] == ["system", "user", "assistant", "tool"]
    assert out[2]["tool_calls"] == [
        {
            "id": "c1",
            "type": "function",
            "function": {"name": "foo", "arguments": '{"a": 1}'},
        }
    ]
    assert out[3]["tool_call_id"] == "c1"


def test_convert_to_openai_single_message_returns_dict() -> None:
    out = convert_to_openai_messages(HumanMessage("solo"))
    assert out == {"role": "user", "content": "solo"}


# ---------------------------------------------------------------------------
# add_messages reducer semantics (Q42) exercised through freechain messages
# ---------------------------------------------------------------------------


def test_add_messages_appends_and_assigns_ids() -> None:
    state = add_messages([], [HumanMessage("a"), HumanMessage("b")])
    assert len(state) == 2
    assert all(m.id for m in state)


def test_add_messages_replaces_same_id() -> None:
    second = HumanMessage("v2", id="same")
    state = add_messages([HumanMessage("v1", id="same")], [second])
    assert len(state) == 1
    assert state[0] is second  # replaced by the right-hand object


def test_add_messages_remove_and_remove_all() -> None:
    state = add_messages([], [HumanMessage("a", id="a"), HumanMessage("b", id="b")])
    after_remove = add_messages(state, cast("list[Message]", [RemoveMessage(id="a")]))
    assert len(after_remove) == 1
    emptied = add_messages(state, cast("list[Message]", [RemoveMessage(id=REMOVE_ALL_MESSAGES)]))
    assert emptied == []


def test_add_messages_delete_missing_raises() -> None:
    with pytest.raises(ValueError):
        add_messages([], cast("list[Message]", [RemoveMessage(id="ghost")]))


# ---------------------------------------------------------------------------
# message utilities (Q45)
# ---------------------------------------------------------------------------


def _as_base(messages: list[BaseMessage | RemoveMessage]) -> list[BaseMessage]:
    """Cast a helper result whose members are all plain messages (test-only)."""
    return cast("list[BaseMessage]", messages)


def test_trim_messages_last_strategy() -> None:
    messages = [HumanMessage("1"), HumanMessage("2"), HumanMessage("3")]
    trimmed = trim_messages(messages, max_tokens=2, token_counter=len)
    assert [m.text for m in _as_base(trimmed)] == ["2", "3"]


def test_trim_messages_first_strategy() -> None:
    messages = [HumanMessage("1"), HumanMessage("2"), HumanMessage("3")]
    trimmed = trim_messages(messages, max_tokens=2, token_counter=len, strategy="first")
    assert [m.text for m in _as_base(trimmed)] == ["1", "2"]


def test_trim_messages_keeps_system_when_requested() -> None:
    messages = [SystemMessage("sys"), HumanMessage("1"), HumanMessage("2")]
    trimmed = trim_messages(messages, max_tokens=1, token_counter=len, include_system=True)
    assert [type(m).__name__ for m in trimmed] == ["SystemMessage", "HumanMessage"]
    assert isinstance(trimmed[0], SystemMessage)
    assert trimmed[0].text == "sys"


def test_trim_messages_always_keeps_at_least_one() -> None:
    trimmed = trim_messages([HumanMessage("only")], max_tokens=0, token_counter=len)
    assert len(trimmed) == 1


def test_filter_messages_by_type() -> None:
    messages = [HumanMessage("h"), AIMessage("a"), ToolMessage("t", tool_call_id="c")]
    assert len(filter_messages(messages, include_types="ai")) == 1
    assert len(filter_messages(messages, exclude_types=["human", "ai"])) == 1


def test_filter_messages_by_id() -> None:
    messages = [HumanMessage("h", id="keep"), HumanMessage("g", id="drop")]
    result = filter_messages(messages, include_ids=["keep"])
    assert [m.id for m in result] == ["keep"]


def test_merge_message_runs_merges_same_type() -> None:
    merged = merge_message_runs([HumanMessage("a"), HumanMessage("b")])
    assert len(merged) == 1
    assert _as_base(merged)[0].text == "a\nb"


def test_merge_message_runs_never_merges_tool_messages() -> None:
    messages = [
        ToolMessage("one", tool_call_id="c1"),
        ToolMessage("two", tool_call_id="c2"),
    ]
    assert len(merge_message_runs(messages)) == 2


def test_merge_message_runs_does_not_merge_different_types() -> None:
    merged = merge_message_runs([HumanMessage("h"), AIMessage("a")])
    assert len(merged) == 2


# ---------------------------------------------------------------------------
# import hygiene: messages module must not pull forbidden roots
# ---------------------------------------------------------------------------


def test_importing_messages_does_not_load_forbidden_modules() -> None:
    code = (
        "import sys, freechain.messages\n"
        "bad = {name.split('.')[0] for name in sys.modules}\n"
        "forbidden = {'langchain', 'langgraph', 'langsmith', 'deepagents'}\n"
        "print(','.join(sorted(name for name in bad if name in forbidden)))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == "", result.stdout
