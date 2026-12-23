"""Model fallback middleware (M3 P1): try fallback models on primary failure."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeAlias

from freegraph.contracts import GraphInterrupt, ParentCommand

from freechain.chat_models import BaseChatModel, init_chat_model
from freechain.messages import AIMessage

from .base import AgentMiddleware, ModelRequest

__all__ = ["FallbackOn", "ModelFallbackMiddleware"]

FallbackOn: TypeAlias = tuple[type[Exception], ...] | Callable[[Exception], bool]


def _should_fallback_on(exc: Exception, fallback_on: FallbackOn) -> bool:
    if callable(fallback_on):
        return fallback_on(exc)
    return isinstance(exc, fallback_on)


def _resolve_model(model: str | BaseChatModel) -> BaseChatModel:
    if isinstance(model, str):
        return init_chat_model(model)
    if isinstance(model, BaseChatModel):
        return model
    raise TypeError(
        f"fallback models must be freechain BaseChatModel instances or 'provider:model' "
        f"strings, got {type(model).__name__}"
    )


class ModelFallbackMiddleware(AgentMiddleware):
    """Try the primary model, then each configured fallback in order.

    Matches LangChain's constructor shape: ``ModelFallbackMiddleware(fallback1,
    fallback2, ...)`` lists the *fallback* models tried after the agent's
    primary model fails; the primary model itself is the one passed to
    ``create_agent``.
    """

    def __init__(
        self,
        first_model: str | BaseChatModel,
        *additional_models: str | BaseChatModel,
        fallback_on: FallbackOn = (Exception,),
    ) -> None:
        self.models: list[BaseChatModel] = [
            _resolve_model(model) for model in (first_model, *additional_models)
        ]
        if not self.models:
            raise ValueError("ModelFallbackMiddleware requires at least one fallback model")
        if not callable(fallback_on) and not (
            isinstance(fallback_on, tuple)
            and all(isinstance(item, type) and issubclass(item, Exception) for item in fallback_on)
        ):
            raise TypeError("fallback_on must be an exception-type tuple or a predicate")
        self.fallback_on = fallback_on

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], AIMessage],
    ) -> AIMessage:
        last_exception: Exception
        try:
            return handler(request)
        except (GraphInterrupt, ParentCommand):
            raise
        except Exception as exc:
            if not _should_fallback_on(exc, self.fallback_on):
                raise
            last_exception = exc
        for fallback_model in self.models:
            try:
                return handler(request.override(model=fallback_model))
            except (GraphInterrupt, ParentCommand):
                raise
            except Exception as exc:
                if not _should_fallback_on(exc, self.fallback_on):
                    raise
                last_exception = exc
        raise last_exception

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[AIMessage]],
    ) -> AIMessage:
        last_exception: Exception
        try:
            return await handler(request)
        except (GraphInterrupt, ParentCommand):
            raise
        except Exception as exc:
            if not _should_fallback_on(exc, self.fallback_on):
                raise
            last_exception = exc
        for fallback_model in self.models:
            try:
                return await handler(request.override(model=fallback_model))
            except (GraphInterrupt, ParentCommand):
                raise
            except Exception as exc:
                if not _should_fallback_on(exc, self.fallback_on):
                    raise
                last_exception = exc
        raise last_exception
