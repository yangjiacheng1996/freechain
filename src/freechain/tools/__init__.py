"""freechain tool system (M1 slice 2).

Public surface: the minimal :class:`Tool` contract, the ``@tool`` decorator,
the ``ToolException`` signal, and the tool-protocol node factories
(:func:`make_tool_node` / :func:`make_atool_node`).  Argument schemas are
derived from function signatures via :mod:`freechain.tools.schema`.
"""

from __future__ import annotations

from .base import Tool, ToolException, serialize_tool_output, tool
from .node import build_tools_by_name, make_atool_node, make_tool_node
from .schema import build_args_schema, export_json_schema

__all__ = [
    "Tool",
    "ToolException",
    "build_args_schema",
    "build_tools_by_name",
    "export_json_schema",
    "make_atool_node",
    "make_tool_node",
    "serialize_tool_output",
    "tool",
]
