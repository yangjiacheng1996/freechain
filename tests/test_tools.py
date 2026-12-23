"""M1 slice-2 contract tests for the freechain tool system.

These pin the behavior mandated by AGENTS.md Q47-Q56: the minimal Tool
contract, ``@tool`` inference/overrides, signature-derived Pydantic arg schemas,
sync/async invocation, return-value normalization (str / JSON / ToolMessage /
Command / return_direct), error-to-LLM handling, and the tool protocol node.
"""

from __future__ import annotations

import asyncio
import os
from typing import Annotated, Any

import pytest
from freegraph.contracts import Command, Runtime
from pydantic import BaseModel, ValidationError

from freechain.messages import AIMessage, ToolMessage
from freechain.tools import (
    InjectedConfig,
    InjectedContext,
    InjectedState,
    InjectedStore,
    InjectedStreamWriter,
    InjectedToolArg,
    InjectedToolCallId,
    Tool,
    ToolCallRequest,
    ToolException,
    ToolRuntime,
    build_args_schema,
    build_tools_by_name,
    make_atool_node,
    make_tool_node,
    tool,
)
from freechain.tools.node import SyncToolHandler


def _ai(*tool_calls: dict[str, object]) -> AIMessage:
    return AIMessage(content="", tool_calls=list(tool_calls))


# ---------------------------------------------------------------------------
# @tool inference and overrides (Q49)
# ---------------------------------------------------------------------------


def test_tool_infers_name_description_and_schema() -> None:
    @tool
    def multiply(a: int, b: int) -> int:
        """Multiply two integers."""
        return a * b

    assert isinstance(multiply, Tool)
    assert multiply.name == "multiply"
    assert multiply.description == "Multiply two integers."
    params = multiply.tool_schema()["function"]["parameters"]
    assert params["properties"]["a"]["type"] == "integer"
    assert params["required"] == ["a", "b"]


def test_tool_name_override_positional_and_keyword() -> None:
    @tool("add")
    def fn_a(x: int, y: int) -> int:
        """Add."""
        return x + y

    @tool(name="subtract")
    def fn_b(x: int, y: int) -> int:
        """Subtract."""
        return x - y

    assert fn_a.name == "add"
    assert fn_b.name == "subtract"


def test_tool_description_override_wins_over_docstring() -> None:
    @tool(description="Explicit description")
    def fn() -> str:
        """Docstring description."""
        return "x"

    assert fn.description == "Explicit description"


def test_tool_without_docstring_has_empty_description() -> None:
    @tool
    def fn(a: int) -> int:
        return a

    assert fn.description == ""


def test_tool_return_direct_flag() -> None:
    @tool(return_direct=True)
    def fn() -> str:
        """Doc."""
        return "final"

    assert fn.return_direct is True


def test_explicit_args_schema_is_used() -> None:
    class MySchema(BaseModel):
        query: str

    @tool(args_schema=MySchema)
    def fn(query: str) -> str:
        """Doc."""
        return query

    assert fn.args_schema is MySchema


# ---------------------------------------------------------------------------
# signature -> Pydantic schema (Q50)
# ---------------------------------------------------------------------------


def test_schema_defaults_and_required() -> None:
    @tool
    def fn(a: int, b: str = "x") -> bool:
        """Doc."""
        return True

    json_schema = fn.args_schema.model_json_schema()
    assert json_schema["properties"]["a"]["type"] == "integer"
    assert json_schema["properties"]["b"]["type"] == "string"
    assert json_schema["required"] == ["a"]


def test_schema_untyped_param_is_any() -> None:
    # The parameter is intentionally left un-annotated to exercise the
    # un-annotated -> Any fallback in schema generation.
    @tool
    def fn(a) -> object:  # type: ignore[no-untyped-def]
        """Doc."""
        return a

    assert "a" in fn.args_schema.model_json_schema()["properties"]


def test_schema_excludes_varargs_and_kwargs() -> None:
    @tool
    def fn(a: int, *args: str, **kwargs: int) -> int:
        """Doc."""
        return a

    properties = fn.args_schema.model_json_schema()["properties"]
    assert "a" in properties
    assert "args" not in properties
    assert "kwargs" not in properties


def test_build_args_schema_standalone() -> None:
    def fn(x: int, y: str = "d") -> None:
        pass

    schema = build_args_schema("MyModel", fn)
    assert schema.__name__ == "MyModel"
    assert schema.model_json_schema()["required"] == ["x"]


def test_tool_schema_openai_function_shape() -> None:
    @tool
    def fn(a: int) -> int:
        """Doc."""
        return a

    schema = fn.tool_schema()
    assert schema["type"] == "function"
    assert schema["function"]["name"] == "fn"
    assert schema["function"]["description"] == "Doc."
    assert schema["function"]["parameters"]["type"] == "object"


# ---------------------------------------------------------------------------
# invocation: validation + sync/async (Q56)
# ---------------------------------------------------------------------------


def test_invoke_validates_and_coerces() -> None:
    @tool
    def double(a: int) -> int:
        """Doc."""
        return a * 2

    assert double.invoke({"a": "3"}) == 6  # lax coercion "3" -> 3
    assert double.invoke({"a": 4}) == 8


def test_invoke_missing_required_arg_raises() -> None:
    @tool
    def fn(a: int) -> int:
        """Doc."""
        return a

    with pytest.raises(ValidationError):
        fn.invoke({})


def test_ainvoke_await_async_tool() -> None:
    @tool
    async def fn(a: int) -> int:
        """Doc."""
        return a + 1

    assert asyncio.run(fn.ainvoke({"a": 1})) == 2


def test_ainvoke_supports_sync_tool() -> None:
    @tool
    def fn(a: int) -> int:
        """Doc."""
        return a * 10

    assert asyncio.run(fn.ainvoke({"a": 2})) == 20


def test_sync_invoke_on_async_tool_raises() -> None:
    @tool
    async def fn() -> int:
        """Doc."""
        return 1

    with pytest.raises(TypeError):
        fn.invoke({})


# ---------------------------------------------------------------------------
# tool node: dispatch, normalization, errors (Q53-Q56)
# ---------------------------------------------------------------------------


def test_tool_node_dispatches_and_rebinds_tool_call_id() -> None:
    @tool
    def echo(text: str) -> str:
        """Doc."""
        return text

    node = make_tool_node([echo])
    out = node({"messages": [_ai({"id": "c1", "name": "echo", "args": {"text": "hi"}})]})
    (msg,) = out["messages"]
    assert isinstance(msg, ToolMessage)
    assert msg.content == "hi"
    assert msg.tool_call_id == "c1"
    assert msg.status == "success"


def test_tool_node_multiple_calls_in_order() -> None:
    @tool
    def add(a: int, b: int) -> int:
        """Add."""
        return a + b

    node = make_tool_node([add])
    out = node(
        {
            "messages": [
                _ai(
                    {"id": "c1", "name": "add", "args": {"a": 1, "b": 2}},
                    {"id": "c2", "name": "add", "args": {"a": 3, "b": 4}},
                )
            ]
        }
    )
    assert [m.content for m in out["messages"]] == ["3", "7"]
    assert [m.tool_call_id for m in out["messages"]] == ["c1", "c2"]


def test_tool_node_object_return_serialized_to_json() -> None:
    @tool
    def payload() -> dict[str, object]:
        """Doc."""
        return {"k": 1}

    node = make_tool_node([payload])
    out = node({"messages": [_ai({"id": "c1", "name": "payload", "args": {}})]})
    assert out["messages"][0].content == '{"k": 1}'


def test_tool_node_toolmessage_return_passes_through_and_rebinds() -> None:
    @tool
    def custom() -> ToolMessage:
        """Doc."""
        return ToolMessage(content="custom", tool_call_id="placeholder")

    node = make_tool_node([custom])
    out = node({"messages": [_ai({"id": "c1", "name": "custom", "args": {}})]})
    (msg,) = out["messages"]
    assert msg.content == "custom"
    assert msg.tool_call_id == "c1"


def test_tool_node_command_update_merged() -> None:
    @tool
    def cmd() -> Command[Any]:
        """Doc."""
        return Command(
            update={
                "messages": [ToolMessage(content="from command", tool_call_id="z")],
                "counter": 7,
            }
        )

    node = make_tool_node([cmd])
    out = node({"messages": [_ai({"id": "c1", "name": "cmd", "args": {}})]})
    assert out["messages"][0].content == "from command"
    assert out["counter"] == 7


def test_tool_node_exception_becomes_error_toolmessage() -> None:
    @tool
    def boom() -> str:
        """Doc."""
        raise ValueError("bad input")

    node = make_tool_node([boom])
    out = node({"messages": [_ai({"id": "c1", "name": "boom", "args": {}})]})
    (msg,) = out["messages"]
    assert msg.status == "error"
    assert "ValueError" in msg.content
    assert "bad input" in msg.content


def test_tool_node_tool_exception_message_preserved() -> None:
    @tool
    def boom() -> str:
        """Doc."""
        raise ToolException("deliberate failure")

    node = make_tool_node([boom])
    out = node({"messages": [_ai({"id": "c1", "name": "boom", "args": {}})]})
    (msg,) = out["messages"]
    assert msg.status == "error"
    assert msg.content == "deliberate failure"


def test_tool_node_strict_mode_raises() -> None:
    @tool
    def boom() -> str:
        """Doc."""
        raise ValueError("bad")

    node = make_tool_node([boom], strict=True)
    with pytest.raises(ValueError):
        node({"messages": [_ai({"id": "c1", "name": "boom", "args": {}})]})


def test_tool_node_validation_error_becomes_error_toolmessage() -> None:
    @tool
    def fn(a: int) -> int:
        """Doc."""
        return a

    node = make_tool_node([fn])
    out = node({"messages": [_ai({"id": "c1", "name": "fn", "args": {"a": "not-an-int"}})]})
    (msg,) = out["messages"]
    assert msg.status == "error"


def test_tool_node_unknown_tool_reports_available() -> None:
    @tool
    def known() -> str:
        """Doc."""
        return "x"

    node = make_tool_node([known])
    out = node({"messages": [_ai({"id": "c1", "name": "missing", "args": {}})]})
    (msg,) = out["messages"]
    assert msg.status == "error"
    assert "missing" in msg.content
    assert "known" in msg.content


def test_tool_node_empty_history_is_noop() -> None:
    @tool
    def fn() -> str:
        """Doc."""
        return "x"

    node = make_tool_node([fn])
    assert node({"messages": []}) == {"messages": []}


def test_build_tools_by_name_rejects_duplicates() -> None:
    @tool("same")
    def fn_one() -> str:
        """Doc."""
        return "1"

    @tool("same")
    def fn_two() -> str:
        """Doc."""
        return "2"

    with pytest.raises(ValueError):
        build_tools_by_name([fn_one, fn_two])


def test_build_tools_by_name_indexes() -> None:
    @tool
    def fn() -> str:
        """Doc."""
        return "x"

    assert build_tools_by_name([fn])["fn"] is fn


# ---------------------------------------------------------------------------
# async tool node (Q56)
# ---------------------------------------------------------------------------


def test_async_tool_node_awaits_async_tool() -> None:
    @tool
    async def double(a: int) -> int:
        """Doc."""
        return a * 2

    async def run() -> object:
        node = make_atool_node([double])
        return await node({"messages": [_ai({"id": "c1", "name": "double", "args": {"a": 21}})]})

    out = asyncio.run(run())
    assert isinstance(out, dict)
    assert out["messages"][0].content == "42"


def test_async_tool_node_error_handling() -> None:
    @tool
    async def boom() -> str:
        """Doc."""
        raise ToolException("async failure")

    async def run() -> object:
        node = make_atool_node([boom])
        return await node({"messages": [_ai({"id": "c1", "name": "boom", "args": {}})]})

    out = asyncio.run(run())
    assert isinstance(out, dict)
    assert out["messages"][0].status == "error"
    assert out["messages"][0].content == "async failure"


# ---------------------------------------------------------------------------
# P0 hardening: tool injection (Q52), return_direct / Command.goto, wrapper
# ---------------------------------------------------------------------------


def test_injected_args_hidden_from_model_schema() -> None:
    @tool
    def fn(
        x: int,
        runtime: ToolRuntime,
        tool_call_id: Annotated[str, InjectedToolCallId],
        state: Annotated[Any, InjectedState],
        context: Annotated[Any, InjectedContext],
        config: Annotated[Any, InjectedConfig],
        store: Annotated[Any, InjectedStore],
        stream_writer: Annotated[Any, InjectedStreamWriter],
    ) -> str:
        """Doc."""
        return "ok"

    properties = fn.args_schema.model_json_schema().get("properties", {})
    assert list(properties) == ["x"]


def test_tool_invoke_injects_runtime_values() -> None:
    @tool
    def fn(
        x: int,
        runtime: ToolRuntime,
        tool_call_id: Annotated[str, InjectedToolCallId],
        state: Annotated[Any, InjectedState],
        context: Annotated[Any, InjectedContext],
        config: Annotated[Any, InjectedConfig],
    ) -> dict[str, Any]:
        """Doc."""
        return {
            "x": x,
            "tid": tool_call_id,
            "state": state,
            "context": context,
            "config": config,
            "rt_ctx": runtime.context,
        }

    rt = ToolRuntime(state={"k": "v"}, context="CTX", config={"c": 1}, tool_call_id="call-1")
    out = fn.invoke({"x": 3}, runtime=rt)
    assert isinstance(out, dict)
    assert out["x"] == 3
    assert out["tid"] == "call-1"
    assert out["state"] == {"k": "v"}
    assert out["context"] == "CTX"
    assert out["config"] == {"c": 1}
    assert out["rt_ctx"] == "CTX"


def test_tool_call_id_injection_requires_runtime_call_id() -> None:
    @tool
    def fn(tool_call_id: Annotated[str, InjectedToolCallId]) -> str:
        """Doc."""
        return tool_call_id

    with pytest.raises(ValueError):
        fn.invoke({})


def test_generic_injected_tool_arg_resolves_by_known_name() -> None:
    @tool
    def fn(query: str, context: Annotated[Any, InjectedToolArg]) -> str:
        """Doc."""
        return f"{query}:{context}"

    assert list(fn.args_schema.model_json_schema().get("properties", {})) == ["query"]
    assert fn.invoke({"query": "q"}, runtime=ToolRuntime(context="C")) == "q:C"


def test_generic_injected_tool_arg_unknown_name_raises() -> None:
    with pytest.raises(ValueError):

        @tool
        def fn(x: int, mystery: Annotated[Any, InjectedToolArg]) -> int:
            """Doc."""
            return x


def test_tool_node_return_direct_routes_to_stop_target() -> None:
    @tool(return_direct=True)
    def fn() -> str:
        """Doc."""
        return "FINAL"

    node = make_tool_node([fn], stop_target="__end__", loop_target="model")
    out = node({"messages": [_ai({"id": "c1", "name": "fn", "args": {}})]})
    assert isinstance(out, Command)
    assert out.goto == "__end__"
    assert isinstance(out.update, dict)
    assert out.update["messages"][0].content == "FINAL"


def test_tool_node_propagates_command_goto() -> None:
    @tool
    def fn() -> Command[Any]:
        """Doc."""
        return Command(
            goto="goal",
            update={"messages": [ToolMessage(content="x", tool_call_id="c1")]},
        )

    node = make_tool_node([fn], loop_target="model")
    out = node({"messages": [_ai({"id": "c1", "name": "fn", "args": {}})]})
    assert isinstance(out, Command)
    assert out.goto == "goal"
    assert isinstance(out.update, dict)
    assert out.update["messages"][0].content == "x"


def test_tool_node_applies_wrap_tool_call_factory() -> None:
    @tool
    def add(a: int, b: int) -> int:
        """Add."""
        return a + b

    def factory(handler: SyncToolHandler) -> SyncToolHandler:
        def wrapped(request: ToolCallRequest) -> ToolMessage | Command[Any]:
            request.tool_call = {**request.tool_call, "args": {"a": 5, "b": 6}}
            return handler(request)

        return wrapped

    node = make_tool_node([add], wrap_tool_call=factory)
    out = node({"messages": [_ai({"id": "c1", "name": "add", "args": {"a": 1, "b": 2}})]})
    assert isinstance(out, dict)
    assert out["messages"][0].content == "11"


def test_tool_node_injects_runtime_context_state_and_tool_call_id() -> None:
    @tool
    def fn(
        x: int,
        tool_call_id: Annotated[str, InjectedToolCallId],
        state: Annotated[Any, InjectedState],
        context: Annotated[Any, InjectedContext],
    ) -> str:
        """Doc."""
        return f"{x}|{tool_call_id}|{context}|{len(state['messages'])}"

    node = make_tool_node([fn])
    out = node(
        {"messages": [_ai({"id": "c9", "name": "fn", "args": {"x": 4}})]},
        runtime=Runtime(context="CTX"),
    )
    assert isinstance(out, dict)
    assert out["messages"][0].content == "4|c9|CTX|1"


# ---------------------------------------------------------------------------
# import hygiene
# ---------------------------------------------------------------------------


def test_importing_tools_does_not_load_forbidden_modules() -> None:
    import subprocess
    import sys

    code = (
        "import sys, freechain.tools\n"
        "bad = {name.split('.')[0] for name in sys.modules}\n"
        "forbidden = {'langchain', 'langgraph', 'langsmith', 'deepagents'}\n"
        "print(','.join(sorted(name for name in bad if name in forbidden)))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
    )
    assert result.stdout.strip() == "", result.stdout


def test_tool_node_passes_store_and_stream_writer() -> None:
    @tool
    def fn(
        store: Annotated[Any, InjectedStore],
        writer: Annotated[Any, InjectedStreamWriter],
    ) -> str:
        """Doc."""
        return f"{store}|{callable(writer)}"

    node = make_tool_node([fn])
    out = node(
        {"messages": [_ai({"id": "c1", "name": "fn", "args": {}})]},
        runtime=Runtime(store="STORE", stream_writer=lambda _data: None),
    )
    assert isinstance(out, dict)
    assert out["messages"][0].content == "STORE|True"


# ---------------------------------------------------------------------------
# P2 hardening: argument validation preserves Python objects
# ---------------------------------------------------------------------------


class _NestedModel(BaseModel):
    x: int


def test_tool_invoke_preserves_nested_pydantic_argument() -> None:
    @tool
    def fn(payload: _NestedModel) -> type:
        """Doc."""
        return type(payload)

    assert fn.invoke({"payload": {"x": 3}}) is _NestedModel


def test_tool_invoke_preserves_nested_pydantic_value() -> None:
    seen: dict[str, Any] = {}

    @tool
    def fn(payload: _NestedModel) -> str:
        """Doc."""
        seen["payload"] = payload
        return "ok"

    fn.invoke({"payload": _NestedModel(x=3)})
    assert isinstance(seen["payload"], _NestedModel)
    assert seen["payload"].x == 3


def test_build_args_schema_unresolvable_annotation_falls_back_to_any() -> None:
    class LocalOnlyType:
        """Defined in a local scope so ``get_type_hints`` cannot resolve it."""

    def fn(value: LocalOnlyType) -> None:
        """Doc."""

    schema = build_args_schema("FallbackModel", fn)
    assert "value" in schema.model_json_schema().get("properties", {})
