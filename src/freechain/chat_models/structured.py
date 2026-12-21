"""Structured output (AGENTS.md Q70).

``BaseChatModel.with_structured_output(schema, ...)`` returns a
:class:`StructuredOutputModel` — a lightweight view over a chat model that asks
for a schema-conforming response and returns the parsed object.

Two strategies are supported (auto-selected by the model profile, or forced via
``method=...``):

* provider-native — ``json_schema`` (structured outputs) or ``json_object``
  (JSON mode): the schema / JSON instruction is sent as the ``response_format``
  request kwarg and the returned text is parsed as JSON;
* ``tool_calling`` — the schema is exposed as a single tool and the model is
  asked to call it; the tool-call arguments are parsed.

Every parse / validation failure raises :class:`StructuredOutputError` (a
:class:`ModelError` subclass).  ``max_retries`` repeats the call with the
validation error appended to the conversation; ``retry_hook(error, attempt)``
may veto individual retries (return ``False`` to give up).

Schema input may be a Pydantic ``BaseModel`` subclass, a ``TypedDict`` (both
validated via pydantic) or a raw JSON-schema ``dict`` (only checks that the
output is a JSON object — no external jsonschema dependency is added).
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, get_type_hints, is_typeddict

from pydantic import BaseModel, ValidationError, create_model

from freechain.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from freechain.tools import Tool

from .base import BaseChatModel
from .errors import StructuredOutputError
from .profile import StructuredOutputMethod, select_structured_output_method

__all__ = [
    "StructuredOutputError",
    "StructuredOutputModel",
    "StructuredOutputResult",
    "build_schema_tool",
    "native_format_instruction",
    "parse_structured_json_text",
    "resolve_schema",
    "validate_structured_data",
]

SchemaInput = Any

_UNSET: Any = object()


def _extract_partial_json(text: str) -> Any | None:
    """Best-effort partial JSON extraction from streaming text (Q70).

    Tries the whole string first; otherwise scans from the first ``{`` / ``[``
    and returns the longest prefix that parses as a JSON object / array when
    closed with the missing ``}`` / ``]`` brackets (cut points inside string
    literals are skipped).  Returns ``None`` while nothing is parseable yet.
    """
    s = text.strip()
    if not s:
        return None
    try:
        whole = json.loads(s)
    except (json.JSONDecodeError, ValueError):
        pass
    else:
        return whole
    start = -1
    for index, char in enumerate(s):
        if char in "{[":
            start = index
            break
    if start == -1:
        return None
    body = s[start:]
    stack: list[str] = []
    in_str = False
    escape = False
    states: list[tuple[bool, tuple[str, ...]]] = []
    for char in body:
        states.append((in_str, tuple(stack)))
        if in_str:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_str = False
        elif char == '"':
            in_str = True
        elif char == "{":
            stack.append("}")
        elif char == "[":
            stack.append("]")
        elif char in "}]" and stack:
            stack.pop()
    states.append((in_str, tuple(stack)))
    for index in range(len(body), 0, -1):
        in_string, closers = states[index]
        if in_string:
            continue
        candidate = body[:index] + "".join(reversed(closers))
        try:
            value = json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(value, (dict, list)):
            return value
    return None


def _safe_tool_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "_", name).strip("_")
    return cleaned or "structured_output"


@dataclass(frozen=True)
class _ResolvedSchema:
    name: str
    json_schema: dict[str, Any]
    pydantic_model: type[BaseModel] | None
    validate: Callable[[Any], Any]


def _pydantic_model_from_typeddict(name: str, schema: Any) -> type[BaseModel]:
    hints = get_type_hints(schema, include_extras=True)
    required_keys = getattr(schema, "__required_keys__", frozenset(hints))
    fields: dict[str, Any] = {}
    for key, annotation in hints.items():
        if key in required_keys:
            fields[key] = (annotation, ...)
        else:
            fields[key] = (annotation | None, None)
    model = create_model(name, **fields)
    return model


def resolve_schema(schema: SchemaInput) -> _ResolvedSchema:
    """Normalise ``schema`` into name + JSON schema + validator."""
    if isinstance(schema, type) and issubclass(schema, BaseModel):
        name = _safe_tool_name(schema.__name__)
        return _ResolvedSchema(
            name=name,
            json_schema=schema.model_json_schema(),
            pydantic_model=schema,
            validate=schema.model_validate,
        )
    if is_typeddict(schema):
        name = _safe_tool_name(str(getattr(schema, "__name__", "structured_output")))
        model = _pydantic_model_from_typeddict(name, schema)

        def validate_typeddict(value: Any) -> Any:
            return model.model_validate(value).model_dump()

        return _ResolvedSchema(
            name=name,
            json_schema=model.model_json_schema(),
            pydantic_model=model,
            validate=validate_typeddict,
        )
    if isinstance(schema, dict):
        name = _safe_tool_name(str(schema.get("title") or "structured_output"))

        def validate_object(value: Any) -> Any:
            if not isinstance(value, dict):
                raise TypeError(f"expected a JSON object, got {type(value).__name__}")
            return value

        return _ResolvedSchema(
            name=name,
            json_schema=schema,
            pydantic_model=None,
            validate=validate_object,
        )
    raise TypeError(
        "structured output schema must be a Pydantic BaseModel subclass, a TypedDict "
        f"or a JSON-schema dict; got {type(schema).__name__}"
    )


@dataclass(frozen=True)
class StructuredOutputResult:
    """Parsed structured output plus the raw model message it came from."""

    parsed: Any
    message: AIMessage


def validate_structured_data(resolved: _ResolvedSchema, data: Any) -> Any:
    """Validate already-parsed data against the resolved schema (Q70)."""
    try:
        return resolved.validate(data)
    except (ValidationError, ValueError, TypeError) as exc:
        raise StructuredOutputError(
            f"structured output failed schema validation: {exc}",
            raw_output=data,
            schema=resolved.json_schema,
            validation_error=exc,
        ) from exc


def parse_structured_json_text(resolved: _ResolvedSchema, text: str) -> Any:
    """Parse a model text reply as JSON and validate it against the schema."""
    if not text.strip():
        raise StructuredOutputError(
            "model returned empty content for structured output",
            raw_output=text,
            schema=resolved.json_schema,
        )
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise StructuredOutputError(
            f"model output is not valid JSON: {exc}",
            raw_output=text,
            schema=resolved.json_schema,
            validation_error=exc,
        ) from exc
    return validate_structured_data(resolved, data)


def build_schema_tool(resolved: _ResolvedSchema) -> Tool:
    """Build the single schema tool used by the ``tool_calling`` strategy."""
    if resolved.pydantic_model is None:
        raise ValueError(
            "tool_calling structured output requires a Pydantic BaseModel or "
            "TypedDict schema (a raw JSON-schema dict cannot be bound as a tool)"
        )
    description = (
        resolved.pydantic_model.__doc__ or ""
    ).strip() or "Return the final answer as a structured object matching this schema."

    def _schema_placeholder(**kwargs: Any) -> str:
        return json.dumps(kwargs, ensure_ascii=False)

    return Tool(
        _schema_placeholder,
        name=resolved.name,
        description=description,
        args_schema=resolved.pydantic_model,
    )


def native_format_instruction(resolved: _ResolvedSchema) -> SystemMessage:
    """Leading system instruction for provider-native structured output (Q70).

    Sent for ``json_schema`` / ``json_object``: strict providers enforce the
    schema through ``response_format``; OpenAI-compatible providers that treat
    ``response_format`` as a soft hint (JSON mode requires the prompt to mention
    JSON) need the schema spelled out.
    """
    return SystemMessage(
        content=(
            "Respond only with a single valid JSON object that conforms to this "
            "JSON schema:\n" + json.dumps(resolved.json_schema, ensure_ascii=False)
        )
    )


class StructuredOutputModel:
    """Structured-output view over a chat model (returned by
    :meth:`BaseChatModel.with_structured_output`).

    Supports ``invoke`` / ``ainvoke`` (returning the parsed object),
    ``invoke_result`` / ``ainvoke_result`` (returning the parsed object together
    with the underlying :class:`AIMessage`) and ``stream`` / ``astream``
    (yielding partial JSON objects as they become parseable, then the validated
    structured result as the final item).
    """

    def __init__(
        self,
        bound: BaseChatModel,
        schema: SchemaInput,
        *,
        method: StructuredOutputMethod | None = None,
        max_retries: int = 0,
        retry_hook: Callable[[StructuredOutputError, int], bool] | None = None,
    ) -> None:
        if max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        self._bound = bound
        self._schema = schema
        self._resolved = resolve_schema(schema)
        self.method: StructuredOutputMethod = select_structured_output_method(
            bound.model_profile, method
        )
        self._max_retries = max_retries
        self._retry_hook = retry_hook

        self._schema_tool: Tool | None = None
        self._tool_model: BaseChatModel | None = None
        self._instruction: SystemMessage | None = None
        if self.method == "tool_calling":
            self._schema_tool = build_schema_tool(self._resolved)
            self._tool_model = bound.bind_tools([self._schema_tool])
        else:
            self._instruction = native_format_instruction(self._resolved)

    def _with_instruction(self, messages: Sequence[BaseMessage]) -> list[BaseMessage]:
        """Prepend the schema instruction for provider-native structured output."""
        if self._instruction is None:
            return list(messages)
        return [self._instruction, *messages]

    # -- public API ---------------------------------------------------------

    def invoke(self, messages: Sequence[BaseMessage], **kwargs: Any) -> Any:
        """Return the parsed structured output for ``messages``."""
        return self.invoke_result(messages, **kwargs).parsed

    def invoke_result(
        self, messages: Sequence[BaseMessage], **kwargs: Any
    ) -> StructuredOutputResult:
        """Like :meth:`invoke` but also returns the raw :class:`AIMessage`."""
        return self._run(list(messages), kwargs)

    async def ainvoke(self, messages: Sequence[BaseMessage], **kwargs: Any) -> Any:
        """Async :meth:`invoke`."""
        return (await self.ainvoke_result(messages, **kwargs)).parsed

    async def ainvoke_result(
        self, messages: Sequence[BaseMessage], **kwargs: Any
    ) -> StructuredOutputResult:
        """Async :meth:`invoke_result`."""
        conversation = list(messages)
        attempt = 0
        while True:
            try:
                message, parsed = await self._acall_once(conversation, kwargs)
                return StructuredOutputResult(parsed=parsed, message=message)
            except StructuredOutputError as error:
                attempt += 1
                if not self._should_retry(error, attempt):
                    raise
                conversation.append(self._retry_message(error))

    def stream(self, messages: Sequence[BaseMessage], **kwargs: Any) -> Iterator[Any]:
        """Stream structured output (Q70).

        Yields partial JSON objects (dicts) as soon as they become parseable
        from the streamed output, then the validated structured result as the
        final item (skipped only when equal to the last partial, e.g. for a
        raw JSON-schema dict).  ``max_retries`` applies to ``invoke`` /
        ``ainvoke`` only — invalid final output raises
        :class:`StructuredOutputError`.
        """
        if self.method == "tool_calling":
            yield from self._stream_tool(messages, kwargs)
        else:
            yield from self._stream_native(messages, kwargs)

    async def astream(self, messages: Sequence[BaseMessage], **kwargs: Any) -> AsyncIterator[Any]:
        """Async :meth:`stream`."""
        if self.method == "tool_calling":
            async for item in self._astream_tool(messages, kwargs):
                yield item
        else:
            async for item in self._astream_native(messages, kwargs):
                yield item

    # -- retry loop ---------------------------------------------------------

    def _run(
        self, conversation: list[BaseMessage], kwargs: dict[str, Any]
    ) -> StructuredOutputResult:
        attempt = 0
        while True:
            try:
                message, parsed = self._call_once(conversation, kwargs)
                return StructuredOutputResult(parsed=parsed, message=message)
            except StructuredOutputError as error:
                attempt += 1
                if not self._should_retry(error, attempt):
                    raise
                conversation.append(self._retry_message(error))

    def _should_retry(self, error: StructuredOutputError, attempt: int) -> bool:
        if attempt > self._max_retries:
            return False
        if self._retry_hook is not None and not self._retry_hook(error, attempt):
            return False
        return True

    def _retry_message(self, error: StructuredOutputError) -> HumanMessage:
        return HumanMessage(
            content=(
                "Your previous response did not match the required schema. "
                f"Error: {error}\n"
                "Respond again with a valid JSON object matching the schema."
            )
        )

    # -- one attempt: sync / async -----------------------------------------

    def _call_once(
        self, messages: list[BaseMessage], kwargs: dict[str, Any]
    ) -> tuple[AIMessage, Any]:
        if self.method == "tool_calling":
            assert self._tool_model is not None and self._schema_tool is not None
            tool_choice = {
                "type": "function",
                "function": {"name": self._schema_tool.name},
            }
            message = self._tool_model.invoke(messages, **{**kwargs, "tool_choice": tool_choice})
            return message, self._parse_tool_call(message)
        response_format = self._response_format()
        message = self._bound.invoke(
            self._with_instruction(messages), **{**kwargs, "response_format": response_format}
        )
        return message, self._parse_text(message.text)

    async def _acall_once(
        self, messages: list[BaseMessage], kwargs: dict[str, Any]
    ) -> tuple[AIMessage, Any]:
        if self.method == "tool_calling":
            assert self._tool_model is not None and self._schema_tool is not None
            tool_choice = {
                "type": "function",
                "function": {"name": self._schema_tool.name},
            }
            message = await self._tool_model.ainvoke(
                messages, **{**kwargs, "tool_choice": tool_choice}
            )
            return message, self._parse_tool_call(message)
        response_format = self._response_format()
        message = await self._bound.ainvoke(
            self._with_instruction(messages),
            **{**kwargs, "response_format": response_format},
        )
        return message, self._parse_text(message.text)

    def _response_format(self) -> dict[str, Any]:
        if self.method == "json_schema":
            return {
                "type": "json_schema",
                "json_schema": {
                    "name": self._resolved.name,
                    "schema": self._resolved.json_schema,
                    "strict": True,
                },
            }
        return {"type": "json_object"}

    # -- streaming helpers --------------------------------------------------

    def _stream_native(
        self, messages: Sequence[BaseMessage], kwargs: dict[str, Any]
    ) -> Iterator[Any]:
        response_format = self._response_format()
        accumulated = ""
        last_partial: Any = _UNSET
        for chunk in self._bound.stream(
            self._with_instruction(messages), **{**kwargs, "response_format": response_format}
        ):
            delta = chunk.text
            if not delta:
                continue
            accumulated += delta
            partial = _extract_partial_json(accumulated)
            if partial is not None and (last_partial is _UNSET or partial != last_partial):
                last_partial = partial
                yield partial
        final = parse_structured_json_text(self._resolved, accumulated)
        if last_partial is _UNSET or final != last_partial:
            yield final

    async def _astream_native(
        self, messages: Sequence[BaseMessage], kwargs: dict[str, Any]
    ) -> AsyncIterator[Any]:
        response_format = self._response_format()
        accumulated = ""
        last_partial: Any = _UNSET
        async for chunk in self._bound.astream(
            self._with_instruction(messages),
            **{**kwargs, "response_format": response_format},
        ):
            delta = chunk.text
            if not delta:
                continue
            accumulated += delta
            partial = _extract_partial_json(accumulated)
            if partial is not None and (last_partial is _UNSET or partial != last_partial):
                last_partial = partial
                yield partial
        final = parse_structured_json_text(self._resolved, accumulated)
        if last_partial is _UNSET or final != last_partial:
            yield final

    @staticmethod
    def _tool_chunk_target(groups: dict[Any, dict[str, Any]], order: list[Any], name: str) -> Any:
        for key in order:
            if groups[key]["name"] == name:
                return key
        return None

    @staticmethod
    def _feed_tool_chunks(chunk: Any, groups: dict[Any, dict[str, Any]], order: list[Any]) -> None:
        for tool_call_chunk in chunk.tool_call_chunks:
            key = tool_call_chunk.get("index")
            if key is None:
                key = tool_call_chunk.get("id")
            if key is None:
                key = "__anon"
            if key not in groups:
                groups[key] = {"name": None, "args": ""}
                order.append(key)
            group = groups[key]
            if tool_call_chunk.get("name"):
                group["name"] = tool_call_chunk["name"]
            args = tool_call_chunk.get("args")
            if isinstance(args, str):
                group["args"] += args

    def _stream_tool(
        self, messages: Sequence[BaseMessage], kwargs: dict[str, Any]
    ) -> Iterator[Any]:
        assert self._tool_model is not None and self._schema_tool is not None
        tool_name = self._schema_tool.name
        tool_choice = {"type": "function", "function": {"name": tool_name}}
        groups: dict[Any, dict[str, Any]] = {}
        order: list[Any] = []
        last_partial: Any = _UNSET
        for chunk in self._tool_model.stream(messages, **{**kwargs, "tool_choice": tool_choice}):
            self._feed_tool_chunks(chunk, groups, order)
            target = self._tool_chunk_target(groups, order, tool_name)
            if target is None:
                continue
            partial = _extract_partial_json(groups[target]["args"])
            if partial is not None and (last_partial is _UNSET or partial != last_partial):
                last_partial = partial
                yield partial
        target = self._tool_chunk_target(groups, order, tool_name)
        if target is None:
            raise StructuredOutputError(
                f"model did not call the structured output tool {tool_name!r}",
                raw_output=None,
                schema=self._resolved.json_schema,
            )
        raw_args = groups[target]["args"]
        try:
            data = json.loads(raw_args) if raw_args.strip() else None
        except json.JSONDecodeError as exc:
            raise StructuredOutputError(
                f"structured output tool arguments are not valid JSON: {exc}",
                raw_output=raw_args,
                schema=self._resolved.json_schema,
                validation_error=exc,
            ) from exc
        final = validate_structured_data(self._resolved, data)
        if last_partial is _UNSET or final != last_partial:
            yield final

    async def _astream_tool(
        self, messages: Sequence[BaseMessage], kwargs: dict[str, Any]
    ) -> AsyncIterator[Any]:
        assert self._tool_model is not None and self._schema_tool is not None
        tool_name = self._schema_tool.name
        tool_choice = {"type": "function", "function": {"name": tool_name}}
        groups: dict[Any, dict[str, Any]] = {}
        order: list[Any] = []
        last_partial: Any = _UNSET
        async for chunk in self._tool_model.astream(
            messages, **{**kwargs, "tool_choice": tool_choice}
        ):
            self._feed_tool_chunks(chunk, groups, order)
            target = self._tool_chunk_target(groups, order, tool_name)
            if target is None:
                continue
            partial = _extract_partial_json(groups[target]["args"])
            if partial is not None and (last_partial is _UNSET or partial != last_partial):
                last_partial = partial
                yield partial
        target = self._tool_chunk_target(groups, order, tool_name)
        if target is None:
            raise StructuredOutputError(
                f"model did not call the structured output tool {tool_name!r}",
                raw_output=None,
                schema=self._resolved.json_schema,
            )
        raw_args = groups[target]["args"]
        try:
            data = json.loads(raw_args) if raw_args.strip() else None
        except json.JSONDecodeError as exc:
            raise StructuredOutputError(
                f"structured output tool arguments are not valid JSON: {exc}",
                raw_output=raw_args,
                schema=self._resolved.json_schema,
                validation_error=exc,
            ) from exc
        final = validate_structured_data(self._resolved, data)
        if last_partial is _UNSET or final != last_partial:
            yield final

    # -- parsing / validation ----------------------------------------------

    def _parse_text(self, text: str) -> Any:
        return parse_structured_json_text(self._resolved, text)

    def _parse_tool_call(self, message: AIMessage) -> Any:
        assert self._schema_tool is not None
        for tool_call in message.tool_calls:
            if tool_call.get("name") != self._schema_tool.name:
                continue
            args = tool_call.get("args")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError as exc:
                    raise StructuredOutputError(
                        f"structured output tool arguments are not valid JSON: {exc}",
                        raw_output=args,
                        schema=self._resolved.json_schema,
                        validation_error=exc,
                    ) from exc
            return self._validate(args)
        raise StructuredOutputError(
            f"model did not call the structured output tool {self._schema_tool.name!r}",
            raw_output=message,
            schema=self._resolved.json_schema,
        )

    def _validate(self, data: Any) -> Any:
        return validate_structured_data(self._resolved, data)
