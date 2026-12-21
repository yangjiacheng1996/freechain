"""Differential scenarios: ``freechain.messages`` vs ``langchain_core.messages``.

AGENTS.md Q92: same scenarios run against both sides; verdicts follow the
three states (SAME / STRICTER / DIFF) and match COMPAT.md §1 registrations
verbatim.  Upstream anchors: langchain-core 1.9.6 / langgraph 1.3.5 (see the
COMPAT.md differential-baseline section).  When the ``differential`` dependency
group is not installed the whole module skips (Q86): ``uv sync``.

A few tests navigate upstream typing quirks with ``cast`` (same precedent as
``tests/test_messages.py``): LangGraph's static ``add_messages`` / converter
signatures are stricter than their runtime contracts (invariant ``list``
params, ``Messages`` unions, reducer-or-list return types), and both
``messages_from_dict`` variants return ``BaseMessage | RemoveMessage`` unions.
The differential comparison is about *runtime* behaviour, so the casts are
applied at the boundary and every assertion stays strict.
"""

from __future__ import annotations

from typing import Any, cast

import pytest

pytest.importorskip(
    "langchain_core",
    reason="differential group not installed; run: uv sync",
)
pytest.importorskip(
    "langgraph",
    reason="differential group not installed; run: uv sync",
)

from langchain_core.messages import AIMessage as LCAIMessage  # noqa: E402
from langchain_core.messages import AIMessageChunk as LCAIMessageChunk
from langchain_core.messages import HumanMessage as LCHumanMessage
from langchain_core.messages import RemoveMessage as LCRemoveMessage
from langchain_core.messages import SystemMessage as LCSystemMessage
from langchain_core.messages import ToolMessage as LCToolMessage
from langchain_core.messages import convert_to_messages as lc_convert_to_messages
from langchain_core.messages import message_to_dict as lc_message_to_dict
from langchain_core.messages import messages_from_dict as lc_messages_from_dict
from langchain_core.messages import trim_messages as lc_trim_messages
from langgraph.graph import add_messages as lc_add_messages  # noqa: E402

from freechain.messages import AIMessage as FCAIMessage  # noqa: E402
from freechain.messages import AIMessageChunk as FCAIMessageChunk
from freechain.messages import HumanMessage as FCHumanMessage
from freechain.messages import RemoveMessage as FCRemoveMessage
from freechain.messages import SystemMessage as FCSystemMessage
from freechain.messages import ToolMessage as FCToolMessage
from freechain.messages import add_messages as fc_add_messages
from freechain.messages import convert_to_messages as fc_convert_to_messages
from freechain.messages import message_to_dict as fc_message_to_dict
from freechain.messages import messages_from_dict as fc_messages_from_dict
from freechain.messages import trim_messages as fc_trim_messages


def _lc_add(left: list[Any], right: list[Any]) -> list[Any]:
    """Call LangGraph's ``add_messages`` with its static-signature quirks cast
    away (invariant list params; returns ``Messages | Callable``).
    """
    return cast("list[Any]", lc_add_messages(left, right))


def _fc_add(left: list[Any], right: list[Any]) -> list[Any]:
    """Call freechain's (freegraph) ``add_messages`` and cast the result: the
    freegraph ``Message`` protocol declares only ``id``, so ``list[Message]``
    does not expose ``content`` statically.  Runtime behaviour is what the
    differential comparison is about; freechain's own typing is pinned by
    ``tests/test_messages.py``.
    """
    return cast("list[Any]", fc_add_messages(left, right))


def test_type_discriminators_match() -> None:
    """SAME (COMPAT §1): the ``type`` discriminator values are identical."""
    assert LCSystemMessage("s").type == FCSystemMessage("s").type == "system"
    assert LCHumanMessage("h").type == FCHumanMessage("h").type == "human"
    assert LCAIMessage("a").type == FCAIMessage("a").type == "ai"
    assert (
        LCToolMessage("t", tool_call_id="c").type
        == FCToolMessage("t", tool_call_id="c").type
        == "tool"
    )
    # LangChain v1 renamed chunk discriminators to the class names; freechain
    # follows v1 (COMPAT §1).
    assert LCAIMessageChunk(content="c").type == FCAIMessageChunk("c").type == "AIMessageChunk"


def test_add_messages_core_semantics_match() -> None:
    """SAME (Q42 / COMPAT §1): append, same-id replacement, auto-id and
    ``RemoveMessage`` deletion behave identically on both sides (freechain
    reuses freegraph's reducer; LangGraph upstream is the behaviour anchor).
    """
    # append without id + automatic id assignment
    lc_out = _lc_add([], [LCHumanMessage("one")])
    fc_out = _fc_add([], [FCHumanMessage("one")])
    assert [m.content for m in lc_out] == [m.content for m in fc_out] == ["one"]
    assert lc_out[0].id is not None
    assert fc_out[0].id is not None

    # same-id replacement (later wins)
    lc_a, lc_b = LCHumanMessage("first"), LCHumanMessage("second")
    lc_a.id = lc_b.id = "shared"
    fc_a, fc_b = FCHumanMessage("first"), FCHumanMessage("second")
    fc_a.id = fc_b.id = "shared"
    lc_rep = _lc_add([], [lc_a, lc_b])
    fc_rep = _fc_add([], [fc_a, fc_b])
    assert [m.content for m in lc_rep] == [m.content for m in fc_rep] == ["second"]

    # RemoveMessage deletion
    lc_h = LCHumanMessage("gone")
    fc_h = FCHumanMessage("gone")
    lc_h.id = fc_h.id = "del-me"
    assert _lc_add([lc_h], [LCRemoveMessage(id="del-me")]) == []
    assert _fc_add([fc_h], [FCRemoveMessage(id="del-me")]) == []


def test_serialization_round_trip_fidelity_match() -> None:
    """SAME (COMPAT §1): ``message_to_dict`` / ``messages_from_dict`` round
    trips preserve content / tool_calls / usage_metadata / artifact / status
    on both sides.
    """
    tool_calls = [{"id": "c1", "name": "f", "args": {"x": 1}}]
    usage = {"input_tokens": 1, "output_tokens": 2, "total_tokens": 3}

    lc_back = lc_messages_from_dict(
        [lc_message_to_dict(LCAIMessage("a", tool_calls=tool_calls, usage_metadata=usage))]
    )[0]
    fc_back = fc_messages_from_dict(
        [fc_message_to_dict(FCAIMessage("a", tool_calls=tool_calls, usage_metadata=usage))]
    )[0]
    assert isinstance(lc_back, LCAIMessage)
    assert isinstance(fc_back, FCAIMessage)
    assert lc_back.content == fc_back.content == "a"
    assert lc_back.tool_calls == fc_back.tool_calls
    assert lc_back.usage_metadata == fc_back.usage_metadata

    lc_t = LCToolMessage("out", tool_call_id="c1", status="success", artifact={"k": 1})
    fc_t = FCToolMessage("out", tool_call_id="c1", status="success", artifact={"k": 1})
    lc_tb = lc_messages_from_dict([lc_message_to_dict(lc_t)])[0]
    fc_tb = fc_messages_from_dict([fc_message_to_dict(fc_t)])[0]
    assert isinstance(lc_tb, LCToolMessage)
    assert isinstance(fc_tb, FCToolMessage)
    assert lc_tb.artifact == fc_tb.artifact == {"k": 1}
    assert lc_tb.status == fc_tb.status == "success"


def test_dict_envelope_and_core_data_keys_match() -> None:
    """SAME (COMPAT §1): the serialisation envelope ``{"type", "data"}`` is
    isomorphic and the core message types expose identical ``data`` key sets.
    (Cross-readability of the two formats is a compatibility *observation*,
    not a cross-package promise — it is deliberately not asserted here.)
    """
    cases: list[tuple[Any, Any]] = [
        (LCSystemMessage("s"), FCSystemMessage("s")),
        (LCHumanMessage("h"), FCHumanMessage("h")),
        (LCAIMessage("a"), FCAIMessage("a")),
        (LCToolMessage("t", tool_call_id="c"), FCToolMessage("t", tool_call_id="c")),
    ]
    for lc_msg, fc_msg in cases:
        lc_d = lc_message_to_dict(lc_msg)
        fc_d = fc_message_to_dict(fc_msg)
        assert set(lc_d) == set(fc_d) == {"type", "data"}
        assert lc_d["type"] == fc_d["type"]
        assert set(lc_d["data"]) == set(fc_d["data"])


def test_chunk_dict_chunk_position_diff_registered() -> None:
    """DIFF (COMPAT §1 chunk / aggregate rows): LangChain v1 ``AIMessageChunk``
    dicts carry ``chunk_position``; freechain does not (registered deviation —
    v1 advanced streaming semantics are out of M1 scope).
    """
    lc_d = lc_message_to_dict(LCAIMessageChunk(content="c"))
    fc_d = fc_message_to_dict(FCAIMessageChunk("c"))
    assert "chunk_position" in lc_d["data"]
    assert "chunk_position" not in fc_d["data"]
    assert set(fc_d["data"]) < set(lc_d["data"])


def test_message_id_assignment_timing_diff_registered() -> None:
    """DIFF (COMPAT §1 id-timing row): LangChain assigns ``lc_<uuid>`` ids
    eagerly at construction; freechain leaves ``id=None`` until the
    ``add_messages`` reducer assigns it in place.  After the reducer both
    sides have ids (formats may differ; not compared).
    """
    lc_id = LCHumanMessage("x").id
    assert isinstance(lc_id, str)
    assert lc_id.startswith("lc_")
    assert FCHumanMessage("x").id is None
    assert fc_add_messages([], [FCHumanMessage("y")])[0].id is not None


def test_convert_to_messages_dict_input_match() -> None:
    """SAME (COMPAT §1): dict / tuple input normalisation produces identical
    types and content on both sides.
    """
    payload: list[Any] = [{"type": "human", "content": "d1"}, ("ai", "d2")]
    lc_out = cast("list[Any]", lc_convert_to_messages(payload))
    fc_out = cast("list[Any]", fc_convert_to_messages(payload))
    assert [(m.type, m.content) for m in lc_out] == [("human", "d1"), ("ai", "d2")]
    assert [(m.type, m.content) for m in fc_out] == [(m.type, m.content) for m in lc_out]


def test_trim_messages_last_strategy_match() -> None:
    """SAME (COMPAT §1 trim common subset): with ``max_tokens=2`` and
    ``token_counter=len`` the ``last`` strategy keeps the same messages on
    both sides (full option surfaces are registered DIFF in COMPAT §1).
    """
    lc_msgs = [LCHumanMessage(f"m{i}") for i in range(1, 5)]
    fc_msgs = [FCHumanMessage(f"m{i}") for i in range(1, 5)]
    lc_out = cast("list[Any]", lc_trim_messages(lc_msgs, max_tokens=2, token_counter=len))
    fc_out = cast("list[Any]", fc_trim_messages(fc_msgs, max_tokens=2, token_counter=len))
    assert [m.content for m in lc_out] == ["m3", "m4"]
    assert [m.content for m in fc_out] == [m.content for m in lc_out]
