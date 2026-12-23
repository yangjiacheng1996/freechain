"""freechain agents (M1 slice 4).

Public surface: :func:`create_agent` (the ReAct agent factory), the default
:class:`AgentState` schema, the :class:`AgentMiddleware` plugin base, and the
mandatory Goal plugin's :class:`~freechain.agents.goal.GoalReviewer` contract
and verdict types.
"""

from __future__ import annotations

from .factory import create_agent
from .goal import DefaultGoalReviewer, GoalReviewer, ModelGoalReviewer, Verdict
from .harness import create_harness_agent
from .middleware import AgentMiddleware, ModelRequest, Runtime, ToolCallRequest
from .state import AgentState

__all__ = [
    "AgentMiddleware",
    "AgentState",
    "DefaultGoalReviewer",
    "GoalReviewer",
    "ModelGoalReviewer",
    "ModelRequest",
    "Runtime",
    "ToolCallRequest",
    "Verdict",
    "create_agent",
    "create_harness_agent",
]
