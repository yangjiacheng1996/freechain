"""Zero-SDK OpenAI-compatible HTTP chat-model adapter (AGENTS.md Q62-Q69).

:class:`OpenAIChatModel` speaks the OpenAI ``/chat/completions`` protocol over
plain HTTP (``httpx`` + ``anyio``); it carries **no vendor SDK** and reads
**no environment variables** — credentials, base URL and headers are explicit
constructor arguments (Q66).

Capabilities (Q58/Q70): sync + async ``invoke`` / ``ainvoke``, SSE streaming
``stream`` / ``astream`` (content deltas + ``tool_call_chunks``), ``bind_tools``
(forwarded as OpenAI function schemas), provider-native structured output via
``response_format`` and the ``tool_calling`` strategy pool.  Explicit
``list_models()`` / ``test_connection()`` probe endpoints (Q68 egress entry
points — they only touch the network when called).

Raw responses: vendor-specific fields are preserved under
``AIMessage.response_metadata`` (``finish_reason`` / ``model`` / ``id`` /
``raw`` — the decoded response JSON), and OpenAI content parts
(``image_url`` / ``input_audio`` / ``file``) are translated into freechain
content blocks by ``openai_content_to_blocks`` (Q40 multimodal).  Failures are
mapped onto the unified :mod:`freechain.chat_models.errors` family with status
code, body and cause preserved (Q69).
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, NoReturn

import httpx

from freechain.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    convert_to_openai_messages,
    openai_content_to_blocks,
)

from .base import BaseChatModel
from .conformance import AdapterDeclaration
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
)
from .profile import (
    ModelProfile,
    StructuredOutputMethod,
    capabilities_from_profile,
)

__all__ = ["DEFAULT_BASE_URL", "ConnectionResult", "OpenAIChatModel"]

#: Default endpoint (OpenAI's public API).  Presets in the provider registry
#: override this per provider (Q62).
DEFAULT_BASE_URL = "https://api.openai.com/v1"

_DEFAULT_STRUCTURED_METHODS: tuple[StructuredOutputMethod, ...] = ("tool_calling",)


@dataclass(frozen=True)
class ConnectionResult:
    """Outcome of an explicit connection probe (Q68).

    Attributes:
        ok: whether the probe reached the provider and authenticated.
        model_count: number of model ids reported by ``GET /models`` on
            success (``None`` on failure).
        error: the mapped :class:`~freechain.chat_models.errors.ModelError`
            when the probe failed (``None`` on success).
    """

    ok: bool
    model_count: int | None = None
    error: ModelError | None = None


class OpenAIChatModel(BaseChatModel):
    """Generic OpenAI-compatible ``/chat/completions`` HTTP adapter.

    Args:
        model: model identifier sent as the request ``model`` field.
        api_key: bearer token passed explicitly (Q66).  ``None`` sends no
            ``Authorization`` header (for local / unauthenticated endpoints).
        base_url: API base URL (the adapter appends ``/chat/completions``).
        headers: extra request headers merged over the defaults.
        organization: optional ``OpenAI-Organization`` header value.
        timeout: request timeout in seconds.
        provider: provider label used in the profile and error metadata.
        profile: explicit :class:`ModelProfile` override (Q70); when ``None``
            a profile is built from the adapter defaults (tools + streaming +
            ``tool_calling`` structured output) plus ``provider`` / ``model``.
        http_client: optional ``httpx.Client`` (tests inject a ``MockTransport``;
            production callers normally leave this ``None``).
        async_http_client: optional ``httpx.AsyncClient`` for ``ainvoke`` /
            ``astream``.
        **default_request_kwargs: extra keyword arguments are treated as default
            request parameters (e.g. ``temperature``, ``max_tokens``,
            ``top_p``) merged into every request payload; per-call kwargs
            override them.

    Construction performs **no network I/O** and creates no socket (Q68).
    """

    def __init__(
        self,
        model: str,
        *,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        headers: Mapping[str, str] | None = None,
        organization: str | None = None,
        timeout: float = 60.0,
        provider: str = "openai-compatible",
        profile: ModelProfile | None = None,
        http_client: httpx.Client | None = None,
        async_http_client: httpx.AsyncClient | None = None,
        **default_request_kwargs: Any,
    ) -> None:
        if not model:
            raise ValueError("OpenAIChatModel requires a non-empty 'model'")
        if api_key is not None and not api_key.strip():
            raise ValueError("api_key must not be blank; pass None for unauthenticated endpoints")
        if not base_url:
            raise ValueError("base_url must not be empty")
        self._model = model
        self._api_key = api_key
        self._base_url = base_url
        self._extra_headers = dict(headers) if headers else {}
        self._organization = organization
        self._timeout = timeout
        self._provider = provider
        self._http_client = http_client
        self._async_http_client = async_http_client
        #: Extra constructor kwargs are default request parameters
        #: (``temperature``, ``max_tokens``, ``top_p`` ...) merged into every
        #: request payload; per-call kwargs override them.
        self._default_request_kwargs = dict(default_request_kwargs)

        self.model_name = model
        resolved_profile = (
            profile
            if profile is not None
            else ModelProfile(
                provider=provider,
                model_name=model,
                supports_tools=True,
                supports_streaming=True,
                structured_output_methods=_DEFAULT_STRUCTURED_METHODS,
            )
        )
        self.profile = resolved_profile
        self.capabilities = capabilities_from_profile(resolved_profile)
        self.adapter_declaration = AdapterDeclaration(name=provider)

    # -- request plumbing ---------------------------------------------------

    @property
    def base_url(self) -> str:
        """The configured API base URL (Q62 presets / explicit override)."""
        return self._base_url

    def _chat_url(self) -> str:
        return f"{self._base_url.rstrip('/')}/chat/completions"

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self._api_key is not None:
            headers["Authorization"] = f"Bearer {self._api_key}"
        if self._organization is not None:
            headers["OpenAI-Organization"] = self._organization
        headers.update(self._extra_headers)
        return headers

    def _build_payload(
        self,
        messages: Sequence[BaseMessage],
        *,
        stream: bool,
        kwargs: dict[str, Any],
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": convert_to_openai_messages(list(messages)),
        }
        extra = dict(self._default_request_kwargs)
        extra.update(kwargs)
        tools = extra.pop("tools", None)
        if tools:
            payload["tools"] = tools
        response_format = extra.pop("response_format", None)
        if response_format is not None:
            payload["response_format"] = response_format
        payload.update(extra)
        if stream:
            payload["stream"] = True
        return payload

    def _error_common(
        self, *, status_code: int | None, body: Any, raw_response: Any
    ) -> dict[str, Any]:
        return {
            "provider": self._provider,
            "model": self._model,
            "status_code": status_code,
            "body": body,
            "raw_response": raw_response,
        }

    @staticmethod
    def _extract_error_message(body: Any) -> str | None:
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                message = err.get("message")
                if isinstance(message, str) and message:
                    return message
                code = err.get("code") or err.get("type")
                if isinstance(code, str) and code:
                    return code
            elif isinstance(err, str) and err:
                return err
        if isinstance(body, str) and body:
            return body
        return None

    def _raise_for_status(self, response: httpx.Response) -> NoReturn:
        status = response.status_code
        body: Any
        try:
            body = response.json()
        except (json.JSONDecodeError, ValueError):
            body = response.text[:2000] if response.text else None
        message = self._extract_error_message(body) or f"provider returned HTTP {status}"
        common = self._error_common(status_code=status, body=body, raw_response=body)
        lowered = message.lower()
        if status in (401, 403):
            raise ModelAuthenticationError(message, **common)
        if status == 429:
            raise ModelRateLimitError(message, **common)
        if status >= 500:
            raise ModelServerError(message, **common)
        if "context_length_exceeded" in lowered or (
            ("context length" in lowered or "maximum context" in lowered)
            and ("token" in lowered or "exceed" in lowered or "maximum" in lowered)
        ):
            raise ModelContextLengthError(message, **common)
        if "content_filter" in lowered or "content filter" in lowered or "refus" in lowered:
            raise ModelContentRefusalError(message, **common)
        if "tool" in lowered:
            raise ModelToolCallError(message, **common)
        raise ModelUnknownError(message, **common)

    def _timeout_error(self, exc: BaseException) -> ModelTimeoutError:
        return ModelTimeoutError(
            f"request to {self._chat_url()} timed out: {exc}",
            **self._error_common(status_code=None, body=None, raw_response=None),
        )

    def _connection_error(self, exc: BaseException) -> ModelConnectionError:
        return ModelConnectionError(
            f"could not reach {self._chat_url()}: {exc}",
            **self._error_common(status_code=None, body=None, raw_response=None),
        )

    # -- response parsing ---------------------------------------------------

    @staticmethod
    def _usage_metadata(usage: Any) -> dict[str, Any] | None:
        if not isinstance(usage, dict):
            return None
        return {
            "input_tokens": usage.get("prompt_tokens"),
            "output_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
        }

    def _parse_message(self, data: dict[str, Any]) -> AIMessage:
        choices = data.get("choices") or []
        if not choices:
            raise ModelUnknownError(
                "provider response has no choices",
                **self._error_common(status_code=None, body=data, raw_response=data),
            )
        choice = choices[0]
        message = choice.get("message") or {}
        content = openai_content_to_blocks(message.get("content"))
        tool_calls: list[dict[str, Any]] = []
        invalid_tool_calls: list[dict[str, Any]] = []
        for raw_call in message.get("tool_calls") or []:
            if not isinstance(raw_call, dict):
                continue
            function = raw_call.get("function") or {}
            name = function.get("name")
            arguments = function.get("arguments")
            call_id = raw_call.get("id")
            parsed_args: Any = arguments
            if isinstance(arguments, str):
                try:
                    parsed_args = json.loads(arguments) if arguments.strip() else {}
                except json.JSONDecodeError as exc:
                    invalid_tool_calls.append(
                        {
                            "type": "invalid_tool_call",
                            "id": call_id,
                            "name": name,
                            "args": arguments,
                            "error": str(exc),
                        }
                    )
                    continue
            if not isinstance(parsed_args, dict):
                invalid_tool_calls.append(
                    {
                        "type": "invalid_tool_call",
                        "id": call_id,
                        "name": name,
                        "args": arguments,
                        "error": "tool call arguments must be a JSON object",
                    }
                )
                continue
            tool_calls.append(
                {
                    "type": "tool_call",
                    "id": call_id,
                    "name": name,
                    "args": parsed_args,
                }
            )
        response_metadata: dict[str, Any] = {
            "provider": self._provider,
            "model": data.get("model", self._model),
            "finish_reason": choice.get("finish_reason"),
            "id": data.get("id"),
            "raw": data,
        }
        if message.get("refusal") is not None:
            response_metadata["refusal"] = message["refusal"]
        if message.get("reasoning_content") is not None:
            response_metadata["reasoning_content"] = message["reasoning_content"]
        return AIMessage(
            content=content,
            tool_calls=tool_calls,
            invalid_tool_calls=invalid_tool_calls,
            usage_metadata=self._usage_metadata(data.get("usage")),
            response_metadata=response_metadata,
        )

    def _parse_chunk(self, data: dict[str, Any]) -> AIMessageChunk | None:
        choices = data.get("choices") or []
        if not choices:
            usage = self._usage_metadata(data.get("usage"))
            if usage is None:
                return None
            return AIMessageChunk(
                content="",
                usage_metadata=usage,
                response_metadata={
                    "provider": self._provider,
                    "model": data.get("model", self._model),
                    "id": data.get("id"),
                    "raw": data,
                },
            )
        choice = choices[0]
        delta = choice.get("delta") or {}
        content = openai_content_to_blocks(delta.get("content"))
        tool_call_chunks: list[dict[str, Any]] = []
        for raw_call in delta.get("tool_calls") or []:
            if not isinstance(raw_call, dict):
                continue
            function = raw_call.get("function") or {}
            tool_call_chunks.append(
                {
                    "type": "tool_call_chunk",
                    "index": raw_call.get("index", 0),
                    "id": raw_call.get("id"),
                    "name": function.get("name"),
                    "args": function.get("arguments") or "",
                }
            )
        chunk_metadata: dict[str, Any] = {
            "provider": self._provider,
            "model": data.get("model", self._model),
            "finish_reason": choice.get("finish_reason"),
            "id": data.get("id"),
            "raw": data,
        }
        if delta.get("reasoning_content") is not None:
            chunk_metadata["reasoning_content"] = delta["reasoning_content"]
        return AIMessageChunk(
            content=content,
            tool_call_chunks=tool_call_chunks,
            usage_metadata=self._usage_metadata(data.get("usage")),
            response_metadata=chunk_metadata,
        )

    def _decode_json(self, response: httpx.Response) -> dict[str, Any]:
        try:
            data: Any = response.json()
        except (json.JSONDecodeError, ValueError) as exc:
            raise ModelUnknownError(
                f"provider returned non-JSON response: {exc}",
                **self._error_common(
                    status_code=response.status_code,
                    body=None,
                    raw_response=response.text[:2000],
                ),
            ) from exc
        if not isinstance(data, dict):
            raise ModelUnknownError(
                "provider returned a non-object JSON response",
                **self._error_common(
                    status_code=response.status_code, body=data, raw_response=data
                ),
            )
        return data

    @staticmethod
    def _decode_sse_data(data_line: str) -> Any:
        try:
            return json.loads(data_line)
        except json.JSONDecodeError as exc:
            raise ModelUnknownError(
                f"provider sent a malformed stream chunk: {data_line[:200]!r}",
                status_code=None,
                body=data_line[:200],
                raw_response=data_line[:200],
            ) from exc

    # -- generation hooks ---------------------------------------------------

    def _generate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        payload = self._build_payload(messages, stream=False, kwargs=kwargs)
        url = self._chat_url()
        headers = self._headers()
        try:
            if self._http_client is not None:
                response = self._http_client.post(url, json=payload, headers=headers)
            else:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise self._timeout_error(exc) from exc
        except httpx.TransportError as exc:
            raise self._connection_error(exc) from exc
        if response.status_code >= 400:
            self._raise_for_status(response)
        return self._parse_message(self._decode_json(response))

    async def _agenerate(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AIMessage:
        payload = self._build_payload(messages, stream=False, kwargs=kwargs)
        url = self._chat_url()
        headers = self._headers()
        try:
            if self._async_http_client is not None:
                response = await self._async_http_client.post(url, json=payload, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise self._timeout_error(exc) from exc
        except httpx.TransportError as exc:
            raise self._connection_error(exc) from exc
        if response.status_code >= 400:
            self._raise_for_status(response)
        return self._parse_message(self._decode_json(response))

    def _stream(self, messages: Sequence[BaseMessage], **kwargs: Any) -> Iterator[AIMessageChunk]:
        payload = self._build_payload(messages, stream=True, kwargs=kwargs)
        url = self._chat_url()
        headers = self._headers()
        owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=self._timeout)
        try:
            with client.stream("POST", url, json=payload, headers=headers) as response:
                if response.status_code >= 400:
                    response.read()
                    self._raise_for_status(response)
                for line in response.iter_lines():
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        continue
                    data_line = line[len("data:") :].strip()
                    if data_line == "[DONE]":
                        break
                    data = self._decode_sse_data(data_line)
                    chunk = self._parse_chunk(data) if isinstance(data, dict) else None
                    if chunk is not None:
                        yield chunk
        except httpx.TimeoutException as exc:
            raise self._timeout_error(exc) from exc
        except httpx.TransportError as exc:
            raise self._connection_error(exc) from exc
        finally:
            if owned:
                client.close()

    async def _astream(
        self, messages: Sequence[BaseMessage], **kwargs: Any
    ) -> AsyncIterator[AIMessageChunk]:
        payload = self._build_payload(messages, stream=True, kwargs=kwargs)
        url = self._chat_url()
        headers = self._headers()
        owned = self._async_http_client is None
        client = self._async_http_client or httpx.AsyncClient(timeout=self._timeout)
        try:
            async with client.stream("POST", url, json=payload, headers=headers) as response:
                if response.status_code >= 400:
                    await response.aread()
                    self._raise_for_status(response)
                async for line in response.aiter_lines():
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        continue
                    data_line = line[len("data:") :].strip()
                    if data_line == "[DONE]":
                        break
                    data = self._decode_sse_data(data_line)
                    chunk = self._parse_chunk(data) if isinstance(data, dict) else None
                    if chunk is not None:
                        yield chunk
        except httpx.TimeoutException as exc:
            raise self._timeout_error(exc) from exc
        except httpx.TransportError as exc:
            raise self._connection_error(exc) from exc
        finally:
            if owned:
                await client.aclose()

    # -- explicit probe endpoints (Q68 egress entry points) -----------------

    def list_models(self) -> list[str]:
        """Explicitly list available model ids via ``GET /models`` (Q68).

        This is an explicit egress entry point — it only performs a network
        request when called.  Raises the mapped :class:`ModelError` family on
        failure (see :meth:`test_connection` for a non-raising probe).
        """
        url = f"{self._base_url.rstrip('/')}/models"
        headers = self._headers()
        try:
            if self._http_client is not None:
                response = self._http_client.get(url, headers=headers)
            else:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.get(url, headers=headers)
        except httpx.TimeoutException as exc:
            raise self._timeout_error(exc) from exc
        except httpx.TransportError as exc:
            raise self._connection_error(exc) from exc
        if response.status_code >= 400:
            self._raise_for_status(response)
        data = self._decode_json(response)
        models = data.get("data")
        if not isinstance(models, list):
            raise ModelUnknownError(
                "provider /models response has no 'data' list",
                **self._error_common(
                    status_code=response.status_code, body=data, raw_response=data
                ),
            )
        ids = [
            entry["id"]
            for entry in models
            if isinstance(entry, dict) and isinstance(entry.get("id"), str)
        ]
        return sorted(ids)

    def test_connection(self) -> ConnectionResult:
        """Probe credentials + reachability via ``GET /models`` (Q68).

        Unlike :meth:`list_models`, this never raises for provider errors — it
        reports the outcome (``ok`` / ``error``) so callers can branch without
        ``try`` / ``except``.
        """
        try:
            models = self.list_models()
        except ModelError as exc:
            return ConnectionResult(ok=False, model_count=None, error=exc)
        return ConnectionResult(ok=True, model_count=len(models), error=None)
