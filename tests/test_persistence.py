"""M1 slice-5 contract tests for persistence (AGENTS.md Q38).

Covers ``SqliteSaver`` checkpointing of freechain messages via explicit
``TypeCodec`` registration with stable ``type_id``s, cross-turn memory,
time-travel state history, the unregistered-type failure mode, and basic
interrupt/resume (HITL foundation).
"""

from __future__ import annotations

import sqlite3

import anyio
import pytest
from freegraph.contracts import Checkpointer
from freegraph.graph import END, START, StateGraph
from freegraph.persistence import AsyncSqliteSaver, SqliteSaver

from freechain.agents import AgentState, create_agent
from freechain.chat_models import FakeChatModel
from freechain.messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    SystemMessage,
    ToolMessage,
    ToolMessageChunk,
)
from freechain.persistence import MESSAGE_TYPE_CODECS, register_message_types
from freechain.tools import tool


def _saver() -> Checkpointer:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    # freegraph >= 0.0.7 (B14F1 裁定 19) fixes CheckpointTupleShape to read-only
    # properties, so SqliteSaver statically satisfies Checkpointer without cast.
    return register_message_types(SqliteSaver(conn))


def test_sqlite_savers_satisfy_checkpointer_protocol() -> None:
    """freegraph >= 0.0.7 makes the protocol assignment statically valid."""
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    registered: Checkpointer = register_message_types(SqliteSaver(conn))
    plain: Checkpointer = SqliteSaver(conn)
    async_saver: Checkpointer = AsyncSqliteSaver(conn)
    assert isinstance(registered, SqliteSaver)
    assert isinstance(plain, SqliteSaver)
    assert isinstance(async_saver, AsyncSqliteSaver)


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


def test_codec_type_ids_are_stable() -> None:
    expected = {
        "freechain.message.v1.SystemMessage",
        "freechain.message.v1.HumanMessage",
        "freechain.message.v1.AIMessage",
        "freechain.message.v1.AIMessageChunk",
        "freechain.message.v1.ToolMessage",
        "freechain.message.v1.ToolMessageChunk",
    }
    assert {codec.type_id for codec in MESSAGE_TYPE_CODECS} == expected
    classes = {codec.cls.__name__ for codec in MESSAGE_TYPE_CODECS}
    assert classes == {
        "SystemMessage",
        "HumanMessage",
        "AIMessage",
        "AIMessageChunk",
        "ToolMessage",
        "ToolMessageChunk",
    }


def test_checkpoint_round_trip() -> None:
    model = FakeChatModel([AIMessage(content="persisted answer")])
    agent = create_agent(model, checkpointer=_saver())
    cfg = {"configurable": {"thread_id": "rt"}}
    agent.invoke({"messages": [HumanMessage("hi")]}, config=cfg)

    state = agent.get_state(cfg)
    assert state is not None
    messages = state.values["messages"]
    assert [type(m).__name__ for m in messages] == ["HumanMessage", "AIMessage"]
    assert messages[0].content == "hi"
    assert messages[1].content == "persisted answer"


def test_memory_resumes_across_turns() -> None:
    model = FakeChatModel([AIMessage(content="resp-1"), AIMessage(content="resp-2")])
    agent = create_agent(model, checkpointer=_saver())
    cfg = {"configurable": {"thread_id": "mem"}}

    agent.invoke({"messages": [HumanMessage("q1")]}, config=cfg)
    result = agent.invoke({"messages": [HumanMessage("q2")]}, config=cfg)
    contents = [m.content for m in result["messages"]]
    assert contents == ["q1", "resp-1", "q2", "resp-2"]


def test_fresh_thread_is_independent() -> None:
    model = FakeChatModel([AIMessage(content="a"), AIMessage(content="b")])
    agent = create_agent(model, checkpointer=_saver())

    agent.invoke({"messages": [HumanMessage("t1")]}, config={"configurable": {"thread_id": "x"}})
    result = agent.invoke(
        {"messages": [HumanMessage("t2")]}, config={"configurable": {"thread_id": "y"}}
    )
    # the fresh thread only has its own messages
    assert [m.content for m in result["messages"]] == ["t2", "b"]


def test_time_travel_state_history() -> None:
    model = FakeChatModel([AIMessage(content="r1"), AIMessage(content="r2")])
    agent = create_agent(model, checkpointer=_saver())
    cfg = {"configurable": {"thread_id": "tt"}}
    agent.invoke({"messages": [HumanMessage("q1")]}, config=cfg)
    agent.invoke({"messages": [HumanMessage("q2")]}, config=cfg)

    history = list(agent.get_state_history(cfg))
    # multiple checkpoints exist across the two turns
    assert len(history) >= 2
    # the checkpoint history captures the conversation growing over turns
    counts = [len(snapshot.values["messages"]) for snapshot in history]
    assert max(counts) > min(counts)
    # an earlier point in time had fewer messages than the latest state
    latest = agent.get_state(cfg)
    assert latest is not None
    assert min(counts) < len(latest.values["messages"])


def test_unregistered_type_fails_on_write() -> None:
    # a saver WITHOUT registration cannot persist freechain messages (Q38)
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    plain: Checkpointer = SqliteSaver(conn)
    agent = create_agent(FakeChatModel([AIMessage(content="x")]), checkpointer=plain)
    with pytest.raises(TypeError):
        agent.invoke(
            {"messages": [HumanMessage("hi")]},
            config={"configurable": {"thread_id": "bad"}},
        )


def test_all_message_types_round_trip() -> None:
    every_message = [
        SystemMessage(content="sys"),
        HumanMessage(content="usr"),
        AIMessage(content="ai", tool_calls=[{"id": "c", "name": "t", "args": {}}]),
        AIMessageChunk(content="chunk"),
        ToolMessage(content="tool", tool_call_id="c"),
        ToolMessageChunk(content="tchunk", tool_call_id="c"),
    ]

    def emit_all(state: dict[str, object]) -> dict[str, object]:
        return {"messages": every_message}

    builder = StateGraph(AgentState)
    builder.add_node("emit", emit_all)
    builder.add_edge(START, "emit")
    builder.add_edge("emit", END)
    graph = builder.compile(checkpointer=_saver())

    cfg = {"configurable": {"thread_id": "all"}}
    graph.invoke({"messages": []}, config=cfg)
    state = graph.get_state(cfg)
    assert state is not None
    round_tripped = {(type(m).__name__, m.content) for m in state.values["messages"]}
    assert {
        ("SystemMessage", "sys"),
        ("HumanMessage", "usr"),
        ("AIMessage", "ai"),
        ("AIMessageChunk", "chunk"),
        ("ToolMessage", "tool"),
        ("ToolMessageChunk", "tchunk"),
    }.issubset(round_tripped)


def test_async_saver_registration_inherited() -> None:
    import asyncio

    async def check() -> str:
        saver = AsyncSqliteSaver(sqlite3.connect(":memory:", check_same_thread=False))
        registered = register_message_types(saver)
        return type(registered).__name__

    assert asyncio.run(check()) == "AsyncSqliteSaver"


def test_interrupt_before_tools_pauses_and_resumes() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}]
            ),
            AIMessage(content="sum is 3"),
        ]
    )
    agent = create_agent(model, [add], checkpointer=_saver(), interrupt_before=["tools"])
    cfg = {"configurable": {"thread_id": "hitl"}}

    agent.invoke({"messages": [HumanMessage("1+2")]}, config=cfg)
    paused = agent.get_state(cfg)
    assert paused is not None
    assert paused.next == ("tools",)

    final = agent.invoke(None, config=cfg)
    contents = [m.content for m in final["messages"]]
    assert contents == ["1+2", "", "3", "sum is 3"]
    final_state = agent.get_state(cfg)
    assert final_state is not None
    assert final_state.next == ()


# ---------------------------------------------------------------------------
# P2 hardening: async checkpointing, time-travel replay, interrupt_after
# ---------------------------------------------------------------------------


def test_async_sqlite_saver_checkpoint_round_trip() -> None:
    async def run() -> tuple[list[str], int]:
        conn = sqlite3.connect(":memory:", check_same_thread=False)
        saver = register_message_types(AsyncSqliteSaver(conn))
        model = FakeChatModel([AIMessage(content="async ok")])
        agent = create_agent(model, checkpointer=saver)
        cfg = {"configurable": {"thread_id": "async-rt"}}
        result = await agent.ainvoke({"messages": [HumanMessage("hi")]}, config=cfg)
        state = await agent.aget_state(cfg)
        assert state is not None
        return [m.content for m in result["messages"]], len(state.values["messages"])

    contents, state_count = anyio.run(run)
    assert contents == ["hi", "async ok"]
    assert state_count == 2


def test_time_travel_replay_forks_new_branch() -> None:
    model = FakeChatModel(
        [AIMessage(content="r1"), AIMessage(content="r2"), AIMessage(content="branch")]
    )
    agent = create_agent(model, checkpointer=_saver())
    cfg = {"configurable": {"thread_id": "tt-replay"}}
    agent.invoke({"messages": [HumanMessage("q1")]}, config=cfg)
    agent.invoke({"messages": [HumanMessage("q2")]}, config=cfg)

    history_before = list(agent.get_state_history(cfg))
    earliest = history_before[-1]
    checkpoint_id = earliest.config.configurable.get("checkpoint_id")
    assert checkpoint_id is not None

    replay = agent.invoke(
        {"messages": [HumanMessage("branch")]},
        config={"configurable": {"thread_id": "tt-replay", "checkpoint_id": checkpoint_id}},
    )
    assert [m.content for m in replay["messages"]] == ["q1", "branch", "branch"]

    history_after = list(agent.get_state_history(cfg))
    assert len(history_after) > len(history_before)
    branch_messages = {tuple(m.content for m in s.values["messages"]) for s in history_after}
    assert ("q1", "branch", "branch") in branch_messages


def test_interrupt_after_tools_pauses_and_resumes() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}]
            ),
            AIMessage(content="sum is 3"),
        ]
    )
    agent = create_agent(model, [add], checkpointer=_saver(), interrupt_after=["tools"])
    cfg = {"configurable": {"thread_id": "after-tools"}}
    agent.invoke({"messages": [HumanMessage("1+2")]}, config=cfg)

    paused = agent.get_state(cfg)
    assert paused is not None
    assert paused.next == ("model",)
    tool_msgs = [m for m in paused.values["messages"] if isinstance(m, ToolMessage)]
    assert tool_msgs and tool_msgs[0].content == "3"

    final = agent.invoke(None, config=cfg)
    assert [m.content for m in final["messages"]] == ["1+2", "", "3", "sum is 3"]
    final_state = agent.get_state(cfg)
    assert final_state is not None
    assert final_state.next == ()
