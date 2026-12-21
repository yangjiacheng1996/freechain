"""freechain agents (M1 slice 4).

Public surface: :func:`create_agent` (the ReAct agent factory) and the default
:class:`AgentState` schema.  Middleware and the Goal plugin are layered on in
the following M1 slices.
"""

from __future__ import annotations

from .factory import create_agent
from .state import AgentState

__all__ = ["AgentState", "create_agent"]
