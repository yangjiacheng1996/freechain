"""freechain tool system (M1 slice 2, hardened in M1).

Public surface: the minimal :class:`Tool` contract, the ``@tool`` decorator,
the ``ToolException`` signal, explicit injection primitives (Q52), and the
tool-protocol node factories (:func:`make_tool_node` / :func:`make_atool_node`).
"""

from __future__ import annotations

from .base import (
    Tool,
    ToolCallRequest,
    ToolException,
    ToolMiddlewareError,
    serialize_tool_output,
    tool,
)
from .injection import (
    InjectedConfig,
    InjectedContext,
    InjectedState,
    InjectedStore,
    InjectedStreamWriter,
    InjectedToolArg,
    InjectedToolCallId,
    ToolRuntime,
)
from .node import build_tools_by_name, make_atool_node, make_tool_node
from .schema import build_args_schema, export_json_schema

__all__ = [
    "InjectedConfig",
    "InjectedContext",
    "InjectedState",
    "InjectedStore",
    "InjectedStreamWriter",
    "InjectedToolArg",
    "InjectedToolCallId",
    "Tool",
    "ToolCallRequest",
    "ToolException",
    "ToolMiddlewareError",
    "ToolRuntime",
    "build_args_schema",
    "build_tools_by_name",
    "export_json_schema",
    "make_atool_node",
    "make_tool_node",
    "serialize_tool_output",
    "tool",
]
