"""Contract tests for M3 P5: MCP adapter, Skills adapter, harness factory."""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from freegraph.contracts import Store
from freegraph.persistence import InMemoryStore
from pydantic import ValidationError

from freechain.agents import (
    DefaultGoalReviewer,
    create_agent,
    create_harness_agent,
)
from freechain.agents.middleware import (
    HttpMcpTransport,
    McpClient,
    McpError,
    MCPToolAdapter,
    McpTransportError,
    Skill,
    SkillsAdapter,
    StdioTransport,
    SubAgentSpec,
)
from freechain.chat_models import FakeChatModel
from freechain.messages import AIMessage, HumanMessage, ToolMessage
from freechain.tools import ToolException


def _store() -> Store:
    return cast(Store, InMemoryStore())


def _running(transport: StdioTransport) -> bool:
    return transport.running


class FakeMcpTransport:
    """In-process MCP JSON-RPC server for tests."""

    def __init__(
        self,
        tools: list[dict[str, Any]] | None = None,
        *,
        pages: dict[str | None, dict[str, Any]] | None = None,
        call_result: Any | None = None,
        call_error: dict[str, Any] | None = None,
        init_error: dict[str, Any] | None = None,
    ) -> None:
        self.tools = tools or []
        self.pages = pages
        self.call_result = call_result
        self.call_error = call_error
        self.init_error = init_error
        self.requests: list[tuple[str, Mapping[str, Any] | None]] = []
        self.notifications: list[str] = []
        self.closed = False
        self.calls: list[tuple[str, Mapping[str, Any]]] = []

    def request(
        self, method: str, params: Mapping[str, Any] | None, request_id: int
    ) -> Mapping[str, Any]:
        self.requests.append((method, params))
        if method == "initialize":
            if self.init_error is not None:
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": self.init_error,
                }
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "fake", "version": "1"},
                },
            }
        if method == "tools/list":
            if self.pages is not None:
                cursor = (params or {}).get("cursor")
                return {"jsonrpc": "2.0", "id": request_id, "result": self.pages.get(cursor, {})}
            return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": self.tools}}
        if method == "tools/call":
            assert params is not None
            self.calls.append((str(params["name"]), params["arguments"]))
            if self.call_error is not None:
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": self.call_error,
                }
            result = self.call_result
            if result is None:
                args = params["arguments"]
                result = {"content": [{"type": "text", "text": json.dumps(args)}]}
            return {"jsonrpc": "2.0", "id": request_id, "result": result}
        raise AssertionError(f"unexpected method {method}")

    def notify(self, method: str, params: Mapping[str, Any] | None = None) -> None:
        self.notifications.append(method)

    def close(self) -> None:
        self.closed = True


def _add_tool_schema() -> dict[str, Any]:
    return {
        "name": "add",
        "description": "Add two integers",
        "inputSchema": {
            "type": "object",
            "properties": {
                "a": {"type": "integer", "description": "first"},
                "b": {"type": "integer"},
            },
            "required": ["a", "b"],
        },
    }


# ---------------------------------------------------------------------------
# MCP adapter
# ---------------------------------------------------------------------------


def test_mcp_adapter_lazy_listing_and_agent_integration() -> None:
    transport = FakeMcpTransport([_add_tool_schema()])
    adapter = MCPToolAdapter(transport=transport)
    assert transport.requests == []
    tools = adapter.tools()
    assert [t.name for t in tools] == ["add"]
    assert tools[0].description == "Add two integers"
    assert [m for m, _ in transport.requests] == ["initialize", "tools/list"]
    assert transport.notifications == ["notifications/initialized"]
    schema = tools[0].tool_schema()["function"]["parameters"]
    assert schema["required"] == ["a", "b"]
    assert schema["properties"]["a"]["type"] == "integer"

    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "add", "args": {"a": 2, "b": 3}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, tools, goal_reviewer=DefaultGoalReviewer())
    result = agent.invoke({"messages": [HumanMessage("calc")]})
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.content == '{"a": 2, "b": 3}'
    assert transport.calls == [("add", {"a": 2, "b": 3})]
    assert result["messages"][-1].content == "done"


def test_mcp_schema_conversion_nested_enum_optional_defaults() -> None:
    schema = {
        "name": "complex",
        "description": "Complex schema",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["fast", "safe"]},
                "nested": {
                    "type": "object",
                    "properties": {
                        "ids": {"type": "array", "items": {"type": "integer"}},
                        "flag": {"type": "boolean"},
                    },
                    "required": ["ids"],
                },
                "note": {"type": "string", "default": "none"},
                "extra": {"anyOf": [{"type": "number"}, {"type": "null"}]},
            },
            "required": ["mode", "nested"],
        },
    }
    transport = FakeMcpTransport([schema])
    tool = MCPToolAdapter(transport=transport).tools()[0]
    result = tool.invoke(
        {
            "mode": "fast",
            "nested": {"ids": [1, 2], "flag": True},
            "note": "hi",
            "extra": 1.5,
        }
    )
    assert json.loads(result) == {
        "mode": "fast",
        "nested": {"ids": [1, 2], "flag": True},
        "note": "hi",
        "extra": 1.5,
    }
    with pytest.raises(ValidationError):
        tool.invoke({"mode": "bogus", "nested": {"ids": [1]}})


def test_mcp_pagination_cache_and_refresh() -> None:
    pages: dict[str | None, dict[str, Any]] = {
        None: {"tools": [{"name": "a", "inputSchema": {"type": "object"}}], "nextCursor": "p2"},
        "p2": {"tools": [{"name": "b", "inputSchema": {"type": "object"}}]},
    }
    transport = FakeMcpTransport(pages=pages)
    adapter = MCPToolAdapter(transport=transport)
    assert [t.name for t in adapter.tools()] == ["a", "b"]
    transport.requests.clear()
    # cached: no extra tools/list call
    assert [t.name for t in adapter.tools()] == ["a", "b"]
    assert transport.requests == []

    transport.pages = {
        None: {"tools": [{"name": "c", "inputSchema": {"type": "object"}}]},
    }
    assert [t.name for t in adapter.refresh()] == ["c"]
    assert [t.name for t in adapter.tools()] == ["c"]


def test_mcp_protocol_errors_and_tool_is_error() -> None:
    transport = FakeMcpTransport(
        [_add_tool_schema()],
        call_error={"code": -32601, "message": "method missing", "data": {"x": 1}},
    )
    adapter = MCPToolAdapter(transport=transport)
    tool = adapter.tools()[0]
    with pytest.raises(McpError) as exc_info:
        tool.invoke({"a": 1, "b": 2})
    assert exc_info.value.code == -32601
    assert exc_info.value.data == {"x": 1}

    # protocol error surfaces in an agent as an error ToolMessage
    model = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "add", "args": {"a": 1, "b": 2}}],
            ),
            AIMessage(content="done"),
        ]
    )
    agent = create_agent(model, [tool], goal_reviewer=DefaultGoalReviewer())
    result = agent.invoke({"messages": [HumanMessage("go")]})
    tool_message = next(m for m in result["messages"] if isinstance(m, ToolMessage))
    assert tool_message.status == "error"
    assert "method missing" in str(tool_message.content)

    error_transport = FakeMcpTransport(
        [_add_tool_schema()],
        call_result={
            "content": [{"type": "text", "text": "bad input"}],
            "isError": True,
        },
    )
    error_tool = MCPToolAdapter(transport=error_transport).tools()[0]
    with pytest.raises(ToolException, match="bad input"):
        error_tool.invoke({"a": 1, "b": 2})

    init_fail = FakeMcpTransport(init_error={"code": 1, "message": "init denied"})
    with pytest.raises(McpError, match="init denied"):
        MCPToolAdapter(transport=init_fail).tools()


def test_mcp_validation_prefix_duplicates_and_errors() -> None:
    transport = FakeMcpTransport([_add_tool_schema()])
    adapter = MCPToolAdapter(transport=transport, name_prefix="srv_")
    assert [t.name for t in adapter.tools()] == ["srv_add"]
    adapter.close()
    assert transport.closed is True

    dup = FakeMcpTransport([_add_tool_schema(), _add_tool_schema()])
    with pytest.raises(ValueError, match="duplicate MCP tool"):
        MCPToolAdapter(transport=dup).tools()
    bad = FakeMcpTransport([{"description": "no name"}])
    with pytest.raises(McpError, match="missing a valid name"):
        MCPToolAdapter(transport=bad).tools()

    with pytest.raises(ValueError):
        MCPToolAdapter()
    with pytest.raises(ValueError):
        MCPToolAdapter(client=McpClient(transport), transport=transport)
    with pytest.raises(ValueError):
        StdioTransport([])
    with pytest.raises(ValueError):
        HttpMcpTransport("ftp://example.com")


def test_mcp_http_transport_json_sse_and_lazy_requests() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "id" not in body:
            return httpx.Response(202)
        seen.append(body)
        method = body["method"]
        if method == "initialize":
            result: Any = {"protocolVersion": "2025-03-26", "capabilities": {}}
        elif method == "tools/list":
            result = {
                "tools": [
                    {
                        "name": "ping",
                        "description": "Ping server",
                        "inputSchema": {"type": "object", "properties": {}},
                    }
                ]
            }
        elif method == "tools/call":
            result = {"content": [{"type": "text", "text": "pong"}]}
        else:
            result = {}
        if method == "tools/call":
            payload = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result})
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text=f"event: message\ndata: {payload}\n\n",
            )
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})

    transport = HttpMcpTransport(
        "https://mcp.example/rpc",
        headers={"X-Test": "1"},
        http_transport=httpx.MockTransport(handler),
    )
    adapter = MCPToolAdapter(transport=transport)
    assert seen == []
    tools = adapter.tools()
    assert [t.name for t in tools] == ["ping"]
    assert seen[0]["method"] == "initialize"
    assert tools[0].invoke({}) == "pong"
    adapter.close()

    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="server down")

    bad_http = HttpMcpTransport(
        "https://mcp.example/rpc", http_transport=httpx.MockTransport(failing)
    )
    with pytest.raises(McpTransportError, match="500"):
        MCPToolAdapter(transport=bad_http).tools()


def test_mcp_stdio_transport_lazy_process_and_errors(tmp_path: Path) -> None:
    script = tmp_path / "server.py"
    script.write_text(
        """
import json, sys
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    if "id" not in msg:
        continue
    method = msg["method"]
    params = msg.get("params", {})
    if method == "initialize":
        result = {"protocolVersion": "2025-03-26", "capabilities": {}}
    elif method == "tools/list":
        result = {"tools": [{"name": "echo", "description": "Echo",
                             "inputSchema": {"type": "object",
                                             "properties": {"text": {"type": "string"}},
                                             "required": ["text"]}}]}
    elif method == "tools/call":
        if params["name"] == "bad":
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"],
                "error": {"code": 7, "message": "bad tool"}}) + "\\n")
            sys.stdout.flush()
            continue
        result = {"content": [{"type": "text", "text": "echo:" + params["arguments"]["text"]}]}
    else:
        result = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}) + "\\n")
    sys.stdout.flush()
""",
        encoding="utf-8",
    )
    transport = StdioTransport([sys.executable, str(script)])
    adapter = MCPToolAdapter(transport=transport)
    assert _running(transport) is False
    tools = adapter.tools()
    assert _running(transport) is True
    assert [t.name for t in tools] == ["echo"]
    assert tools[0].invoke({"text": "hi"}) == "echo:hi"
    with pytest.raises(McpError, match="bad tool"):
        adapter.client.call_tool("bad", {})
    adapter.close()
    assert _running(transport) is False


# ---------------------------------------------------------------------------
# Skills adapter
# ---------------------------------------------------------------------------


def _write_skill(root: Path, folder: str, name: str, description: str, body: str) -> None:
    directory = root / folder
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n{body}\n",
        encoding="utf-8",
    )


def test_skills_adapter_tools_and_loader(tmp_path: Path) -> None:
    _write_skill(tmp_path, "math", "my-math", "do math", "Use add.")
    adapter = SkillsAdapter(tmp_path, tool_prefix="skill_")
    tools = adapter.tools()
    assert [t.name for t in tools] == ["skill_my-math"]
    assert tools[0].description == "do math"
    assert tools[0].invoke({}) == "Use add."
    loader = adapter.loader_tool()
    assert loader.invoke({"name": "my-math"}) == "Use add."
    with pytest.raises(ToolException, match="not found"):
        loader.invoke({"name": "missing"})


def test_skills_adapter_hot_reload_and_custom_loader(tmp_path: Path) -> None:
    _write_skill(tmp_path, "a", "alpha", "first", "body one")
    adapter = SkillsAdapter(tmp_path)
    assert [t.invoke({}) for t in adapter.tools()] == ["body one"]
    _write_skill(tmp_path, "b", "beta", "second", "body two")
    assert [t.name for t in adapter.tools()] == ["alpha", "beta"]

    hot = {"skills": [Skill(name="one", description="d", body="b1", path=tmp_path, root=tmp_path)]}
    dynamic = SkillsAdapter(lambda: hot["skills"])
    assert [t.invoke({}) for t in dynamic.tools()] == ["b1"]
    hot["skills"].append(
        Skill(name="two", description="d2", body="b2", path=tmp_path, root=tmp_path)
    )
    assert [t.name for t in dynamic.tools()] == ["one", "two"]

    bad = SkillsAdapter(lambda: ["not a skill"])  # type: ignore[list-item]
    with pytest.raises(TypeError, match="Skill"):
        bad.load_skills()
    dup = SkillsAdapter(
        lambda: [
            Skill(name="x", description="", body="1", path=tmp_path, root=tmp_path),
            Skill(name="x", description="", body="2", path=tmp_path, root=tmp_path),
        ]
    )
    with pytest.raises(ValueError, match="duplicate"):
        dup.load_skills()

    with pytest.raises(ValueError, match="skill directory not found"):
        SkillsAdapter(tmp_path / "missing")


# ---------------------------------------------------------------------------
# Harness factory
# ---------------------------------------------------------------------------


def _tool_names(model: FakeChatModel) -> list[str]:
    return [s["function"]["name"] for s in model.calls[0]["kwargs"].get("tools", [])]


def test_harness_factory_defaults_and_root_path(tmp_path: Path) -> None:
    model = FakeChatModel([AIMessage(content="done")])
    agent = create_harness_agent(model, goal_reviewer=DefaultGoalReviewer())
    agent.invoke({"messages": [HumanMessage("hi")]})
    assert _tool_names(model) == ["write_todos"]

    model2 = FakeChatModel([AIMessage(content="done")])
    agent2 = create_harness_agent(model2, root_path=tmp_path, goal_reviewer=DefaultGoalReviewer())
    agent2.invoke({"messages": [HumanMessage("hi")]})
    assert set(_tool_names(model2)) == {
        "write_todos",
        "glob_search",
        "grep_search",
        "ls",
        "read_file",
        "write_file",
        "edit_file",
        "delete_file",
        "move_file",
        "apply_patch",
    }

    model3 = FakeChatModel([AIMessage(content="done")])
    agent3 = create_harness_agent(
        model3,
        root_path=tmp_path,
        todo=False,
        file_search=False,
        read_only_filesystem=True,
        goal_reviewer=DefaultGoalReviewer(),
    )
    agent3.invoke({"messages": [HumanMessage("hi")]})
    assert set(_tool_names(model3)) == {"ls", "read_file"}


def test_harness_factory_opt_in_components_and_kwargs(tmp_path: Path) -> None:
    _write_skill(tmp_path, "s", "skill_a", "desc", "body")
    store = _store()
    model = FakeChatModel([AIMessage(content="done")])
    sub_spec = SubAgentSpec(name="helper", description="helps", model=FakeChatModel([]))
    agent = create_harness_agent(
        model,
        root_path=None,
        todo=False,
        skills_dirs=[tmp_path],
        subagents=[sub_spec],
        memory_namespace=("custom",),
        store=store,
        system_prompt="HARNESS",
        goal_reviewer=DefaultGoalReviewer(),
    )
    agent.invoke({"messages": [HumanMessage("hi")]})
    names = set(_tool_names(model))
    assert names == {
        "load_skill",
        "task",
        "read_memory",
        "search_memories",
        "write_memory",
        "delete_memory",
    }
    assert model.calls[0]["messages"][0].content == "HARNESS"


def test_harness_factory_appends_user_middleware_and_read_only_memory() -> None:
    from freechain.agents.middleware import PIIMiddleware

    store = _store()
    model = FakeChatModel([AIMessage(content="done")])
    agent = create_harness_agent(
        model,
        todo=True,
        memory_namespace="notes",
        read_only_memory=True,
        middleware=[PIIMiddleware("email", strategy="redact")],
        store=store,
        goal_reviewer=DefaultGoalReviewer(),
    )
    result = agent.invoke({"messages": [HumanMessage("mail a@b.com")]})
    assert result["messages"][0].content == "mail [REDACTED_EMAIL]"
    names = set(_tool_names(model))
    assert "read_memory" in names and "write_memory" not in names
