"""Tests for ToolPermissionPolicyMiddleware (strict / smart / loose + memory)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import anyio
import pytest
from freegraph.persistence import MemorySaver

from freechain.agents import create_agent
from freechain.agents.middleware import (
    HumanInTheLoopMiddleware,
    ToolPermissionPolicyMiddleware,
    make_interaction_response,
    resume_with_interaction,
    validate_interaction_request,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.tools import Tool, tool


@tool
def read_doc(path: str = "a.md") -> str:
    """Read a document."""
    return f"read {path}"


@tool
def edit_doc(path: str = "a.md") -> str:
    """Edit a document."""
    return f"edited {path}"


@tool
def destroy(path: str = "x") -> str:
    """Destroy a resource."""
    return f"destroyed {path}"


@tool
async def async_edit(path: str = "a.md") -> str:
    """Edit a document asynchronously."""
    return f"async-edited {path}"


def _cfg(thread_id: str = "perm") -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _call_model(tool_name: str, args: dict[str, Any] | None = None) -> FakeChatModel:
    return FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": tool_name, "args": args or {}}],
            ),
            AIMessage(content="done"),
        ]
    )


def _agent(
    model: FakeChatModel,
    middleware: Sequence[Any],
    tools: Sequence[Tool] | None = None,
) -> Any:
    return create_agent(
        model,
        list(tools) if tools is not None else [read_doc, edit_doc, destroy],
        middleware=list(middleware),
        checkpointer=MemorySaver(),
    )


# ---------------------------------------------------------------------------
# configuration / risk mapping
# ---------------------------------------------------------------------------


def test_config_validation_and_risk_resolution() -> None:
    with pytest.raises(ValueError, match="mode"):
        ToolPermissionPolicyMiddleware(mode="bogus")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="default_risk"):
        ToolPermissionPolicyMiddleware(default_risk="meh")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="risk_levels"):
        ToolPermissionPolicyMiddleware(risk_levels={"x": "extreme"})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="smart mode"):
        ToolPermissionPolicyMiddleware(mode="smart")

    mw = ToolPermissionPolicyMiddleware(
        risk_levels={"read_doc": "read", "edit_*": "write", "destroy*": "high"}
    )
    assert mw.risk_for("read_doc") == "read"
    assert mw.risk_for("edit_doc") == "write"
    assert mw.risk_for("destroy") == "high"
    assert mw.risk_for("unknown_tool") == "high"  # fail-closed default
    assert mw.gated_tool_names([read_doc, edit_doc, destroy]) == ["edit_doc", "destroy"]


# ---------------------------------------------------------------------------
# strict mode
# ---------------------------------------------------------------------------


def test_strict_mode_read_runs_without_interrupt() -> None:
    mw = ToolPermissionPolicyMiddleware(
        risk_levels={"read_doc": "read", "edit_doc": "write", "destroy": "high"}
    )
    agent = _agent(_call_model("read_doc", {"path": "a.md"}), [mw])
    result = agent.invoke({"messages": [HumanMessage("go")]}, config=_cfg("strict-read"))
    messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert messages[-1].content == "read a.md"
    assert result["messages"][-1].content == "done"
    assert agent.get_state(_cfg("strict-read")).interrupts == ()


def test_strict_mode_write_and_high_interrupt_with_protocol_payload() -> None:
    risk_levels: dict[str, Any] = {"read_doc": "read", "edit_doc": "write", "destroy": "high"}
    for tool_name, expected_risk in (("edit_doc", "write"), ("destroy", "high")):
        mw = ToolPermissionPolicyMiddleware(risk_levels=risk_levels)
        agent = _agent(_call_model(tool_name, {"path": "a.md"}), [mw])
        cfg = _cfg(f"strict-{tool_name}")
        agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
        state = agent.get_state(cfg)
        assert len(state.interrupts) == 1
        payload = state.interrupts[0].value
        validate_interaction_request(payload)
        assert payload["kind"] == "tool_approval"
        assert payload["version"] == 1
        assert payload["metadata"]["tool_name"] == tool_name
        assert payload["metadata"]["risk"] == expected_risk
        assert payload["metadata"]["mode"] == "strict"
        assert payload["metadata"]["args"] == {"path": "a.md"}
        assert payload["metadata"]["tool_call_id"] == "c1"
        question = payload["questions"][0]
        assert question["id"] == "decision"
        assert question["type"] == "single_select"
        assert [o["value"] for o in question["options"]] == [
            "approve",
            "approve_session",
            "reject",
            "reject_session",
        ]
        response = make_interaction_response(payload, answers={"decision": "approve"})
        result = agent.invoke(resume_with_interaction(response), config=cfg)
        tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
        assert (
            tool_message.content == f"{'edited' if tool_name == 'edit_doc' else 'destroyed'} a.md"
        )
        assert result["messages"][-1].content == "done"


def test_strict_mode_reject_returns_error_tool_message() -> None:
    mw = ToolPermissionPolicyMiddleware(risk_levels={"destroy": "high"})
    agent = _agent(_call_model("destroy", {"path": "x"}), [mw])
    cfg = _cfg("strict-reject")
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    response = make_interaction_response(payload, answers={"decision": "reject"})
    result = agent.invoke(resume_with_interaction(response), config=cfg)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.status == "error"
    assert "rejected" in tool_message.content
    assert result["messages"][-1].content == "done"


def test_strict_mode_remember_choices_false_hides_session_options() -> None:
    mw = ToolPermissionPolicyMiddleware(risk_levels={"destroy": "high"}, remember_choices=False)
    agent = _agent(_call_model("destroy"), [mw])
    cfg = _cfg("no-remember")
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    options = [o["value"] for o in payload["questions"][0]["options"]]
    assert options == ["approve", "reject"]
    bad = {
        "version": 1,
        "id": payload["id"],
        "cancelled": False,
        "answers": {"decision": "approve_session"},
    }
    with pytest.raises(ValueError, match="invalid"):
        agent.invoke(resume_with_interaction(bad), config=cfg)


# ---------------------------------------------------------------------------
# loose mode
# ---------------------------------------------------------------------------


def test_loose_mode_runs_everything_without_interrupt() -> None:
    mw = ToolPermissionPolicyMiddleware(mode="loose")
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "c1", "name": "destroy", "args": {"path": "x"}}]
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _agent(model, [mw])
    cfg = _cfg("loose")
    result = agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "destroyed x"
    assert agent.get_state(cfg).interrupts == ()


# ---------------------------------------------------------------------------
# session memory
# ---------------------------------------------------------------------------


def test_session_memory_allow_persists_and_isolates_threads() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "c1", "name": "destroy", "args": {"path": "a"}}]
            ),
            AIMessage(content="done1"),
            AIMessage(
                content="", tool_calls=[{"id": "c2", "name": "destroy", "args": {"path": "b"}}]
            ),
            AIMessage(content="done2"),
            AIMessage(
                content="", tool_calls=[{"id": "c3", "name": "destroy", "args": {"path": "c"}}]
            ),
            AIMessage(content="done3"),
            AIMessage(
                content="", tool_calls=[{"id": "c4", "name": "destroy", "args": {"path": "d"}}]
            ),
            AIMessage(content="done4"),
        ]
    )
    mw = ToolPermissionPolicyMiddleware(risk_levels={"destroy": "high"})
    agent = _agent(model, [mw])
    cfg = _cfg("memory")
    agent.invoke({"messages": [HumanMessage("go1")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    response = make_interaction_response(payload, answers={"decision": "approve_session"})
    result = agent.invoke(resume_with_interaction(response), config=cfg)
    assert result["tool_permission_memory"] == {"destroy": "allow"}

    # same thread: the remembered allow skips the approval interrupt
    result2 = agent.invoke({"messages": [HumanMessage("go2")]}, config=cfg)
    tool_messages = [m for m in result2["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages[-1].content == "destroyed b"
    assert agent.get_state(cfg).interrupts == ()

    # a different thread has its own state: memory does not leak
    other = _cfg("memory-other")
    agent.invoke({"messages": [HumanMessage("go3")]}, config=other)
    other_state = agent.get_state(other)
    assert len(other_state.interrupts) == 1
    other_payload = other_state.interrupts[0].value
    agent.invoke(
        resume_with_interaction(
            make_interaction_response(other_payload, answers={"decision": "reject"})
        ),
        config=other,
    )

    # resetting session memory re-enables the approval interrupt
    agent.update_state(cfg, mw.reset_session_memory())
    agent.invoke({"messages": [HumanMessage("go4")]}, config=cfg)
    assert len(agent.get_state(cfg).interrupts) == 1
    assert agent.get_state(cfg).values["tool_permission_memory"] == {}


def test_session_memory_reject_session() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="", tool_calls=[{"id": "c1", "name": "destroy", "args": {"path": "a"}}]
            ),
            AIMessage(content="done1"),
            AIMessage(
                content="", tool_calls=[{"id": "c2", "name": "destroy", "args": {"path": "b"}}]
            ),
            AIMessage(content="done2"),
        ]
    )
    mw = ToolPermissionPolicyMiddleware(risk_levels={"destroy": "high"})
    agent = _agent(model, [mw])
    cfg = _cfg("memory-reject")
    agent.invoke({"messages": [HumanMessage("go1")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    response = make_interaction_response(payload, answers={"decision": "reject_session"})
    result = agent.invoke(resume_with_interaction(response), config=cfg)
    assert result["tool_permission_memory"] == {"destroy": "deny"}
    # remembered deny short-circuits with an error message, no interrupt
    result2 = agent.invoke({"messages": [HumanMessage("go2")]}, config=cfg)
    tool_messages = [m for m in result2["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages[-1].status == "error"
    assert "remembered deny" in tool_messages[-1].content
    assert agent.get_state(cfg).interrupts == ()


# ---------------------------------------------------------------------------
# smart mode
# ---------------------------------------------------------------------------


def test_smart_mode_model_approve_and_reject() -> None:
    decision = FakeChatModel([AIMessage(content="APPROVE: safe edit")])
    mw = ToolPermissionPolicyMiddleware(
        mode="smart", risk_levels={"edit_doc": "write"}, decision_model=decision
    )
    agent = _agent(_call_model("edit_doc", {"path": "a.md"}), [mw])
    cfg = _cfg("smart-approve")
    result = agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "edited a.md"
    assert agent.get_state(cfg).interrupts == ()

    decision2 = FakeChatModel([AIMessage(content="REJECT: too risky")])
    mw2 = ToolPermissionPolicyMiddleware(
        mode="smart", risk_levels={"edit_doc": "write"}, decision_model=decision2
    )
    agent2 = _agent(_call_model("edit_doc", {"path": "a.md"}), [mw2])
    cfg2 = _cfg("smart-reject")
    result2 = agent2.invoke({"messages": [HumanMessage("go")]}, config=cfg2)
    tool_message2 = next(m for m in result2["messages"] if isinstance(m, ToolMessage))
    assert tool_message2.status == "error"
    assert "rejected by permission policy" in tool_message2.content
    assert agent2.get_state(cfg2).interrupts == ()


def test_smart_mode_unclear_or_failed_decision_fails_closed_to_human() -> None:
    # unrecognized model answer -> escalate to human approval
    decision = FakeChatModel([AIMessage(content="I am not sure, maybe later")])
    mw = ToolPermissionPolicyMiddleware(
        mode="smart", risk_levels={"edit_doc": "write"}, decision_model=decision
    )
    agent = _agent(_call_model("edit_doc", {"path": "a.md"}), [mw])
    cfg = _cfg("smart-uncertain")
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    state = agent.get_state(cfg)
    assert len(state.interrupts) == 1
    payload = state.interrupts[0].value
    validate_interaction_request(payload)
    assert "escalating to human" in payload["metadata"]["reason"]
    response = make_interaction_response(payload, answers={"decision": "approve"})
    result = agent.invoke(resume_with_interaction(response), config=cfg)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "edited a.md"

    # decision model raising -> escalate to human approval
    broken = FakeChatModel([])
    mw2 = ToolPermissionPolicyMiddleware(
        mode="smart", risk_levels={"edit_doc": "write"}, decision_model=broken
    )
    agent2 = _agent(_call_model("edit_doc", {"path": "a.md"}), [mw2])
    cfg2 = _cfg("smart-broken")
    agent2.invoke({"messages": [HumanMessage("go")]}, config=cfg2)
    payload2 = agent2.get_state(cfg2).interrupts[0].value
    assert "decision model failed" in payload2["metadata"]["reason"]


def test_smart_mode_decision_callback_variants() -> None:
    def approve(request: Any, risk: Any) -> str:
        return "APPROVE callback ok"

    def reject(request: Any, risk: Any) -> str:
        return "REJECT callback no"

    def broken(request: Any, risk: Any) -> str:
        raise RuntimeError("boom")

    def unclear(request: Any, risk: Any) -> None:
        return None

    mw_approve = ToolPermissionPolicyMiddleware(
        mode="smart", risk_levels={"edit_doc": "write"}, decision_callback=approve
    )
    result = _agent(_call_model("edit_doc", {"path": "a.md"}), [mw_approve]).invoke(
        {"messages": [HumanMessage("go")]}, config=_cfg("cb-approve")
    )
    assert any(
        isinstance(m, ToolMessage) and m.content == "edited a.md" for m in result["messages"]
    )

    mw_reject = ToolPermissionPolicyMiddleware(
        mode="smart", risk_levels={"edit_doc": "write"}, decision_callback=reject
    )
    result2 = _agent(_call_model("edit_doc", {"path": "a.md"}), [mw_reject]).invoke(
        {"messages": [HumanMessage("go")]}, config=_cfg("cb-reject")
    )
    tool_message = next(m for m in result2["messages"] if isinstance(m, ToolMessage))
    assert tool_message.status == "error"

    for index, callback in enumerate((broken, unclear)):
        mw = ToolPermissionPolicyMiddleware(
            mode="smart", risk_levels={"edit_doc": "write"}, decision_callback=callback
        )
        agent = _agent(_call_model("edit_doc", {"path": "a.md"}), [mw])
        cfg = _cfg(f"cb-escalate-{index}")
        agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
        assert len(agent.get_state(cfg).interrupts) == 1


# ---------------------------------------------------------------------------
# decision events
# ---------------------------------------------------------------------------


def test_decision_event_emitted_via_stream_writer() -> None:
    events: list[dict[str, Any]] = []

    class _Runtime:
        stream_writer = staticmethod(events.append)

    ToolPermissionPolicyMiddleware._emit(
        _Runtime(),  # type: ignore[arg-type]
        tool="edit_doc",
        risk="write",
        decision="allow",
        source="model",
        reason="safe edit",
    )
    assert events == [
        {
            "type": "tool_permission.decision",
            "tool": "edit_doc",
            "risk": "write",
            "decision": "allow",
            "source": "model",
            "reason": "safe edit",
        }
    ]


# ---------------------------------------------------------------------------
# async path
# ---------------------------------------------------------------------------


def test_async_strict_interrupt_and_resume() -> None:
    async def run() -> Any:
        model = FakeChatModel(
            [
                AIMessage(
                    content="",
                    tool_calls=[{"id": "c1", "name": "async_edit", "args": {"path": "a.md"}}],
                ),
                AIMessage(content="done"),
            ]
        )
        mw = ToolPermissionPolicyMiddleware(risk_levels={"async_edit": "write"})
        agent = create_agent(model, [async_edit], middleware=[mw], checkpointer=MemorySaver())
        cfg = _cfg("async-strict")
        await agent.ainvoke({"messages": [HumanMessage("go")]}, config=cfg)
        state = await agent.aget_state(cfg)
        assert len(state.interrupts) == 1
        payload = state.interrupts[0].value
        response = make_interaction_response(payload, answers={"decision": "approve"})
        return await agent.ainvoke(resume_with_interaction(response), config=cfg)

    result = anyio.run(run)
    messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert messages[-1].content == "async-edited a.md"


def test_async_smart_mode_approve() -> None:
    async def run() -> Any:
        decision = FakeChatModel([AIMessage(content="APPROVE async ok")])
        model = FakeChatModel(
            [
                AIMessage(
                    content="",
                    tool_calls=[{"id": "c1", "name": "async_edit", "args": {"path": "a.md"}}],
                ),
                AIMessage(content="done"),
            ]
        )
        mw = ToolPermissionPolicyMiddleware(
            mode="smart", risk_levels={"async_edit": "write"}, decision_model=decision
        )
        agent = create_agent(model, [async_edit], middleware=[mw], checkpointer=MemorySaver())
        return await agent.ainvoke({"messages": [HumanMessage("go")]}, config=_cfg("async-smart"))

    result = anyio.run(run)
    messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert messages[-1].content == "async-edited a.md"


# ---------------------------------------------------------------------------
# HITL coexistence / conflict detection
# ---------------------------------------------------------------------------


def test_conflict_with_hitl_fails_fast() -> None:
    policy = ToolPermissionPolicyMiddleware(risk_levels={"destroy": "high"})
    hitl = HumanInTheLoopMiddleware({"destroy": True})
    with pytest.raises(ValueError, match="both gate"):
        create_agent(
            _call_model("destroy"),
            [destroy],
            middleware=[policy, hitl],
            checkpointer=MemorySaver(),
        )


def test_hitl_and_policy_coexist_when_not_overlapping() -> None:
    policy = ToolPermissionPolicyMiddleware(risk_levels={"destroy": "read"})
    hitl = HumanInTheLoopMiddleware({"destroy": True})
    agent = create_agent(
        _call_model("destroy"),
        [destroy],
        middleware=[policy, hitl],
        checkpointer=MemorySaver(),
    )
    cfg = _cfg("coexist")
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    state = agent.get_state(cfg)
    # HITL payload (frozen legacy contract), not the generic protocol
    assert state.interrupts[0].value["type"] == "tool_approval"
    assert state.interrupts[0].value["tool_call_id"] == "c1"

    # loose policy never gates anything -> always compatible with HITL
    loose = ToolPermissionPolicyMiddleware(mode="loose")
    create_agent(
        _call_model("destroy"),
        [destroy],
        middleware=[loose, HumanInTheLoopMiddleware({"destroy": True})],
        checkpointer=MemorySaver(),
    )

    # HITL opts out via False -> no overlap with policy gating
    opt_out = HumanInTheLoopMiddleware({"destroy": False})
    create_agent(
        _call_model("destroy"),
        [destroy],
        middleware=[ToolPermissionPolicyMiddleware(risk_levels={"destroy": "high"}), opt_out],
        checkpointer=MemorySaver(),
    )
