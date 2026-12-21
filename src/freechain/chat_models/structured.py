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
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, get_type_hints, is_typeddict

from pydantic import BaseModel, ValidationError, create_model

from freechain.messages import AIMessage, BaseMessage, HumanMessage
from freechain.tools import Tool

from .base import BaseChatModel
from .errors import StructuredOutputError
from .profile import StructuredOutputMethod, select_structured_output_method

__all__ = [
    "StructuredOutputError",
    "StructuredOutputModel",
    "StructuredOutputResult",
    "build_schema_tool",
    "parse_structured_json_text",
    "resolve_schema",
    "validate_structured_data",
]

SchemaInput = Any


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


class StructuredOutputModel:
    """Structured-output view over a chat model (returned by
    :meth:`BaseChatModel.with_structured_output`).

    Supports ``invoke`` / ``ainvoke`` (returning the parsed object) and
    ``invoke_result`` / ``ainvoke_result`` (returning the parsed object together
    with the underlying :class:`AIMessage`).  Streaming is not supported for
    structured output — call the underlying model directly if you need it.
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
        if self.method == "tool_calling":
            self._schema_tool = build_schema_tool(self._resolved)
            self._tool_model = bound.bind_tools([self._schema_tool])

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
        message = self._bound.invoke(messages, **{**kwargs, "response_format": response_format})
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
            messages, **{**kwargs, "response_format": response_format}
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
