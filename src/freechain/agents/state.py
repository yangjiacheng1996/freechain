"""Default agent state schema (AGENTS.md Q34).

``AgentState`` is the minimal default state for a freechain agent: a
``messages`` list reduced by freegraph's :func:`add_messages`.  It is
structurally compatible with freegraph's ``MessagesState`` and is what
:func:`freechain.agents.create_agent` uses unless a ``state_schema`` is given.

Note: this module deliberately does **not** use ``from __future__ import
annotations``.  freegraph resolves the ``Annotated[..., add_messages]`` reducer
statically (the annotation must hold the real function object at class-creation
time, not a string forward reference), mirroring freegraph's own
``MessagesState``.
"""

from typing import Annotated, TypedDict

from freechain.messages import Message, add_messages

__all__ = ["AgentState"]


class AgentState(TypedDict):
    """Minimal default agent state.

    Currently just ``messages``.  Further standard keys (e.g.
    ``structured_response``, ``todo``) and middleware-declared fields will be
    added as the corresponding features land; user ``state_schema`` overrides
    and middleware ``state_schema`` extensions compose on top of this.
    """

    messages: Annotated[list[Message], add_messages]
