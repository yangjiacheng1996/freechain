"""freechain chat models (M1 slice 3 + M2 provider layer).

Public surface: the provider-agnostic :class:`BaseChatModel` contract, the
:class:`BoundChatModel` wrapper produced by ``bind_tools``, structured output
:class:`StructuredOutputModel` (returned by ``with_structured_output``), the
:class:`ModelProfile` capability declaration and the unified error family
(Q69/Q70), plus the :class:`FakeChatModel` offline-testing fixture.

Provider adapters and ``init_chat_model`` / the provider registry live in
:mod:`freechain.chat_models.openai_compatible` and
:mod:`freechain.chat_models.registry`.
"""

from __future__ import annotations

from .base import BaseChatModel, BoundChatModel
from .conformance import (
    CONTRACT_VERSION,
    AdapterDeclaration,
    ConformanceError,
    check_adapter_declaration,
    check_model_conformance,
)
from .errors import (
    ModelAuthenticationError,
    ModelConnectionError,
    ModelContentRefusalError,
    ModelContextLengthError,
    ModelError,
    ModelRateLimitError,
    ModelServerError,
    ModelTimeoutError,
    ModelToolCallError,
    ModelUnknownError,
    StructuredOutputError,
)
from .fake import FakeChatModel
from .openai_compatible import DEFAULT_BASE_URL, ConnectionResult, OpenAIChatModel
from .profile import ModelProfile, StructuredOutputMethod
from .registry import (
    PROVIDER_ENTRY_POINT_GROUP,
    PROVIDER_PRESETS,
    ConfigurableChatModel,
    ProviderPreset,
    discover_providers,
    init_chat_model,
    list_providers,
    register_chat_model,
    unregister_chat_model,
)
from .structured import StructuredOutputModel, StructuredOutputResult

__all__ = [
    # core contract
    "BaseChatModel",
    "BoundChatModel",
    "FakeChatModel",
    # OpenAI-compatible HTTP adapter (zero SDK, Q63)
    "DEFAULT_BASE_URL",
    "ConnectionResult",
    "OpenAIChatModel",
    # adapter contract + conformance kit (Q64)
    "CONTRACT_VERSION",
    "AdapterDeclaration",
    "ConformanceError",
    "check_adapter_declaration",
    "check_model_conformance",
    # registry / init_chat_model (Q60-Q62)
    "PROVIDER_ENTRY_POINT_GROUP",
    "PROVIDER_PRESETS",
    "ConfigurableChatModel",
    "ProviderPreset",
    "discover_providers",
    "init_chat_model",
    "list_providers",
    "register_chat_model",
    "unregister_chat_model",
    # capability profile (Q70)
    "ModelProfile",
    "StructuredOutputMethod",
    # structured output (Q70)
    "StructuredOutputError",
    "StructuredOutputModel",
    "StructuredOutputResult",
    # unified error family (Q69)
    "ModelAuthenticationError",
    "ModelConnectionError",
    "ModelContentRefusalError",
    "ModelContextLengthError",
    "ModelError",
    "ModelRateLimitError",
    "ModelServerError",
    "ModelTimeoutError",
    "ModelToolCallError",
    "ModelUnknownError",
]
