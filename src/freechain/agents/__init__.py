"""freechain agents (M1 slice 4).

Public surface: :func:`create_agent` (the ReAct agent factory), the default
:class:`AgentState` schema, and the :class:`AgentMiddleware` plugin base.  The
Goal plugin and ``wrap_tool_call`` wiring land in the next M1 slices.
"""

from __future__ import annotations

from .factory import create_agent
from .middleware import AgentMiddleware, ModelRequest, Runtime, ToolCallRequest
from .state import AgentState

__all__ = [
    "AgentMiddleware",
    "AgentState",
    "ModelRequest",
    "Runtime",
    "ToolCallRequest",
    "create_agent",
]
