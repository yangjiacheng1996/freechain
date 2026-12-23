"""Default agent state schema (AGENTS.md Q34).

``AgentState`` is the minimal default state for a freechain agent: a
``messages`` list reduced by freegraph's :func:`add_messages`, plus the
standard ``structured_response`` slot populated when ``create_agent`` is given
``response_format`` (Q70/Q75).  It is structurally compatible with freegraph's
``MessagesState`` and is what :func:`freechain.agents.create_agent` uses unless
a ``state_schema`` is given.

Note: this module deliberately does **not** use ``from __future__ import
annotations``.  freegraph resolves the ``Annotated[..., add_messages]`` reducer
statically (the annotation must hold the real function object at class-creation
time, not a string forward reference), mirroring freegraph's own
``MessagesState``.
"""

from typing import Annotated, Any, TypedDict

from freechain.messages import Message, add_messages

__all__ = ["AgentState"]


class AgentState(TypedDict):
    """Minimal default agent state.

    Keys:

    * ``messages`` — the reduced conversation history (``add_messages``);
    * ``structured_response`` — parsed structured output when the agent is
      created with ``response_format=...`` (otherwise never set);
    * ``jump_to`` — transient middleware control signal (``"end"`` asks a hook
      node to finish the run early; used by call-limit middleware).
    """

    messages: Annotated[list[Message], add_messages]
    structured_response: Any
    jump_to: Any
