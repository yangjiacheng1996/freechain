"""A deterministic fake chat model for offline testing (AGENTS.md Q95).

``FakeChatModel`` replays a fixed sequence of responses, which makes the agent
loop, streaming, and tool-calling behavior testable without any network or real
provider.  It records every invocation in :attr:`calls` so tests can assert on
the messages / kwargs the model received.

This is a testing fixture shipped with the package (Q95), not a provider
adapter.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

from freechain.messages import AIMessage, AIMessageChunk, BaseMessage, aggregate_message_chunks

from .base import BaseChatModel

__all__ = ["FakeChatModel"]

#: A fake response: a message to return, a sequence of streamed chunks, or an
#: exception to raise.  A chunk sequence makes ``stream`` yield each fragment
#: and ``invoke`` aggregate them back into one :class:`AIMessage`.
FakeResponse = AIMessage | BaseException | Sequence[AIMessageChunk]


def _to_chunk(message: AIMessage) -> AIMessageChunk:
    """Convert an :class:`AIMessage` into a single :class:`AIMessageChunk`."""
    if isinstance(message, AIMessageChunk):
        return message
    return AIMessageChunk(
        content=message.content,
        id=message.id,
        name=message.name,
        additional_kwargs=dict(message.additional_kwargs),
        response_metadata=dict(message.response_metadata),
        tool_calls=[dict(tc) for tc in message.tool_calls],
        invalid_tool_calls=[dict(tc) for tc in message.invalid_tool_calls],
        usage_metadata=message.usage_metadata,
    )


class FakeChatModel(BaseChatModel):
    """Replays a fixed sequence of responses; records each invocation.

    Args:
        responses: the messages (or exceptions) the model returns, in order.
            Each ``invoke`` / ``stream`` consumes exactly one response.
        model_name: identifier reported by :attr:`BaseChatModel.model_name`.
        capabilities: capability tags reported by the model.
    """

    def __init__(
        self,
        responses: Sequence[FakeResponse] | None = None,
        *,
        model_name: str = "fake-chat-model",
        capabilities: frozenset[str] = frozenset({"streaming"}),
    ) -> None:
        self.model_name = model_name
        self.capabilities = capabilities
        self._responses: list[FakeResponse] = list(responses) if responses else []
        self._index = 0
        #: One entry per invocation: ``{"messages", "kwargs", "stream"}``.
        self.calls: list[dict[str, Any]] = []

    def _record(
        self,
        messages: Sequence[BaseMessage],
        kwargs: dict[str, Any],
        *,
        stream: bool,
    ) -> None:
        self.calls.append({"messages": list(messages), "kwargs": dict(kwargs), "stream": stream})

    def _next(self) -> FakeResponse:
        if self._index >= len(self._responses):
            raise RuntimeError(
                "FakeChatModel exhausted its configured responses; "
                f"consumed {self._index} of {len(self._responses)}"
            )
        response = self._responses[self._index]
        self._index += 1
        return response

    def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        self._record(messages, kwargs, stream=False)
        response = self._next()
        if isinstance(response, BaseException):
            raise response
        if isinstance(response, AIMessage):
            return response
        return aggregate_message_chunks(response)

    def _stream(self, messages: Sequence[BaseMessage], **kwargs: Any) -> Iterator[AIMessageChunk]:
        self._record(messages, kwargs, stream=True)
        response = self._next()
        if isinstance(response, BaseException):
            raise response
        if isinstance(response, AIMessage):
            yield _to_chunk(response)
            return
        yield from response
