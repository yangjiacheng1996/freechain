"""Unified model error family (AGENTS.md Q69).

Adapters map vendor failures onto these exceptions.  Every error preserves the
original cause (``__cause__`` via ``raise ... from exc``), the provider status
code and the raw response payload so callers can programmatically react to
authentication, rate-limit, timeout, context-length, refusal, tool-call and
server failures without parsing vendor-specific exceptions.
"""

from __future__ import annotations

from typing import Any

__all__ = [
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
    "StructuredOutputError",
]


class ModelError(Exception):
    """Base class for every freechain model error (Q69).

    Args:
        message: human-readable description.
        provider: provider identifier (e.g. ``"openai-compatible"``).
        model: model identifier the failing call targeted.
        status_code: HTTP status code when the failure came from a provider
            response (``None`` for transport / timeout errors).
        body: parsed provider error payload (dict) when available.
        raw_response: raw response payload (e.g. decoded JSON dict or text).
    """

    def __init__(
        self,
        message: str,
        *,
        provider: str | None = None,
        model: str | None = None,
        status_code: int | None = None,
        body: Any | None = None,
        raw_response: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.model = model
        self.status_code = status_code
        self.body = body
        self.raw_response = raw_response


class ModelAuthenticationError(ModelError):
    """Credentials were rejected by the provider (HTTP 401 / 403)."""


class ModelRateLimitError(ModelError):
    """The provider rate-limited the request (HTTP 429)."""


class ModelTimeoutError(ModelError):
    """The request timed out before the provider responded."""


class ModelConnectionError(ModelError):
    """The provider endpoint could not be reached (DNS / connect / transport)."""


class ModelContextLengthError(ModelError):
    """The prompt exceeded the model's context window."""


class ModelContentRefusalError(ModelError):
    """The provider refused the request or flagged content filtering."""


class ModelToolCallError(ModelError):
    """The provider rejected a tool / tool-call payload."""


class ModelServerError(ModelError):
    """The provider returned a server-side failure (HTTP 5xx)."""


class ModelUnknownError(ModelError):
    """Any provider failure that does not map to a more specific error."""


class StructuredOutputError(ModelError):
    """Structured output failed parsing or schema validation (Q70).

    Attributes:
        raw_output: the raw model output that failed validation (text, dict or
            the whole message).
        schema: the JSON schema the output was validated against.
        validation_error: the underlying pydantic ``ValidationError`` or JSON
            decode error, when present.
    """

    def __init__(
        self,
        message: str,
        *,
        raw_output: Any | None = None,
        schema: Any | None = None,
        validation_error: BaseException | None = None,
        **model_error_kwargs: Any,
    ) -> None:
        super().__init__(message, **model_error_kwargs)
        self.raw_output = raw_output
        self.schema = schema
        self.validation_error = validation_error
