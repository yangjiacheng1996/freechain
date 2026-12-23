"""LLM-based tool selector middleware (AGENTS.md Q81, M3 P3).

Before the main model call, a (possibly smaller) selection model picks the
most relevant subset of the available tools for the latest user message.
The main model then only sees the selected tools (plus ``always_include``).

When the selection model declares structured-output support, freechain's
structured-output path is used with a schema enumerating valid tool names.
Otherwise the selector falls back to a JSON prompt over the tool list so it
works with any chat model (including the offline ``FakeChatModel``).
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, TypeAlias

from freechain.chat_models import BaseChatModel, init_chat_model
from freechain.chat_models.errors import StructuredOutputError
from freechain.chat_models.profile import (
    StructuredOutputMethod,
    select_structured_output_method,
)
from freechain.messages import AIMessage, HumanMessage, SystemMessage
from freechain.tools import Tool

from .base import AgentMiddleware, ModelRequest

__all__ = [
    "DEFAULT_SYSTEM_PROMPT",
    "LLMToolSelectorMiddleware",
    "OnParsingFailure",
]

DEFAULT_SYSTEM_PROMPT = (
    "Your goal is to select the most relevant tools for answering the user's query."
)

OnParsingFailure: TypeAlias = (
    Literal["error", "none", "all"] | Sequence[str] | Callable[[Any], Sequence[str]]
)


@dataclass(frozen=True)
class _SelectionRequest:
    available_tools: list[Tool]
    system_message: str
    last_user_message: HumanMessage
    model: BaseChatModel
    valid_tool_names: list[str]


def _is_valid_selection_response(response: Any) -> bool:
    return isinstance(response, Mapping) and isinstance(response.get("tools"), list)


def _selection_schema(valid_names: Sequence[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "tools": {
                "type": "array",
                "items": {"type": "string", "enum": list(valid_names)},
                "description": "Tools to use. Place the most relevant tools first.",
            }
        },
        "required": ["tools"],
        "additionalProperties": False,
    }


def _render_tool_list(tools: Sequence[Tool]) -> str:
    return "\n".join(f"- {tool.name}: {tool.description}" for tool in tools)


def _parse_json_response(text: str) -> Any:
    stripped = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, re.DOTALL)
    if fence:
        stripped = fence.group(1)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start == -1 or end <= start:
            return None
        try:
            return json.loads(stripped[start : end + 1])
        except json.JSONDecodeError:
            return None


class LLMToolSelectorMiddleware(AgentMiddleware):
    """Use an LLM to filter the agent's tool list per model call."""

    def __init__(
        self,
        *,
        model: str | BaseChatModel | None = None,
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        max_tools: int | None = None,
        always_include: Sequence[str] | None = None,
        max_retries: int = 1,
        on_parsing_failure: OnParsingFailure = "error",
    ) -> None:
        if max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if max_tools is not None and max_tools < 0:
            raise ValueError("max_tools must be >= 0")
        if isinstance(model, str):
            model = init_chat_model(model)
        if model is not None and not isinstance(model, BaseChatModel):
            raise TypeError(
                "LLMToolSelectorMiddleware model must be a BaseChatModel, "
                "provider:model string, or None"
            )
        self.model = model
        self.system_prompt = system_prompt
        self.max_tools = max_tools
        self.always_include = list(always_include or ())
        self.max_retries = max_retries
        if on_parsing_failure not in ("error", "none", "all") and not (
            callable(on_parsing_failure)
            or (
                not isinstance(on_parsing_failure, str) and isinstance(on_parsing_failure, Sequence)
            )
        ):
            raise ValueError(
                "on_parsing_failure must be 'error', 'none', 'all', a sequence of "
                "tool names, or a callable"
            )
        self.on_parsing_failure = on_parsing_failure

    def _prepare(self, request: ModelRequest) -> _SelectionRequest | None:
        if not request.tools:
            return None
        tools = list(request.tools)
        available_names = {tool.name for tool in tools}
        if self.always_include:
            missing = [name for name in self.always_include if name not in available_names]
            if missing:
                raise ValueError(
                    f"Tools in always_include not found in request: {missing}. "
                    f"Available tools: {sorted(available_names)}"
                )
        available = [tool for tool in tools if tool.name not in self.always_include]
        if not available:
            return None
        system_message = self.system_prompt
        if self.max_tools is not None:
            system_message += (
                "\nIMPORTANT: List the tool names in order of relevance, with the "
                f"most relevant first. If you exceed the maximum number of tools, "
                f"only the first {self.max_tools} will be used."
            )
        last_user: HumanMessage | None = None
        for message in reversed(request.messages):
            if isinstance(message, HumanMessage):
                last_user = message
                break
        if last_user is None:
            raise AssertionError("No user message found in request messages")
        model = self.model if self.model is not None else request.model
        if model is None:  # pragma: no cover - factory always supplies a model
            raise ValueError("LLMToolSelectorMiddleware has no model to use for selection")
        return _SelectionRequest(
            available_tools=available,
            system_message=system_message,
            last_user_message=last_user,
            model=model,
            valid_tool_names=[tool.name for tool in available],
        )

    def _structured_method(self, model: BaseChatModel) -> StructuredOutputMethod | None:
        try:
            return select_structured_output_method(model.model_profile, None)
        except ValueError:
            return None

    def _fallback_prompt(self, selection: _SelectionRequest) -> str:
        return (
            f"{selection.system_message}\n\n"
            f"Available tools:\n{_render_tool_list(selection.available_tools)}\n\n"
            'Respond with a JSON object only: {"tools": ["tool_name", ...]}.'
        )

    def _call_selection_sync(self, selection: _SelectionRequest) -> tuple[Any, Any]:
        schema = _selection_schema(selection.valid_tool_names)
        method = self._structured_method(selection.model)
        if method is not None:
            structured = selection.model.with_structured_output(schema, method=method)
            try:
                parsed = structured.invoke(
                    [
                        SystemMessage(content=selection.system_message),
                        selection.last_user_message,
                    ]
                )
                return parsed, parsed
            except StructuredOutputError as exc:
                return None, exc
        prompt = self._fallback_prompt(selection)
        response = selection.model.invoke(
            [SystemMessage(content=prompt), selection.last_user_message]
        )
        text = response.text if isinstance(response, AIMessage) else str(response.content)
        parsed = _parse_json_response(text)
        return parsed, text

    async def _call_selection_async(self, selection: _SelectionRequest) -> tuple[Any, Any]:
        schema = _selection_schema(selection.valid_tool_names)
        method = self._structured_method(selection.model)
        if method is not None:
            structured = selection.model.with_structured_output(schema, method=method)
            try:
                parsed = await structured.ainvoke(
                    [
                        SystemMessage(content=selection.system_message),
                        selection.last_user_message,
                    ]
                )
                return parsed, parsed
            except StructuredOutputError as exc:
                return None, exc
        prompt = self._fallback_prompt(selection)
        response = await selection.model.ainvoke(
            [SystemMessage(content=prompt), selection.last_user_message]
        )
        text = response.text if isinstance(response, AIMessage) else str(response.content)
        parsed = _parse_json_response(text)
        return parsed, text

    def _process_response(
        self,
        response: Mapping[str, Any],
        selection: _SelectionRequest,
        request: ModelRequest,
        *,
        apply_max_tools: bool = True,
    ) -> ModelRequest:
        selected_names: list[str] = []
        invalid: list[Any] = []
        cap = self.max_tools if apply_max_tools else None
        for name in response.get("tools", []):
            if name not in selection.valid_tool_names:
                invalid.append(name)
                continue
            if name not in selected_names and (cap is None or len(selected_names) < cap):
                selected_names.append(name)
        if invalid:
            raise ValueError(f"Model selected invalid tools: {invalid}")
        selected = [tool for tool in selection.available_tools if tool.name in selected_names]
        always_included = [tool for tool in request.tools if tool.name in self.always_include]
        return request.override(tools=[*selected, *always_included])

    def _resolve_parsing_failure(self, response: Any, valid_names: list[str]) -> list[str]:
        failure = self.on_parsing_failure
        if failure == "error":
            raise ValueError(
                "LLMToolSelectorMiddleware: selection model returned a malformed response "
                f"after {self.max_retries} retries (expected an object with a 'tools' "
                f"list): {response!r}"
            )
        if failure == "none":
            return []
        if failure == "all":
            return list(valid_names)
        if callable(failure):
            return list(failure(response))
        return list(failure)

    def _finish(
        self,
        selection: _SelectionRequest,
        parsed: Any,
        last_raw: Any,
        request: ModelRequest,
    ) -> ModelRequest:
        if _is_valid_selection_response(parsed):
            return self._process_response(parsed, selection, request)
        fallback = self._resolve_parsing_failure(last_raw, selection.valid_tool_names)
        return self._process_response(
            {"tools": fallback},
            selection,
            request,
            apply_max_tools=False,
        )

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], AIMessage],
    ) -> AIMessage:
        selection = self._prepare(request)
        if selection is None:
            return handler(request)
        parsed, last_raw = self._call_selection_sync(selection)
        attempts = 0
        while not _is_valid_selection_response(parsed) and attempts < self.max_retries:
            parsed, last_raw = self._call_selection_sync(selection)
            attempts += 1
        return handler(self._finish(selection, parsed, last_raw, request))

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[AIMessage]],
    ) -> AIMessage:
        selection = self._prepare(request)
        if selection is None:
            return await handler(request)
        parsed, last_raw = await self._call_selection_async(selection)
        attempts = 0
        while not _is_valid_selection_response(parsed) and attempts < self.max_retries:
            parsed, last_raw = await self._call_selection_async(selection)
            attempts += 1
        return await handler(self._finish(selection, parsed, last_raw, request))
