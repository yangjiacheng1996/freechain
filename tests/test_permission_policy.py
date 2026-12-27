"""Tests for PermissionPolicyMiddleware (0.1.4 rule engine + interaction)."""

from __future__ import annotations

import importlib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import anyio
import pytest
from freegraph.contracts import Runtime
from freegraph.persistence import MemorySaver

from freechain.agents import create_agent
from freechain.agents.middleware import (
    FilesystemMiddleware,
    HumanInTheLoopMiddleware,
    PermissionAssessment,
    PermissionPolicyMiddleware,
    PermissionRule,
    ToolCallRequest,
    default_analyzers,
    make_interaction_response,
    resume_with_interaction,
    validate_interaction_request,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.tools import Tool, ToolMiddlewareError, tool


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
def mystery() -> str:
    """A tool with no dedicated analyzer."""
    return "mystery-result"


@tool
async def async_edit(path: str = "a.md") -> str:
    """Edit a document asynchronously."""
    return f"async-edited {path}"


def _cfg(thread_id: str = "perm") -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _call(tool_name: str, args: dict[str, Any] | None = None, call_id: str = "c1") -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"id": call_id, "name": tool_name, "args": args or {}}],
    )


def _model(*calls: Any) -> FakeChatModel:
    return FakeChatModel(list(calls))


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


def _path_analyzer(
    action: str,
    *,
    irreversible: bool = False,
    boundary: bool = False,
) -> Callable[[ToolCallRequest], PermissionAssessment]:
    def analyze(request: ToolCallRequest) -> PermissionAssessment:
        raw = request.tool_call.get("args")
        args = raw if isinstance(raw, dict) else {}
        path = args.get("path", "a.md")
        if not isinstance(path, str) or not path:
            return PermissionAssessment(action=action, resources=("*",), known=False)
        return PermissionAssessment(
            action=action,
            resources=("/" + path.lstrip("/"),),
            boundary=boundary,
            irreversible=irreversible,
            known=True,
        )

    return analyze


def _tool_messages(result: dict[str, Any]) -> list[ToolMessage]:
    return [message for message in result["messages"] if isinstance(message, ToolMessage)]


# ---------------------------------------------------------------------------
# symbols / configuration
# ---------------------------------------------------------------------------


def test_old_symbols_and_module_removed() -> None:
    import freechain.agents.middleware as middleware

    for name in (
        "ToolPermissionPolicyMiddleware",
        "DecisionCallback",
        "RiskLevel",
        "PermissionMode",
        "ToolPermissionState",
    ):
        assert not hasattr(middleware, name)
        assert name not in middleware.__all__
    for name in (
        "PermissionPolicyMiddleware",
        "PermissionRule",
        "PermissionAssessment",
        "PermissionDecision",
        "PermissionEngine",
        "evaluate_permission",
        "match_pattern",
        "ToolAnalyzer",
        "ShellAnalyzer",
        "default_analyzers",
    ):
        assert hasattr(middleware, name)
        assert name in middleware.__all__
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("freechain.agents.middleware.tool_permission")


def test_configuration_validation() -> None:
    with pytest.raises(ValueError, match="default_effect"):
        PermissionPolicyMiddleware(default_effect="bogus")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="guardrails"):
        PermissionPolicyMiddleware(guardrails=["allow read *"])
    with pytest.raises(ValueError, match="either 'analyzers' or 'shell_analyzer'"):
        PermissionPolicyMiddleware(
            analyzers={}, shell_analyzer=lambda command: PermissionAssessment("shell")
        )
    with pytest.raises(ValueError, match="keys"):
        PermissionPolicyMiddleware(analyzers={"": _path_analyzer("read")})
    with pytest.raises(ValueError, match="callable"):
        PermissionPolicyMiddleware(analyzers={"x": "nope"})  # type: ignore[dict-item]
    with pytest.raises(TypeError, match="mapping"):
        PermissionPolicyMiddleware(analyzers=[("x", _path_analyzer("read"))])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="fallback_analyzer"):
        PermissionPolicyMiddleware(fallback_analyzer=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="on_save_rules"):
        PermissionPolicyMiddleware(on_save_rules=1)  # type: ignore[arg-type]

    mw = PermissionPolicyMiddleware()
    assert mw.requires_checkpointer is True
    assert mw.per_call_tools is True
    assert mw.state_schema is None
    assert set(mw.analyzers) == set(default_analyzers())
    assert mw.fallback_analyzer is None
    assert mw.allow_always is True

    custom = {"read_doc": _path_analyzer("read")}
    replaced = PermissionPolicyMiddleware(analyzers=custom)
    assert set(replaced.analyzers) == {"read_doc"}


def test_requires_checkpointer() -> None:
    with pytest.raises(ValueError, match="checkpointer"):
        create_agent(
            FakeChatModel([]),
            [read_doc],
            middleware=[PermissionPolicyMiddleware()],
        )


# ---------------------------------------------------------------------------
# allow / deny / default ask
# ---------------------------------------------------------------------------


def test_allow_rule_runs_without_interrupt_and_no_state_memory() -> None:
    mw = PermissionPolicyMiddleware(
        ["allow read /*"], analyzers={"read_doc": _path_analyzer("read")}
    )
    cfg = _cfg("allow")
    agent = _agent(_model(_call("read_doc", {"path": "a.md"}), AIMessage("done")), [mw])
    result = agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    tool_message = _tool_messages(result)[-1]
    assert tool_message.content == "read a.md"
    assert result["messages"][-1].content == "done"
    state = agent.get_state(cfg)
    assert state.interrupts == ()
    assert "tool_permission_memory" not in state.values


def test_deny_rule_returns_error_message_and_does_not_execute() -> None:
    calls: list[str] = []

    @tool
    def tracked_edit(path: str = "a.md") -> str:
        """Record that the tool ran."""
        calls.append(path)
        return f"edited {path}"

    mw = PermissionPolicyMiddleware(
        ["deny write /*"], analyzers={"tracked_edit": _path_analyzer("write")}
    )
    agent = _agent(
        _model(_call("tracked_edit", {"path": "a.md"}), AIMessage("done")),
        [mw],
        tools=[tracked_edit],
    )
    cfg = _cfg("deny")
    result = agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    assert calls == []
    tool_message = _tool_messages(result)[-1]
    assert tool_message.status == "error"
    assert isinstance(tool_message.content, str)
    assert tool_message.content.startswith("Tool call rejected by permission policy:")
    assert "deny" in tool_message.content
    assert result["messages"][-1].content == "done"
    assert agent.get_state(cfg).interrupts == ()


def test_default_ask_unknown_tool_payload_and_approve() -> None:
    mw = PermissionPolicyMiddleware(analyzers={"read_doc": _path_analyzer("read")})
    cfg = _cfg("default-ask")
    agent = _agent(_model(_call("destroy", {"path": "x"}), AIMessage("done")), [mw])
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    state = agent.get_state(cfg)
    assert len(state.interrupts) == 1
    payload = state.interrupts[0].value
    validate_interaction_request(payload)
    assert payload["kind"] == "tool_approval"
    assert payload["id"] == "perm-c1"
    assert payload["title"] == "Approve tool call: destroy"
    metadata = payload["metadata"]
    assert metadata["tool_name"] == "destroy"
    assert metadata["tool_call_id"] == "c1"
    assert metadata["action"] == "destroy"
    assert metadata["resources"] == ["*"]
    assert metadata["boundary"] is False
    assert metadata["irreversible"] is False
    assert metadata["known"] is False
    assert "default effect is ask" in metadata["reason"]
    assert metadata["allowed_decisions"] == ["approve", "reject"]
    assert metadata["save_rules"] == []
    question = payload["questions"][0]
    assert question["id"] == "decision"
    assert question["type"] == "single_select"
    assert [option["value"] for option in question["options"]] == ["approve", "reject"]
    assert [option["label"] for option in question["options"]] == ["Allow once", "Reject"]
    assert question["allow_custom"] is False

    response = make_interaction_response(payload, answers={"decision": "approve"})
    result = agent.invoke(resume_with_interaction(response), config=cfg)
    assert _tool_messages(result)[-1].content == "destroyed x"
    assert result["messages"][-1].content == "done"
    assert agent.get_state(cfg).interrupts == ()


# ---------------------------------------------------------------------------
# always / saving narrow rules
# ---------------------------------------------------------------------------


def test_always_saves_narrow_rules_and_applies_to_later_calls() -> None:
    saved: list[tuple[tuple[PermissionRule, ...], PermissionAssessment]] = []

    def on_save(rules: tuple[PermissionRule, ...], assessment: PermissionAssessment) -> None:
        saved.append((rules, assessment))

    mw = PermissionPolicyMiddleware(
        analyzers={"edit_doc": _path_analyzer("write")},
        on_save_rules=on_save,
    )
    cfg = _cfg("always")
    agent = _agent(
        _model(
            _call("edit_doc", {"path": "a.md"}, "c1"),
            AIMessage("done1"),
            _call("edit_doc", {"path": "a.md"}, "c2"),
            AIMessage("done2"),
        ),
        [mw],
    )
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    metadata = payload["metadata"]
    assert metadata["action"] == "write"
    assert metadata["resources"] == ["/a.md"]
    assert metadata["allowed_decisions"] == ["approve", "always", "reject"]
    assert metadata["save_rules"] == [{"action": "write", "resource": "/a.md", "effect": "allow"}]
    question = payload["questions"][0]
    assert [option["value"] for option in question["options"]] == [
        "approve",
        "always",
        "reject",
    ]
    assert "Always allow write on /a.md" in question["options"][1]["label"]

    response = make_interaction_response(payload, answers={"decision": "always"})
    result = agent.invoke(resume_with_interaction(response), config=cfg)
    assert _tool_messages(result)[-1].content == "edited a.md"
    assert result["messages"][-1].content == "done1"

    assert len(saved) == 1
    saved_rules, assessment = saved[0]
    assert saved_rules == (PermissionRule("write", "/a.md", "allow"),)
    assert assessment.action == "write"
    assert assessment.resources == ("/a.md",)
    assert PermissionRule("write", "/a.md", "allow") in mw.engine.rules
    assert "tool_permission_memory" not in agent.get_state(cfg).values

    # the saved narrow rule auto-allows the matching second call (no interrupt)
    result2 = agent.invoke({"messages": [HumanMessage("again")]}, config=cfg)
    assert result2["messages"][-1].content == "done2"
    assert len(_tool_messages(result2)) == 2
    assert all(message.status != "error" for message in _tool_messages(result2))
    assert agent.get_state(cfg).interrupts == ()


def test_allow_always_false_hides_always_option() -> None:
    mw = PermissionPolicyMiddleware(
        analyzers={"edit_doc": _path_analyzer("write")},
        allow_always=False,
    )
    cfg = _cfg("no-always")
    agent = _agent(_model(_call("edit_doc", {"path": "a.md"})), [mw])
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    assert payload["metadata"]["allowed_decisions"] == ["approve", "reject"]
    assert payload["metadata"]["save_rules"] == [
        {"action": "write", "resource": "/a.md", "effect": "allow"}
    ]
    assert [option["value"] for option in payload["questions"][0]["options"]] == [
        "approve",
        "reject",
    ]
    bad = {
        "version": 1,
        "id": payload["id"],
        "cancelled": False,
        "answers": {"decision": "always"},
    }
    with pytest.raises(ValueError, match="invalid"):
        agent.invoke(resume_with_interaction(bad), config=cfg)


def test_on_save_rules_exception_propagates() -> None:
    def on_save(rules: tuple[PermissionRule, ...], assessment: PermissionAssessment) -> None:
        raise RuntimeError("disk full")

    mw = PermissionPolicyMiddleware(
        analyzers={"edit_doc": _path_analyzer("write")},
        on_save_rules=on_save,
    )
    cfg = _cfg("save-error")
    agent = _agent(_model(_call("edit_doc", {"path": "a.md"})), [mw])
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    response = make_interaction_response(payload, answers={"decision": "always"})
    with pytest.raises(ToolMiddlewareError, match="disk full") as excinfo:
        agent.invoke(resume_with_interaction(response), config=cfg)
    assert isinstance(excinfo.value.__cause__, RuntimeError)
    assert PermissionRule("write", "/a.md", "allow") in mw.engine.rules


# ---------------------------------------------------------------------------
# irreversible / guardrails / known / boundary
# ---------------------------------------------------------------------------


def test_irreversible_cannot_be_auto_allowed_or_always_allowed() -> None:
    calls: list[str] = []

    @tool
    def tracked_delete(path: str = "x") -> str:
        """Record a delete."""
        calls.append(path)
        return f"deleted {path}"

    mw = PermissionPolicyMiddleware(
        ["allow delete /*"],
        analyzers={"tracked_delete": _path_analyzer("delete", irreversible=True)},
    )
    cfg = _cfg("irreversible")
    agent = _agent(
        _model(_call("tracked_delete", {"path": "x"}), AIMessage("done")),
        [mw],
        tools=[tracked_delete],
    )
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    metadata = payload["metadata"]
    assert metadata["action"] == "delete"
    assert metadata["irreversible"] is True
    assert "irreversible" in metadata["reason"]
    assert metadata["allowed_decisions"] == ["approve", "reject"]
    assert metadata["save_rules"] == []
    assert [option["value"] for option in payload["questions"][0]["options"]] == [
        "approve",
        "reject",
    ]
    response = make_interaction_response(payload, answers={"decision": "approve"})
    result = agent.invoke(resume_with_interaction(response), config=cfg)
    assert calls == ["x"]
    assert _tool_messages(result)[-1].content == "deleted x"
    assert result["messages"][-1].content == "done"


def test_guardrails_tighten_and_block_always() -> None:
    calls: list[str] = []

    @tool
    def tracked_write(path: str = "a.txt") -> str:
        """Record a write."""
        calls.append(path)
        return f"wrote {path}"

    # deny guardrail overrides an allow rule
    deny_mw = PermissionPolicyMiddleware(
        ["allow write /*"],
        guardrails=["deny write /protected/*"],
        analyzers={"tracked_write": _path_analyzer("write")},
    )
    agent = _agent(
        _model(_call("tracked_write", {"path": "/protected/a"}), AIMessage("done")),
        [deny_mw],
        tools=[tracked_write],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]}, config=_cfg("guardrail-deny"))
    assert calls == []
    message = _tool_messages(result)[-1]
    assert message.status == "error"
    assert "guardrail" in message.content
    assert result["messages"][-1].content == "done"

    # ask guardrail overrides an allow rule and disables "always"
    ask_mw = PermissionPolicyMiddleware(
        ["allow write /*"],
        guardrails=["ask write *"],
        analyzers={"tracked_write": _path_analyzer("write")},
    )
    cfg = _cfg("guardrail-ask")
    agent2 = _agent(
        _model(_call("tracked_write", {"path": "a.txt"}), AIMessage("done")),
        [ask_mw],
        tools=[tracked_write],
    )
    agent2.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    payload = agent2.get_state(cfg).interrupts[0].value
    assert "guardrail" in payload["metadata"]["reason"]
    assert payload["metadata"]["allowed_decisions"] == ["approve", "reject"]
    assert payload["metadata"]["save_rules"] == []
    response = make_interaction_response(payload, answers={"decision": "approve"})
    result2 = agent2.invoke(resume_with_interaction(response), config=cfg)
    assert calls == ["a.txt"]
    assert _tool_messages(result2)[-1].content == "wrote a.txt"
    assert result2["messages"][-1].content == "done"


def test_known_false_needs_explicit_allow_rule_and_boundary_is_reported() -> None:
    allow_mw = PermissionPolicyMiddleware(["allow mystery *"])
    result = _agent(
        _model(_call("mystery"), AIMessage("done")), [allow_mw], tools=[mystery]
    ).invoke({"messages": [HumanMessage("go")]})
    assert _tool_messages(result)[-1].content == "mystery-result"
    assert result["messages"][-1].content == "done"

    deny_mw = PermissionPolicyMiddleware(["deny mystery *"])
    agent = _agent(_model(_call("mystery"), AIMessage("done")), [deny_mw], tools=[mystery])
    cfg = _cfg("known-deny")
    denied = agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    message = _tool_messages(denied)[-1]
    assert message.status == "error"
    assert "rejected by permission policy" in message.content
    assert agent.get_state(cfg).interrupts == ()

    boundary_mw = PermissionPolicyMiddleware(
        analyzers={"edit_doc": _path_analyzer("write", boundary=True)}
    )
    boundary_agent = _agent(_model(_call("edit_doc", {"path": "a.md"})), [boundary_mw])
    boundary_cfg = _cfg("boundary")
    boundary_agent.invoke({"messages": [HumanMessage("go")]}, config=boundary_cfg)
    payload = boundary_agent.get_state(boundary_cfg).interrupts[0].value
    assert payload["metadata"]["boundary"] is True
    assert payload["metadata"]["known"] is True
    assert payload["metadata"]["allowed_decisions"] == ["approve", "always", "reject"]


def test_unknown_narrow_resource_with_default_allow_interrupts_without_always() -> None:
    def unknown_narrow(request: ToolCallRequest) -> PermissionAssessment:
        return PermissionAssessment(action="read", resources=("/some/path",), known=False)

    mw = PermissionPolicyMiddleware(
        default_effect="allow",
        analyzers={"read_doc": unknown_narrow},
    )
    cfg = _cfg("unknown-narrow")
    agent = _agent(_model(_call("read_doc", {"path": "a.md"}), AIMessage("done")), [mw])
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    state = agent.get_state(cfg)
    assert len(state.interrupts) == 1  # default_effect="allow" must not auto-allow unknown
    payload = state.interrupts[0].value
    metadata = payload["metadata"]
    assert metadata["known"] is False
    assert metadata["resources"] == ["/some/path"]
    assert metadata["allowed_decisions"] == ["approve", "reject"]
    assert metadata["save_rules"] == []
    assert "default effect 'allow' does not apply" in metadata["reason"]
    response = make_interaction_response(payload, answers={"decision": "approve"})
    result = agent.invoke(resume_with_interaction(response), config=cfg)
    assert _tool_messages(result)[-1].content == "read a.md"
    assert result["messages"][-1].content == "done"


def test_fallback_analyzer_used_for_unmapped_tools() -> None:
    def fallback(request: ToolCallRequest) -> PermissionAssessment:
        return PermissionAssessment(action="read", resources=("/fallback.txt",), known=True)

    mw = PermissionPolicyMiddleware(
        ["allow read /fallback.txt"],
        analyzers={},
        fallback_analyzer=fallback,
    )
    agent = _agent(_model(_call("mystery"), AIMessage("done")), [mw], tools=[mystery])
    cfg = _cfg("fallback")
    result = agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    assert _tool_messages(result)[-1].content == "mystery-result"
    assert result["messages"][-1].content == "done"
    assert agent.get_state(cfg).interrupts == ()


# ---------------------------------------------------------------------------
# reject / cancel / invalid resume
# ---------------------------------------------------------------------------


def test_reject_cancel_and_invalid_resume() -> None:
    calls: list[str] = []

    @tool
    def tracked_edit(path: str = "a.md") -> str:
        """Record an edit."""
        calls.append(path)
        return f"edited {path}"

    def make_agent(thread: str) -> Any:
        mw = PermissionPolicyMiddleware(analyzers={"tracked_edit": _path_analyzer("write")})
        return _agent(
            _model(_call("tracked_edit", {"path": "a.md"}), AIMessage("done")),
            [mw],
            tools=[tracked_edit],
        ), thread

    agent, thread = make_agent("reject")
    cfg = _cfg(thread)
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    payload = agent.get_state(cfg).interrupts[0].value
    response = make_interaction_response(payload, answers={"decision": "reject"})
    result = agent.invoke(resume_with_interaction(response), config=cfg)
    assert calls == []
    message = _tool_messages(result)[-1]
    assert message.status == "error"
    assert message.content == "Tool call rejected by the user."
    assert result["messages"][-1].content == "done"

    cancel_agent, cancel_thread = make_agent("cancel")
    cfg2 = _cfg(cancel_thread)
    cancel_agent.invoke({"messages": [HumanMessage("go")]}, config=cfg2)
    payload2 = cancel_agent.get_state(cfg2).interrupts[0].value
    cancelled = make_interaction_response(payload2, cancelled=True)
    result2 = cancel_agent.invoke(resume_with_interaction(cancelled), config=cfg2)
    assert _tool_messages(result2)[-1].content == ("Tool call approval was cancelled by the user.")
    assert calls == []

    invalid_agent, invalid_thread = make_agent("invalid")
    cfg3 = _cfg(invalid_thread)
    invalid_agent.invoke({"messages": [HumanMessage("go")]}, config=cfg3)
    payload3 = invalid_agent.get_state(cfg3).interrupts[0].value
    # "always" is valid here (saveable), but a custom-unallowed answer is not
    bad = {
        "version": 1,
        "id": payload3["id"],
        "cancelled": False,
        "answers": {"decision": "maybe"},
    }
    with pytest.raises(ValueError, match="invalid"):
        invalid_agent.invoke(resume_with_interaction(bad), config=cfg3)


# ---------------------------------------------------------------------------
# batching / per-call isolation
# ---------------------------------------------------------------------------


def test_batch_tool_calls_interrupt_one_at_a_time() -> None:
    calls: list[str] = []

    @tool
    def tracked_edit(path: str = "a.md") -> str:
        """Record an edit."""
        calls.append(path)
        return f"edited {path}"

    mw = PermissionPolicyMiddleware(analyzers={"tracked_edit": _path_analyzer("write")})
    model = _model(
        AIMessage(
            content="",
            tool_calls=[
                {"id": "c1", "name": "tracked_edit", "args": {"path": "a.md"}},
                {"id": "c2", "name": "tracked_edit", "args": {"path": "b.md"}},
            ],
        ),
        AIMessage("done"),
    )
    agent = _agent(model, [mw], tools=[tracked_edit])
    cfg = _cfg("batch")
    agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    state = agent.get_state(cfg)
    assert len(state.interrupts) == 1
    payload1 = state.interrupts[0].value
    assert payload1["metadata"]["tool_call_id"] == "c1"
    assert payload1["metadata"]["resources"] == ["/a.md"]
    agent.invoke(
        resume_with_interaction(
            make_interaction_response(payload1, answers={"decision": "approve"})
        ),
        config=cfg,
    )
    state2 = agent.get_state(cfg)
    assert len(state2.interrupts) == 1
    payload2 = state2.interrupts[0].value
    assert payload2["metadata"]["tool_call_id"] == "c2"
    assert payload2["metadata"]["resources"] == ["/b.md"]
    result = agent.invoke(
        resume_with_interaction(
            make_interaction_response(payload2, answers={"decision": "approve"})
        ),
        config=cfg,
    )
    assert calls == ["a.md", "b.md"]
    contents = [message.content for message in _tool_messages(result)]
    assert contents == ["edited a.md", "edited b.md"]
    assert result["messages"][-1].content == "done"


# ---------------------------------------------------------------------------
# shell / filesystem integration
# ---------------------------------------------------------------------------


def test_shell_analyzer_hook_and_default_unknown() -> None:
    seen: list[str] = []

    def classify(command: str) -> PermissionAssessment:
        seen.append(command)
        head = command.split()[0]
        return PermissionAssessment(action="shell", resources=(head,), known=True)

    @tool
    def run_command(command: str) -> str:
        """Fake shell tool."""
        return f"ran {command}"

    mw = PermissionPolicyMiddleware(["allow shell echo"], shell_analyzer=classify)
    cfg = _cfg("shell-allow")
    agent = _agent(
        _model(_call("run_command", {"command": "echo hi"}), AIMessage("done")),
        [mw],
        tools=[run_command],
    )
    result = agent.invoke({"messages": [HumanMessage("go")]}, config=cfg)
    assert _tool_messages(result)[-1].content == "ran echo hi"
    assert result["messages"][-1].content == "done"
    assert seen == ["echo hi"]
    assert agent.get_state(cfg).interrupts == ()

    ask_cfg = _cfg("shell-ask")
    agent2 = _agent(
        _model(_call("run_command", {"command": "rm -rf /"}), AIMessage("done")),
        [mw],
        tools=[run_command],
    )
    agent2.invoke({"messages": [HumanMessage("go")]}, config=ask_cfg)
    payload = agent2.get_state(ask_cfg).interrupts[0].value
    assert payload["metadata"]["action"] == "shell"
    assert payload["metadata"]["resources"] == ["rm"]
    assert payload["metadata"]["known"] is True

    default_mw = PermissionPolicyMiddleware(["allow shell *"])
    assert default_mw.analyzer_for("run_command") is not None
    default_agent = _agent(
        _model(_call("run_command", {"command": "echo hi"}), AIMessage("done")),
        [default_mw],
        tools=[run_command],
    )
    default_result = default_agent.invoke({"messages": [HumanMessage("go")]})
    assert _tool_messages(default_result)[-1].content == "ran echo hi"


def test_filesystem_middleware_end_to_end(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    fs = FilesystemMiddleware(str(tmp_path))
    policy = PermissionPolicyMiddleware(
        ["allow read /*", "allow delete /*"],
        default_effect="ask",
    )

    read_agent = _agent(
        _model(_call("read_file", {"path": "/a.txt"}), AIMessage("read done")),
        [fs, policy],
        tools=[],
    )
    read_cfg = _cfg("fs-read")
    read_result = read_agent.invoke({"messages": [HumanMessage("go")]}, config=read_cfg)
    assert _tool_messages(read_result)[-1].content == "hello"
    assert read_result["messages"][-1].content == "read done"
    assert read_agent.get_state(read_cfg).interrupts == ()

    write_agent = _agent(
        _model(
            _call("write_file", {"path": "/written.txt", "content": "data"}),
            AIMessage("write done"),
        ),
        [fs, policy],
        tools=[],
    )
    write_cfg = _cfg("fs-write")
    write_agent.invoke({"messages": [HumanMessage("go")]}, config=write_cfg)
    payload = write_agent.get_state(write_cfg).interrupts[0].value
    assert payload["metadata"]["action"] == "write"
    assert payload["metadata"]["resources"] == ["/written.txt"]
    assert payload["metadata"]["known"] is True
    assert payload["metadata"]["boundary"] is False
    assert payload["metadata"]["irreversible"] is False
    assert payload["metadata"]["allowed_decisions"] == ["approve", "always", "reject"]
    response = make_interaction_response(payload, answers={"decision": "approve"})
    write_result = write_agent.invoke(resume_with_interaction(response), config=write_cfg)
    assert (tmp_path / "written.txt").read_text(encoding="utf-8") == "data"
    assert write_result["messages"][-1].content == "write done"

    # delete_file analyzer marks irreversible; explicit allow rule still escalates to ask
    delete_agent = _agent(
        _model(_call("delete_file", {"path": "/a.txt"}), AIMessage("delete done")),
        [fs, policy],
        tools=[],
    )
    delete_cfg = _cfg("fs-delete")
    delete_agent.invoke({"messages": [HumanMessage("go")]}, config=delete_cfg)
    delete_payload = delete_agent.get_state(delete_cfg).interrupts[0].value
    assert delete_payload["metadata"]["action"] == "delete"
    assert delete_payload["metadata"]["resources"] == ["/a.txt"]
    assert delete_payload["metadata"]["irreversible"] is True
    assert delete_payload["metadata"]["allowed_decisions"] == ["approve", "reject"]
    reject = make_interaction_response(delete_payload, answers={"decision": "reject"})
    delete_agent.invoke(resume_with_interaction(reject), config=delete_cfg)
    assert (tmp_path / "a.txt").exists()


# ---------------------------------------------------------------------------
# async agents / async analyzers
# ---------------------------------------------------------------------------


def test_async_agent_awaits_async_analyzer() -> None:
    async def async_analyzer(request: ToolCallRequest) -> PermissionAssessment:
        return PermissionAssessment(action="write", resources=("/a.md",))

    async def run_allow() -> tuple[Any, Any]:
        mw = PermissionPolicyMiddleware(
            ["allow write /a.md"], analyzers={"async_edit": async_analyzer}
        )
        agent = create_agent(
            _model(_call("async_edit", {"path": "a.md"}), AIMessage("done")),
            [async_edit],
            middleware=[mw],
            checkpointer=MemorySaver(),
        )
        cfg = _cfg("async-allow")
        result = await agent.ainvoke({"messages": [HumanMessage("go")]}, config=cfg)
        return result, await agent.aget_state(cfg)

    allow_result, allow_state = anyio.run(run_allow)
    assert _tool_messages(allow_result)[-1].content == "async-edited a.md"
    assert allow_result["messages"][-1].content == "done"
    assert allow_state.interrupts == ()

    async def run_ask() -> Any:
        mw = PermissionPolicyMiddleware(analyzers={"async_edit": async_analyzer})
        agent = create_agent(
            _model(_call("async_edit", {"path": "a.md"}), AIMessage("done")),
            [async_edit],
            middleware=[mw],
            checkpointer=MemorySaver(),
        )
        cfg = _cfg("async-ask")
        await agent.ainvoke({"messages": [HumanMessage("go")]}, config=cfg)
        state = await agent.aget_state(cfg)
        assert len(state.interrupts) == 1
        payload = state.interrupts[0].value
        assert payload["metadata"]["action"] == "write"
        assert payload["metadata"]["resources"] == ["/a.md"]
        response = make_interaction_response(payload, answers={"decision": "approve"})
        return await agent.ainvoke(resume_with_interaction(response), config=cfg)

    ask_result = anyio.run(run_ask)
    assert _tool_messages(ask_result)[-1].content == "async-edited a.md"
    assert ask_result["messages"][-1].content == "done"


def test_sync_agent_rejects_async_analyzer() -> None:
    async def async_analyzer(request: ToolCallRequest) -> PermissionAssessment:
        return PermissionAssessment(action="read", resources=("/a.md",))

    mw = PermissionPolicyMiddleware(analyzers={"read_doc": async_analyzer})
    assert mw.probe_gates_tool("read_doc") is True
    agent = _agent(_model(_call("read_doc", {"path": "a.md"})), [mw])
    with pytest.raises(ToolMiddlewareError, match="asynchronous"):
        agent.invoke({"messages": [HumanMessage("go")]}, config=_cfg("sync-async"))


# ---------------------------------------------------------------------------
# observability events
# ---------------------------------------------------------------------------


def test_decision_events_emitted_on_engine_decisions() -> None:
    mw = PermissionPolicyMiddleware(
        ["allow read /*", "deny write /*"],
        analyzers={
            "read_doc": _path_analyzer("read"),
            "edit_doc": _path_analyzer("write"),
        },
    )
    events: list[dict[str, Any]] = []
    runtime = Runtime(stream_writer=events.append)

    def handler(request: ToolCallRequest) -> ToolMessage:
        return ToolMessage(content="ran", tool_call_id=str(request.tool_call.get("id", "")))

    allow_request = ToolCallRequest(
        tool_call={"id": "c1", "name": "read_doc", "args": {"path": "a.md"}},
        state={},
        runtime=runtime,
    )
    result = mw.wrap_tool_call(allow_request, handler)
    assert isinstance(result, ToolMessage)
    assert result.content == "ran"
    event = events[-1]
    assert event["type"] == "tool_permission.decision"
    assert event["tool"] == "read_doc"
    assert event["action"] == "read"
    assert event["resources"] == ["/a.md"]
    assert event["known"] is True
    assert event["boundary"] is False
    assert event["irreversible"] is False
    assert event["engine_effect"] == "allow"
    assert event["effect"] == "allow"
    assert event["source"] == "rule"
    assert "rule allow" in event["reason"]
    assert event["saved"] is False
    assert "saved_rules" not in event

    deny_request = ToolCallRequest(
        tool_call={"id": "c2", "name": "edit_doc", "args": {"path": "a.md"}},
        state={},
        runtime=runtime,
    )
    denied = mw.wrap_tool_call(deny_request, handler)
    assert isinstance(denied, ToolMessage)
    assert denied.status == "error"
    deny_event = events[-1]
    assert deny_event["engine_effect"] == "deny"
    assert deny_event["effect"] == "deny"
    assert deny_event["source"] == "rule"


def test_human_saved_decision_event_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    mw = PermissionPolicyMiddleware(
        analyzers={"edit_doc": _path_analyzer("write")},
        on_save_rules=lambda rules, assessment: None,
    )
    events: list[dict[str, Any]] = []
    request = ToolCallRequest(
        tool_call={"id": "c1", "name": "edit_doc", "args": {"path": "a.md"}},
        state={},
        runtime=Runtime(stream_writer=events.append),
    )
    captured: dict[str, Any] = {}

    def fake_request_interaction(interaction: dict[str, Any]) -> dict[str, Any]:
        captured["interaction"] = interaction
        return make_interaction_response(interaction, answers={"decision": "always"})

    monkeypatch.setattr(
        "freechain.agents.middleware.permission_policy.request_interaction",
        fake_request_interaction,
    )
    result = mw.wrap_tool_call(
        request, lambda req: ToolMessage(content="edited", tool_call_id="c1")
    )
    assert isinstance(result, ToolMessage)
    assert result.content == "edited"
    assert captured["interaction"]["metadata"]["allowed_decisions"] == [
        "approve",
        "always",
        "reject",
    ]
    event = events[-1]
    assert event["type"] == "tool_permission.decision"
    assert event["tool"] == "edit_doc"
    assert event["action"] == "write"
    assert event["resources"] == ["/a.md"]
    assert event["known"] is True
    assert event["engine_effect"] == "ask"
    assert event["effect"] == "allow"
    assert event["source"] == "human"
    assert event["reason"] == "always"
    assert event["saved"] is True
    assert event["saved_rules"] == [{"action": "write", "resource": "/a.md", "effect": "allow"}]


def test_decision_event_writer_failure_is_swallowed() -> None:
    def broken_writer(event: dict[str, Any]) -> None:
        raise RuntimeError("writer down")

    mw = PermissionPolicyMiddleware(
        ["allow read /*"], analyzers={"read_doc": _path_analyzer("read")}
    )
    request = ToolCallRequest(
        tool_call={"id": "c1", "name": "read_doc", "args": {"path": "a.md"}},
        state={},
        runtime=Runtime(stream_writer=broken_writer),
    )
    result = mw.wrap_tool_call(request, lambda req: ToolMessage(content="ran", tool_call_id="c1"))
    assert isinstance(result, ToolMessage)
    assert result.content == "ran"


# ---------------------------------------------------------------------------
# HITL coexistence / conflict detection
# ---------------------------------------------------------------------------


def test_hitl_conflict_fail_fast_and_resolution() -> None:
    policy = PermissionPolicyMiddleware(analyzers={"read_doc": _path_analyzer("read")})
    hitl = HumanInTheLoopMiddleware(interrupt_on={"read_doc": True})
    with pytest.raises(ValueError, match="both gate") as excinfo:
        create_agent(
            FakeChatModel([]),
            [read_doc, edit_doc],
            middleware=[hitl, policy],
            checkpointer=MemorySaver(),
        )
    assert "read_doc" in str(excinfo.value)

    # explicit allow rule makes the probe allow -> no overlap -> coexist
    allowed_policy = PermissionPolicyMiddleware(
        ["allow read /*"], analyzers={"read_doc": _path_analyzer("read")}
    )
    create_agent(
        FakeChatModel([]),
        [read_doc, edit_doc],
        middleware=[hitl, allowed_policy],
        checkpointer=MemorySaver(),
    )

    # disjoint gating: HITL on read_doc (allowed by policy) / policy gates edit_doc
    disjoint = PermissionPolicyMiddleware(
        ["allow read /*"],
        analyzers={
            "read_doc": _path_analyzer("read"),
            "edit_doc": _path_analyzer("write"),
        },
    )
    create_agent(
        FakeChatModel([]),
        [read_doc, edit_doc],
        middleware=[HumanInTheLoopMiddleware(interrupt_on={"read_doc": True}), disjoint],
        checkpointer=MemorySaver(),
    )

    # HITL explicitly opts out with interrupt_on[name] = False
    create_agent(
        FakeChatModel([]),
        [read_doc],
        middleware=[
            HumanInTheLoopMiddleware(interrupt_on={"read_doc": False}),
            policy,
        ],
        checkpointer=MemorySaver(),
    )

    # async analyzers are conservatively treated as gating during probing
    async def async_analyzer(request: ToolCallRequest) -> PermissionAssessment:
        return PermissionAssessment(action="read", resources=("/a.md",))

    async_policy = PermissionPolicyMiddleware(analyzers={"read_doc": async_analyzer})
    assert async_policy.probe_gates_tool("read_doc") is True
    with pytest.raises(ValueError, match="both gate"):
        create_agent(
            FakeChatModel([]),
            [read_doc],
            middleware=[
                HumanInTheLoopMiddleware(interrupt_on={"read_doc": True}),
                async_policy,
            ],
            checkpointer=MemorySaver(),
        )


def test_probe_gates_tool_uses_analyzer_and_engine() -> None:
    gate = PermissionPolicyMiddleware(analyzers={"read_doc": _path_analyzer("read")})
    assert gate.probe_gates_tool("read_doc") is True
    assert gate.probe_gates_tool("unmapped") is True  # unknown -> default ask
    allow = PermissionPolicyMiddleware(
        ["allow read /*"], analyzers={"read_doc": _path_analyzer("read")}
    )
    assert allow.probe_gates_tool("read_doc") is False
    assert allow.probe_gates_tool("unmapped") is True
