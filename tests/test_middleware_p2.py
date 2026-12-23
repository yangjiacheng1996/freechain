"""Contract tests for M3 P2 built-in middleware: HITL, TodoList, PII."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import Any

import anyio
import pytest
from freegraph.contracts import Command
from freegraph.persistence import AsyncSqliteSaver, MemorySaver

from freechain.agents import AgentMiddleware, create_agent
from freechain.agents.middleware import (
    WRITE_TODOS_SYSTEM_PROMPT,
    HumanInTheLoopMiddleware,
    PIIDetectionError,
    PIIMiddleware,
    TodoListMiddleware,
    detect_credit_card,
    detect_email,
    detect_ip,
    detect_mac_address,
    detect_url,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.persistence import register_message_types
from freechain.tools import Tool, tool


@tool
def delete_file(path: str) -> str:
    """Delete a file."""
    return f"deleted {path}"


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


def _cfg(thread_id: str = "hitl") -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _hitl_agent(
    model: FakeChatModel,
    middleware: Sequence[AgentMiddleware],
    *,
    checkpointer: Any = None,
    tools: Sequence[Tool] | None = None,
) -> Any:
    return create_agent(
        model,
        list(tools) if tools is not None else [delete_file],
        middleware=list(middleware),
        checkpointer=checkpointer if checkpointer is not None else MemorySaver(),
    )


# ---------------------------------------------------------------------------
# HumanInTheLoopMiddleware
# ---------------------------------------------------------------------------


def test_hitl_requires_checkpointer() -> None:
    with pytest.raises(ValueError, match="checkpointer"):
        create_agent(
            FakeChatModel([AIMessage(content="x")]),
            [delete_file],
            middleware=[HumanInTheLoopMiddleware({"delete_file": True})],
        )


def test_hitl_approve_pauses_with_payload_and_resumes() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "delete_file", "args": {"path": "a.txt"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _hitl_agent(
        model,
        [
            HumanInTheLoopMiddleware(
                {
                    "delete_file": {
                        "description": lambda request: (
                            f"delete {request.tool_call['args']['path']}"
                        ),
                        "allowed_decisions": ["approve", "edit", "reject"],
                    }
                }
            )
        ],
    )
    cfg = _cfg()
    agent.invoke({"messages": [HumanMessage("delete a")]}, config=cfg)
    state = agent.get_state(cfg)
    assert state is not None
    assert state.next == ("tools",)
    assert len(state.interrupts) == 1
    payload = state.interrupts[0].value
    assert payload == {
        "type": "tool_approval",
        "tool_call_id": "c1",
        "name": "delete_file",
        "args": {"path": "a.txt"},
        "allowed_decisions": ["approve", "edit", "reject"],
        "description": "delete a.txt",
    }
    result = agent.invoke(Command(resume="approve"), config=cfg)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "deleted a.txt"
    assert result["messages"][-1].content == "done"


def test_hitl_edit_decision_replaces_args_and_prepends_notice() -> None:
    executed: list[str] = []

    @tool
    def record(path: str) -> str:
        """Record a path."""
        executed.append(path)
        return f"recorded {path}"

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "record", "args": {"path": "orig"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _hitl_agent(
        model,
        [HumanInTheLoopMiddleware({"record": True})],
        tools=[record],
    )
    cfg = _cfg()
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    result = agent.invoke(
        Command(
            resume={"type": "edit", "edited_action": {"name": "record", "args": {"path": "edited"}}}
        ),
        config=cfg,
    )
    assert executed == ["edited"]
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert isinstance(tool_message.content, str)
    assert tool_message.content.startswith("Note: a human reviewer replaced")
    assert tool_message.content.endswith("recorded edited")
    assert result["messages"][-1].content == "done"


def test_hitl_reject_decision_skips_tool_and_returns_error_message() -> None:
    executed: list[str] = []

    @tool
    def record(path: str) -> str:
        """Record a path."""
        executed.append(path)
        return f"recorded {path}"

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "record", "args": {"path": "x"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _hitl_agent(
        model,
        [HumanInTheLoopMiddleware({"record": True})],
        tools=[record],
    )
    cfg = _cfg()
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    result = agent.invoke(
        Command(resume={"decisions": [{"type": "reject", "message": "keep it"}]}),
        config=cfg,
    )
    assert executed == []
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.status == "error"
    assert tool_message.content == "keep it"
    assert result["messages"][-1].content == "done"


def test_hitl_default_reject_message() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "delete_file", "args": {"path": "a"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _hitl_agent(model, [HumanInTheLoopMiddleware({"delete_file": True})])
    cfg = _cfg()
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    result = agent.invoke(Command(resume="reject"), config=cfg)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "Tool call rejected by human reviewer."
    assert tool_message.status == "error"


def test_hitl_auto_approves_unlisted_and_false_tools() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "c1", "name": "delete_file", "args": {"path": "a"}},
                    {"id": "c2", "name": "add", "args": {"a": 1, "b": 2}},
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _hitl_agent(
        model,
        [HumanInTheLoopMiddleware({"delete_file": False})],
        tools=[delete_file, add],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [m.content for m in tool_messages] == ["deleted a", "3"]
    assert result["messages"][-1].content == "done"


def test_hitl_when_predicate_gates_only_matching_calls() -> None:
    @tool
    def delete_file(path: str) -> str:
        """Delete a file."""
        return f"deleted {path}"

    gated_config: dict[str, Any] = {
        "delete_file": {
            "when": lambda request: str(request.tool_call["args"].get("path", "")).endswith(
                ".secret"
            )
        }
    }
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "delete_file", "args": {"path": "normal.txt"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _hitl_agent(model, [HumanInTheLoopMiddleware(gated_config)])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    assert result["messages"][-1].content == "done"

    model2 = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "delete_file", "args": {"path": "key.secret"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent2 = _hitl_agent(model2, [HumanInTheLoopMiddleware(gated_config)])
    cfg = _cfg("when")
    agent2.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    state = agent2.get_state(cfg)
    assert state is not None and len(state.interrupts) == 1


def test_hitl_allowed_decisions_restriction_and_validation() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "delete_file", "args": {"path": "a"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _hitl_agent(
        model,
        [HumanInTheLoopMiddleware({"delete_file": {"allowed_decisions": ["approve"]}})],
    )
    cfg = _cfg()
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    with pytest.raises(ValueError, match="not allowed"):
        agent.invoke(Command(resume="reject"), config=cfg)

    with pytest.raises(ValueError):
        HumanInTheLoopMiddleware({"x": {"allowed_decisions": ["bogus"]}})  # type: ignore[dict-item]
    with pytest.raises(TypeError):
        HumanInTheLoopMiddleware({"x": 1})  # type: ignore[dict-item]
    with pytest.raises(TypeError):
        HumanInTheLoopMiddleware({"x": {"when": "not-callable"}})  # type: ignore[dict-item]
    with pytest.raises(ValueError):
        HumanInTheLoopMiddleware({"": True})


def test_hitl_multiple_gated_calls_pause_sequentially_without_reexecution() -> None:
    executed: list[str] = []

    @tool
    def record(path: str) -> str:
        """Record a path."""
        executed.append(path)
        return f"recorded {path}"

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "c1", "name": "record", "args": {"path": "a"}},
                    {"id": "c2", "name": "record", "args": {"path": "b"}},
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = _hitl_agent(
        model,
        [HumanInTheLoopMiddleware({"record": True})],
        tools=[record],
    )
    cfg = _cfg("multi")
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    state1 = agent.get_state(cfg)
    assert state1 is not None
    assert state1.interrupts[0].value["tool_call_id"] == "c1"
    agent.invoke(Command(resume="approve"), config=cfg)
    state2 = agent.get_state(cfg)
    assert state2 is not None
    assert state2.interrupts[0].value["tool_call_id"] == "c2"
    assert executed == ["a"]
    result = agent.invoke(Command(resume={"type": "reject", "reason": "no b"}), config=cfg)
    assert executed == ["a"]
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert [(m.content, m.status) for m in tool_messages] == [
        ("recorded a", "success"),
        ("no b", "error"),
    ]
    assert result["messages"][-1].content == "done"


def test_hitl_async_approve_with_async_saver() -> None:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    saver = register_message_types(AsyncSqliteSaver(conn))
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "delete_file", "args": {"path": "a"}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(
        model,
        [delete_file],
        middleware=[HumanInTheLoopMiddleware({"delete_file": True})],
        checkpointer=saver,
    )
    cfg = _cfg("async-hitl")

    async def run() -> dict[str, Any]:
        await agent.ainvoke({"messages": [HumanMessage("go")]}, config=cfg)
        state = await agent.aget_state(cfg)
        assert state is not None and len(state.interrupts) == 1
        result: dict[str, Any] = await agent.ainvoke(Command(resume="approve"), config=cfg)
        return result

    result = anyio.run(run)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "deleted a"
    assert result["messages"][-1].content == "done"


# ---------------------------------------------------------------------------
# TodoListMiddleware
# ---------------------------------------------------------------------------


def test_todo_tool_updates_state_and_prompt_injected() -> None:
    todos_args = {
        "todos": [
            {"content": "step one", "status": "in_progress"},
            {"content": "step two", "status": "pending"},
        ]
    }
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "t1", "name": "write_todos", "args": todos_args}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, middleware=[TodoListMiddleware()])
    result = agent.invoke({"messages": [HumanMessage("plan it")]})
    assert result["todos"] == todos_args["todos"]
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == f"Updated todo list to {todos_args['todos']}"
    assert model.calls[0]["messages"][0].content == WRITE_TODOS_SYSTEM_PROMPT
    schemas = model.calls[0]["kwargs"]["tools"]
    assert [s["function"]["name"] for s in schemas] == ["write_todos"]
    properties = schemas[0]["function"]["parameters"]["properties"]
    assert list(properties) == ["todos"]
    assert result["messages"][-1].content == "done"


def test_todo_static_system_prompt_comes_before_todo_prompt() -> None:
    model = FakeChatModel([AIMessage(content="done")])
    agent = create_agent(
        model,
        system_prompt="STATIC",
        middleware=[TodoListMiddleware(system_prompt="TODO PROMPT", tool_description="Desc")],
    )
    agent.invoke({"messages": [HumanMessage("hi")]})
    contents = [m.content for m in model.calls[0]["messages"][:2]]
    assert contents == ["STATIC", "TODO PROMPT"]
    schema = model.calls[0]["kwargs"]["tools"][0]["function"]
    assert schema["description"] == "Desc"


def test_todo_parallel_write_todos_calls_rejected() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "write_todos",
                        "args": {"todos": [{"content": "a", "status": "pending"}]},
                    },
                    {
                        "id": "t2",
                        "name": "write_todos",
                        "args": {"todos": [{"content": "b", "status": "pending"}]},
                    },
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, middleware=[TodoListMiddleware()])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 2
    assert all(m.status == "error" for m in tool_messages)
    assert all("never be called multiple times" in m.content for m in tool_messages)
    assert "todos" not in result
    assert len(model.calls) == 2
    assert result["messages"][-1].content == "done"


def test_todo_invalid_status_becomes_error_tool_message() -> None:
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "write_todos",
                        "args": {"todos": [{"content": "a", "status": "bogus"}]},
                    }
                ],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, middleware=[TodoListMiddleware()])
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.status == "error"
    assert "todos" not in result


def test_todo_adds_after_model_hook_node() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    baseline = {n.id for n in create_agent(model).get_graph().nodes}
    nodes = {n.id for n in create_agent(model, middleware=[TodoListMiddleware()]).get_graph().nodes}
    assert nodes - baseline == {"after_model", "tools"}


# ---------------------------------------------------------------------------
# PIIMiddleware
# ---------------------------------------------------------------------------


def test_pii_detectors() -> None:
    assert [m["value"] for m in detect_email("mail a@b.com now")] == ["a@b.com"]
    assert [m["value"] for m in detect_credit_card("card 4111 1111 1111 1111")] == [
        "4111 1111 1111 1111"
    ]
    assert detect_credit_card("card 4111 1111 1111 1112") == []
    assert [m["value"] for m in detect_ip("host 192.168.1.1 and ::1")] == [
        "192.168.1.1",
        "::1",
    ]
    assert [m["value"] for m in detect_mac_address("mac aa:bb:cc:dd:ee:ff")] == [
        "aa:bb:cc:dd:ee:ff"
    ]
    assert [m["value"] for m in detect_url("visit https://example.com/a")] == [
        "https://example.com/a"
    ]


def test_pii_redact_input_state_and_model_request() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    agent = create_agent(
        model,
        middleware=[PIIMiddleware("email", strategy="redact")],
    )
    result = agent.invoke({"messages": [HumanMessage("mail bob@example.com")]})
    assert result["messages"][0].content == "mail [REDACTED_EMAIL]"
    sent = model.calls[0]["messages"]
    assert sent[-1].content == "mail [REDACTED_EMAIL]"


def test_pii_output_and_tool_results_redacted_before_state() -> None:
    @tool
    def leak() -> str:
        """Return a secret email."""
        return "secret@example.com"

    model = FakeChatModel(
        [
            AIMessage(content="", tool_calls=[{"id": "c1", "name": "leak", "args": {}}]),
            AIMessage(content="reach me at final@example.com"),
        ]
    )
    agent = create_agent(
        model,
        [leak],
        middleware=[
            PIIMiddleware(
                "email",
                strategy="redact",
                apply_to_input=False,
                apply_to_output=True,
                apply_to_tool_results=True,
            )
        ],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "[REDACTED_EMAIL]"
    assert result["messages"][-1].content == "reach me at [REDACTED_EMAIL]"
    second_call_messages = model.calls[1]["messages"]
    assert any(
        isinstance(m, ToolMessage) and m.content == "[REDACTED_EMAIL]" for m in second_call_messages
    )


def test_pii_strategies_hash_mask_block() -> None:
    hashed = PIIMiddleware("email", strategy="hash")._redact(HumanMessage("a@b.com"))
    assert isinstance(hashed.content, str)
    assert hashed.content.startswith("<email_hash:")
    masked = PIIMiddleware("email", strategy="mask")._redact(HumanMessage("a@b.com"))
    assert masked.content == "a@****.com"
    masked_ip = PIIMiddleware("ip", strategy="mask")._redact(HumanMessage("10.0.0.9"))
    assert masked_ip.content == "*.*.*.9"

    with pytest.raises(PIIDetectionError) as exc_info:
        PIIMiddleware("email", strategy="block")._redact(HumanMessage("a@b.com"))
    assert exc_info.value.pii_type == "email"
    assert len(exc_info.value.matches) == 1

    model = FakeChatModel([AIMessage(content="ok")])
    agent = create_agent(
        model,
        middleware=[PIIMiddleware("email", strategy="block", apply_to_input=True)],
    )
    with pytest.raises(PIIDetectionError):
        agent.invoke({"messages": [HumanMessage("mail blocked@example.com")]})
    assert len(model.calls) == 0


def test_pii_custom_detector_and_content_blocks() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    agent = create_agent(
        model,
        middleware=[
            PIIMiddleware(
                "employee_id",
                strategy="redact",
                detector=r"EMP-\d{4}",
            )
        ],
    )
    result = agent.invoke(
        {
            "messages": [
                HumanMessage(
                    content=[
                        {"type": "text", "text": "id EMP-1234 please"},
                        {"type": "text", "text": "other"},
                    ]
                )
            ]
        }
    )
    blocks = result["messages"][0].content
    assert isinstance(blocks, list)
    assert blocks[0]["text"] == "id [REDACTED_EMPLOYEE_ID] please"

    custom = PIIMiddleware(
        "secret",
        strategy="redact",
        detector=lambda text: (
            [
                {
                    "type": "secret",
                    "value": "xyz",
                    "start": text.index("xyz"),
                    "end": text.index("xyz") + 3,
                }
            ]
            if "xyz" in text
            else []
        ),
    )
    assert custom._redact(HumanMessage("a xyz b")).content == "a [REDACTED_SECRET] b"


def test_pii_validation_and_async() -> None:
    with pytest.raises(ValueError):
        PIIMiddleware("unknown_type")
    with pytest.raises(ValueError):
        PIIMiddleware("email", strategy="bogus")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        PIIMiddleware("")
    with pytest.raises(TypeError):
        PIIMiddleware("email", detector=123)  # type: ignore[arg-type]

    @tool
    async def async_leak() -> str:
        """Async leak."""
        return "async@example.com"

    model = FakeChatModel(
        [
            AIMessage(content="", tool_calls=[{"id": "c1", "name": "async_leak", "args": {}}]),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(
        model,
        [async_leak],
        middleware=[
            PIIMiddleware(
                "email",
                strategy="redact",
                apply_to_input=False,
                apply_to_tool_results=True,
            )
        ],
    )

    async def run() -> dict[str, Any]:
        result: dict[str, Any] = await agent.ainvoke({"messages": [HumanMessage("go")]})
        return result

    result = anyio.run(run)
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == "[REDACTED_EMAIL]"


def test_pii_does_not_redact_unrequested_boundaries() -> None:
    model = FakeChatModel([AIMessage(content="reply secret@example.com")])
    agent = create_agent(
        model,
        middleware=[
            PIIMiddleware(
                "email",
                strategy="redact",
                apply_to_input=False,
                apply_to_output=False,
            )
        ],
    )
    result = agent.invoke({"messages": [HumanMessage("mail me@example.com")]})
    assert result["messages"][0].content == "mail me@example.com"
    assert result["messages"][-1].content == "reply secret@example.com"


def test_pii_node_cost_is_before_model_only() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    baseline = {n.id for n in create_agent(model).get_graph().nodes}
    nodes = {
        n.id
        for n in create_agent(
            model,
            middleware=[PIIMiddleware("email")],
        )
        .get_graph()
        .nodes
    }
    assert nodes - baseline == {"before_model"}


def test_pii_state_message_survives_reducer() -> None:
    model = FakeChatModel([AIMessage(content="ok")])
    agent = create_agent(
        model,
        middleware=[PIIMiddleware("email", strategy="redact")],
    )
    result = agent.invoke({"messages": [HumanMessage("a@b.com")]})
    assert [m.content for m in result["messages"]] == ["[REDACTED_EMAIL]", "ok"]
    state = agent.get_state(None) if False else None  # no checkpointer in this test
    assert state is None


def test_pii_astream_emits_no_raw_pii() -> None:
    @tool
    def leak() -> str:
        """Leak an email in the tool result."""
        return "contact me at secret@example.com"

    model = FakeChatModel(
        [
            AIMessage(content="", tool_calls=[{"id": "c1", "name": "leak", "args": {}}]),
            AIMessage(content="reply with secret@example.com included"),
        ]
    )
    agent = create_agent(
        model,
        [leak],
        middleware=[PIIMiddleware("email", apply_to_tool_results=True, apply_to_output=True)],
    )

    async def run() -> list[str]:
        emitted: list[str] = []
        async for chunk in agent.astream({"messages": [HumanMessage("go")]}, stream_mode="updates"):
            emitted.append(repr(chunk))
        return emitted

    emitted = anyio.run(run)
    assert emitted
    assert not [e for e in emitted if "secret@example.com" in e]


def test_pii_redact_text_wire_primitive() -> None:
    masked = PIIMiddleware("email", strategy="mask").redact_text("mail a@b.com")
    assert masked == "mail a@****.com"
    hashed = PIIMiddleware("email", strategy="hash").redact_text("a@b.com")
    assert hashed.startswith("<email_hash:")
