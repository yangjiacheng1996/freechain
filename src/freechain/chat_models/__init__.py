"""freechain chat models (M1 slice 3).

Public surface: the provider-agnostic :class:`BaseChatModel` contract, the
:class:`BoundChatModel` wrapper produced by ``bind_tools``, and the
:class:`FakeChatModel` offline-testing fixture.  Real provider adapters
(OpenAI-compatible HTTP, etc.) land in M2.
"""

from __future__ import annotations

from .base import BaseChatModel, BoundChatModel
from .fake import FakeChatModel

__all__ = ["BaseChatModel", "BoundChatModel", "FakeChatModel"]
