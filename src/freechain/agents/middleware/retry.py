"""Retry middleware for model and tool calls (M3 P1).

Both middlewares wrap a call, retry on matching exceptions with exponential
backoff, and either re-raise (``on_failure="error"``), return a readable
failure message (``on_failure="continue"``) or delegate message formatting to
a callable.  Non-matching exceptions propagate immediately.

Async agents use ``awrap_model_call`` / ``awrap_tool_call`` (included).
"""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, Literal, TypeAlias

from freegraph.contracts import Command, GraphInterrupt, ParentCommand

from freechain.chat_models.errors import (
    ModelConnectionError,
    ModelError,
    ModelRateLimitError,
    ModelServerError,
    ModelTimeoutError,
)
from freechain.messages import AIMessage, ToolMessage
from freechain.tools.base import Tool, ToolCallRequest, ToolMiddlewareError

from .base import AgentMiddleware, ModelRequest

__all__ = [
    "ModelRetryMiddleware",
    "OnFailure",
    "RetryOn",
    "ToolRetryMiddleware",
    "calculate_delay",
    "default_retry_on",
    "should_retry_exception",
]

RetryOn: TypeAlias = tuple[type[Exception], ...] | Callable[[Exception], bool]
OnFailure: TypeAlias = Literal["error", "continue"] | Callable[[Exception], str]

_RETRYABLE_MODEL_ERRORS = (
    ModelRateLimitError,
    ModelTimeoutError,
    ModelConnectionError,
    ModelServerError,
)


def default_retry_on(exc: BaseException) -> bool:
    """Default retry predicate: transient model errors and ordinary errors."""
    if not isinstance(exc, Exception):
        return False
    if isinstance(exc, ToolMiddlewareError):
        return False
    if isinstance(exc, ModelError):
        return isinstance(exc, _RETRYABLE_MODEL_ERRORS)
    return True


def should_retry_exception(exc: Exception, retry_on: RetryOn) -> bool:
    """Return whether ``exc`` matches ``retry_on`` (tuple or predicate)."""
    if callable(retry_on):
        return retry_on(exc)
    return isinstance(exc, retry_on)


def _validate_retry_params(
    max_retries: int, initial_delay: float, max_delay: float, backoff_factor: float
) -> None:
    if max_retries < 0:
        raise ValueError("max_retries must be >= 0")
    if initial_delay < 0:
        raise ValueError("initial_delay must be >= 0")
    if max_delay < 0:
        raise ValueError("max_delay must be >= 0")
    if backoff_factor < 0:
        raise ValueError("backoff_factor must be >= 0")


def calculate_delay(
    retry_number: int,
    *,
    backoff_factor: float,
    initial_delay: float,
    max_delay: float,
    jitter: bool,
) -> float:
    """Exponential backoff delay for a 0-indexed retry attempt."""
    if backoff_factor == 0.0:
        delay = initial_delay
    else:
        delay = initial_delay * (backoff_factor**retry_number)
    delay = min(delay, max_delay)
    if jitter and delay > 0:
        jitter_amount = delay * 0.25
        delay += random.uniform(-jitter_amount, jitter_amount)  # noqa: S311
        delay = max(0.0, delay)
    return delay


class ModelRetryMiddleware(AgentMiddleware):
    """Retry failed model calls with exponential backoff."""

    def __init__(
        self,
        *,
        max_retries: int = 2,
        retry_on: RetryOn | None = None,
        on_failure: OnFailure = "continue",
        backoff_factor: float = 2.0,
        initial_delay: float = 1.0,
        max_delay: float = 60.0,
        jitter: bool = False,
    ) -> None:
        _validate_retry_params(max_retries, initial_delay, max_delay, backoff_factor)
        self.max_retries = max_retries
        self.retry_on: RetryOn = default_retry_on if retry_on is None else retry_on
        self.on_failure = on_failure
        self.backoff_factor = backoff_factor
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.jitter = jitter

    def _failure_message(self, exc: Exception, attempts_made: int) -> AIMessage:
        if callable(self.on_failure):
            return AIMessage(content=self.on_failure(exc))
        word = "attempt" if attempts_made == 1 else "attempts"
        return AIMessage(
            content=(
                f"Model call failed after {attempts_made} {word} with {type(exc).__name__}: {exc}"
            )
        )

    def _handle_failure(self, exc: Exception, attempts_made: int) -> AIMessage:
        if self.on_failure == "error":
            raise exc
        return self._failure_message(exc, attempts_made)

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], AIMessage],
    ) -> AIMessage:
        for attempt in range(self.max_retries + 1):
            try:
                return handler(request)
            except (GraphInterrupt, ParentCommand):
                raise
            except Exception as exc:
                if not should_retry_exception(exc, self.retry_on):
                    raise
                if attempt < self.max_retries:
                    delay = calculate_delay(
                        attempt,
                        backoff_factor=self.backoff_factor,
                        initial_delay=self.initial_delay,
                        max_delay=self.max_delay,
                        jitter=self.jitter,
                    )
                    if delay > 0:
                        time.sleep(delay)
                    continue
                return self._handle_failure(exc, attempt + 1)
        raise RuntimeError("unreachable")  # pragma: no cover

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[AIMessage]],
    ) -> AIMessage:
        for attempt in range(self.max_retries + 1):
            try:
                return await handler(request)
            except (GraphInterrupt, ParentCommand):
                raise
            except Exception as exc:
                if not should_retry_exception(exc, self.retry_on):
                    raise
                if attempt < self.max_retries:
                    delay = calculate_delay(
                        attempt,
                        backoff_factor=self.backoff_factor,
                        initial_delay=self.initial_delay,
                        max_delay=self.max_delay,
                        jitter=self.jitter,
                    )
                    if delay > 0:
                        await asyncio.sleep(delay)
                    continue
                return self._handle_failure(exc, attempt + 1)
        raise RuntimeError("unreachable")  # pragma: no cover


class ToolRetryMiddleware(AgentMiddleware):
    """Retry failed tool calls with exponential backoff."""

    def __init__(
        self,
        *,
        max_retries: int = 2,
        tools: Sequence[Tool | str] | None = None,
        retry_on: RetryOn | None = None,
        on_failure: OnFailure = "continue",
        backoff_factor: float = 2.0,
        initial_delay: float = 1.0,
        max_delay: float = 60.0,
        jitter: bool = False,
    ) -> None:
        _validate_retry_params(max_retries, initial_delay, max_delay, backoff_factor)
        self.max_retries = max_retries
        self._tool_names = self._normalize_tools(tools)
        self.retry_on: RetryOn = default_retry_on if retry_on is None else retry_on
        self.on_failure = on_failure
        self.backoff_factor = backoff_factor
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.jitter = jitter

    @staticmethod
    def _normalize_tools(tools: Sequence[Tool | str] | None) -> set[str] | None:
        if tools is None:
            return None
        names: set[str] = set()
        for tool in tools:
            if isinstance(tool, str):
                names.add(tool)
            else:
                name = getattr(tool, "name", None)
                if not isinstance(name, str):
                    raise TypeError("ToolRetryMiddleware tools entries must be tool names or Tool")
                names.add(name)
        return names

    def _should_retry_tool(self, tool_name: str) -> bool:
        return self._tool_names is None or tool_name in self._tool_names

    def _failure_message(self, tool_name: str, exc: Exception, attempts_made: int) -> str:
        if callable(self.on_failure):
            return self.on_failure(exc)
        word = "attempt" if attempts_made == 1 else "attempts"
        return (
            f"Tool '{tool_name}' failed after {attempts_made} {word} "
            f"with {type(exc).__name__}: {exc}. Please try again."
        )

    def _handle_failure(
        self, tool_name: str, tool_call_id: str | None, exc: Exception, attempts_made: int
    ) -> ToolMessage:
        if self.on_failure == "error":
            raise exc
        return ToolMessage(
            content=self._failure_message(tool_name, exc, attempts_made),
            tool_call_id=tool_call_id,
            name=tool_name,
            status="error",
        )

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        tool_name = str(request.tool_call.get("name"))
        if not self._should_retry_tool(tool_name):
            return handler(request)
        tool_call_id = request.tool_call.get("id")
        call_id = tool_call_id if isinstance(tool_call_id, str) else None
        for attempt in range(self.max_retries + 1):
            try:
                return handler(request)
            except (GraphInterrupt, ParentCommand):
                raise
            except Exception as exc:
                if not should_retry_exception(exc, self.retry_on):
                    raise
                if attempt < self.max_retries:
                    delay = calculate_delay(
                        attempt,
                        backoff_factor=self.backoff_factor,
                        initial_delay=self.initial_delay,
                        max_delay=self.max_delay,
                        jitter=self.jitter,
                    )
                    if delay > 0:
                        time.sleep(delay)
                    continue
                return self._handle_failure(tool_name, call_id, exc, attempt + 1)
        raise RuntimeError("unreachable")  # pragma: no cover

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
    ) -> ToolMessage | Command[Any]:
        tool_name = str(request.tool_call.get("name"))
        if not self._should_retry_tool(tool_name):
            return await handler(request)
        tool_call_id = request.tool_call.get("id")
        call_id = tool_call_id if isinstance(tool_call_id, str) else None
        for attempt in range(self.max_retries + 1):
            try:
                return await handler(request)
            except (GraphInterrupt, ParentCommand):
                raise
            except Exception as exc:
                if not should_retry_exception(exc, self.retry_on):
                    raise
                if attempt < self.max_retries:
                    delay = calculate_delay(
                        attempt,
                        backoff_factor=self.backoff_factor,
                        initial_delay=self.initial_delay,
                        max_delay=self.max_delay,
                        jitter=self.jitter,
                    )
                    if delay > 0:
                        await asyncio.sleep(delay)
                    continue
                return self._handle_failure(tool_name, call_id, exc, attempt + 1)
        raise RuntimeError("unreachable")  # pragma: no cover
