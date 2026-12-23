"""PII detection / redaction middleware (AGENTS.md Q81, M3 P2).

Built-in detectors: ``email``, ``credit_card`` (Luhn validated), ``ip``,
``mac_address`` and ``url``.  Custom types use a regex string or a callable
detector returning :class:`PIIMatch` dicts.  Strategies: ``redact``, ``mask``,
``hash`` and ``block`` (raises :class:`PIIDetectionError`).

Hooks run in the wrapper track (zero graph nodes):

* ``apply_to_input`` redacts human messages in the model request;
* ``apply_to_output`` redacts the model reply before it is written to state;
* ``apply_to_tool_results`` redacts tool results before they enter state.
"""

from __future__ import annotations

import hashlib
import ipaddress
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, Literal, TypedDict

from freegraph.contracts import Command

from freechain.chat_models.errors import ModelError
from freechain.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from freechain.tools.base import ToolCallRequest

from .base import AgentMiddleware, ModelRequest

__all__ = [
    "PIIDetectionError",
    "PIIMatch",
    "PIIMiddleware",
    "Strategy",
    "detect_credit_card",
    "detect_email",
    "detect_ip",
    "detect_mac_address",
    "detect_url",
]

Strategy = Literal["block", "redact", "mask", "hash"]


class PIIMatch(TypedDict):
    """A single detected PII span."""

    type: str
    value: str
    start: int
    end: int


Detector = Callable[[str], list[PIIMatch]]


class PIIDetectionError(ModelError):
    """Raised by the ``block`` strategy when PII is detected."""

    def __init__(self, pii_type: str, matches: Sequence[PIIMatch]) -> None:
        self.pii_type = pii_type
        self.matches = list(matches)
        super().__init__(f"Detected {len(self.matches)} instance(s) of {pii_type} in text content")


def _matches_for(pattern: str, pii_type: str, content: str) -> list[PIIMatch]:
    return [
        PIIMatch(
            type=pii_type,
            value=match.group(),
            start=match.start(),
            end=match.end(),
        )
        for match in re.finditer(pattern, content)
    ]


def detect_email(content: str) -> list[PIIMatch]:
    """Detect email addresses."""
    return _matches_for(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "email", content)


def _passes_luhn(value: str) -> bool:
    digits = [int(ch) for ch in value if ch.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def detect_credit_card(content: str) -> list[PIIMatch]:
    """Detect credit card numbers with Luhn validation."""
    pattern = r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"
    matches: list[PIIMatch] = []
    for match in re.finditer(pattern, content):
        if _passes_luhn(match.group()):
            matches.append(
                PIIMatch(
                    type="credit_card",
                    value=match.group(),
                    start=match.start(),
                    end=match.end(),
                )
            )
    return matches


def detect_ip(content: str) -> list[PIIMatch]:
    """Detect IPv4 / IPv6 addresses validated with ``ipaddress``."""
    ipv4_pattern = r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b"
    ipv6_pattern = (
        r"(?<![\w:])[0-9A-Fa-f]*:[0-9A-Fa-f]*:[0-9A-Fa-f:]*"
        r"(?:\.[0-9]{1,3}){0,3}(?![\w:]|\.\w)"
    )
    matches: list[PIIMatch] = []
    for match in re.finditer(f"{ipv6_pattern}|{ipv4_pattern}", content):
        candidate = match.group()
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            continue
        matches.append(
            PIIMatch(
                type="ip",
                value=candidate,
                start=match.start(),
                end=match.end(),
            )
        )
    return matches


def detect_mac_address(content: str) -> list[PIIMatch]:
    """Detect MAC addresses."""
    return _matches_for(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b", "mac_address", content)


def detect_url(content: str) -> list[PIIMatch]:
    """Detect http(s) URLs and bare domains."""
    matches: list[PIIMatch] = []
    scheme_pattern = r"https?://[^\s<>\"{}|\\^`\[\]]+"
    for match in re.finditer(scheme_pattern, content):
        value = match.group()
        scheme, _, rest = value.partition("://")
        netloc = rest.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
        if scheme in {"http", "https"} and netloc:
            matches.append(
                PIIMatch(
                    type="url",
                    value=match.group(),
                    start=match.start(),
                    end=match.end(),
                )
            )
    bare_pattern = (
        r"(?<![@\w.])(?:www\.)?[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
        r"(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+(?:/[^\s]*)?"
    )
    for match in re.finditer(bare_pattern, content):
        start, end = match.start(), match.end()
        if any(
            existing["start"] <= start < existing["end"]
            or existing["start"] < end <= existing["end"]
            for existing in matches
        ):
            continue
        matches.append(
            PIIMatch(
                type="url",
                value=match.group(),
                start=start,
                end=end,
            )
        )
    return matches


_BUILTIN_DETECTORS: dict[str, Detector] = {
    "email": detect_email,
    "credit_card": detect_credit_card,
    "ip": detect_ip,
    "mac_address": detect_mac_address,
    "url": detect_url,
}


def _mask_value(pii_type: str, value: str) -> str:
    if pii_type == "email":
        parts = value.split("@")
        if len(parts) == 2:
            domain_parts = parts[1].split(".")
            if len(domain_parts) > 1:
                return f"{parts[0]}@****.{domain_parts[-1]}"
            return f"{parts[0]}@****"
        return "****"
    if pii_type == "credit_card":
        digits = "".join(ch for ch in value if ch.isdigit())
        separator = "-" if "-" in value else " " if " " in value else ""
        if separator:
            return f"****{separator}****{separator}****{separator}{digits[-4:]}"
        return f"************{digits[-4:]}"
    if pii_type == "ip":
        octets = value.split(".")
        if ":" not in value and len(octets) == 4:
            return f"*.*.*.{octets[-1]}"
        return "****"
    if len(value) <= 4:
        return "*" * len(value)
    return "*" * (len(value) - 4) + value[-4:]


def _apply_strategy(content: str, matches: list[PIIMatch], strategy: Strategy) -> str:
    if not matches:
        return content
    if strategy == "block":
        raise PIIDetectionError(matches[0]["type"], matches)
    result = content
    for match in sorted(matches, key=lambda item: item["start"], reverse=True):
        if strategy == "redact":
            replacement = f"[REDACTED_{match['type'].upper()}]"
        elif strategy == "mask":
            replacement = _mask_value(match["type"], match["value"])
        elif strategy == "hash":
            digest = hashlib.sha256(match["value"].encode()).hexdigest()[:8]
            replacement = f"<{match['type']}_hash:{digest}>"
        else:
            raise ValueError(f"Unknown redaction strategy: {strategy}")
        result = result[: match["start"]] + replacement + result[match["end"] :]
    return result


def _resolve_detector(pii_type: str, detector: Detector | str | None) -> Detector:
    if isinstance(detector, str):
        compiled = re.compile(detector)

        def regex_detector(content: str) -> list[PIIMatch]:
            return [
                PIIMatch(
                    type=pii_type,
                    value=match.group(),
                    start=match.start(),
                    end=match.end(),
                )
                for match in compiled.finditer(content)
            ]

        return regex_detector
    if detector is None:
        builtin = _BUILTIN_DETECTORS.get(pii_type)
        if builtin is None:
            raise ValueError(
                f"unknown pii_type {pii_type!r}; provide a detector (regex or callable) "
                f"or use one of {sorted(_BUILTIN_DETECTORS)}"
            )
        return builtin
    if not callable(detector):
        raise TypeError("PII detector must be a regex string or callable")
    return detector


def _redact_content(content: Any, detector: Detector, strategy: Strategy) -> Any:
    if isinstance(content, str):
        return _apply_strategy(content, detector(content), strategy)
    if isinstance(content, list):
        new_blocks: list[Any] = []
        for block in content:
            if isinstance(block, str):
                new_blocks.append(_apply_strategy(block, detector(block), strategy))
            elif isinstance(block, Mapping) and isinstance(block.get("text"), str):
                updated = dict(block)
                updated["text"] = _apply_strategy(block["text"], detector(block["text"]), strategy)
                new_blocks.append(updated)
            else:
                new_blocks.append(block)
        return new_blocks
    return content


def _redact_message(message: BaseMessage, detector: Detector, strategy: Strategy) -> BaseMessage:
    new_content = _redact_content(message.content, detector, strategy)
    if new_content == message.content:
        return message
    return message.model_copy(update={"content": new_content})


def _redact_value(value: Any, detector: Detector, strategy: Strategy) -> Any:
    if isinstance(value, BaseMessage):
        return _redact_message(value, detector, strategy)
    if isinstance(value, list):
        return [_redact_value(item, detector, strategy) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(item, detector, strategy) for item in value)
    if isinstance(value, Mapping):
        return {key: _redact_value(item, detector, strategy) for key, item in value.items()}
    return value


class PIIMiddleware(AgentMiddleware):
    """Detect and handle PII in inputs, model replies and tool results."""

    def __init__(
        self,
        pii_type: str,
        *,
        strategy: Strategy = "redact",
        detector: Detector | str | None = None,
        apply_to_input: bool = True,
        apply_to_output: bool = False,
        apply_to_tool_results: bool = False,
    ) -> None:
        if not isinstance(pii_type, str) or not pii_type:
            raise ValueError("pii_type must be a non-empty string")
        if strategy not in ("block", "redact", "mask", "hash"):
            raise ValueError("strategy must be one of 'block', 'redact', 'mask', 'hash'")
        self.pii_type = pii_type
        self.strategy: Strategy = strategy
        self.detector: Detector = _resolve_detector(pii_type, detector)
        self.apply_to_input = apply_to_input
        self.apply_to_output = apply_to_output
        self.apply_to_tool_results = apply_to_tool_results

    @property
    def name(self) -> str:
        return f"PIIMiddleware[{self.pii_type}]"

    def _redact(self, message: BaseMessage) -> BaseMessage:
        return _redact_message(message, self.detector, self.strategy)

    def redact_text(self, content: str) -> str:
        """Redact PII from arbitrary text (wire-level primitive).

        Use this when consuming raw model streams or any text outside the agent
        pipeline: apply it per chunk.  Spans split across chunk boundaries are
        best-effort (detected per chunk); the agent pipeline itself redacts
        whole messages and is covered by stream regression tests.
        """
        return _apply_strategy(content, self.detector(content), self.strategy)

    def _redact_request(self, request: ModelRequest) -> ModelRequest:
        if not self.apply_to_input:
            return request
        changed = False
        messages: list[BaseMessage] = []
        for message in request.messages:
            if isinstance(message, HumanMessage):
                updated = self._redact(message)
                changed = changed or updated is not message
                messages.append(updated)
            else:
                messages.append(message)
        if not changed:
            return request
        return request.override(messages=messages)

    def before_model(self, state: Mapping[str, Any], runtime: Any) -> dict[str, Any] | None:
        """Redact input / historical tool-result messages persisted in state."""
        if not self.apply_to_input and not self.apply_to_tool_results:
            return None
        messages = list(state.get("messages", []))
        if not messages:
            return None
        new_messages = list(messages)
        changed = False
        if self.apply_to_input:
            for index, message in enumerate(messages):
                if not isinstance(message, HumanMessage):
                    continue
                updated = self._redact(message)
                if updated is not message:
                    new_messages[index] = updated
                    changed = True
        if self.apply_to_tool_results:
            last_ai_index: int | None = None
            for index in range(len(messages) - 1, -1, -1):
                if isinstance(messages[index], AIMessage):
                    last_ai_index = index
                    break
            if last_ai_index is not None:
                for index in range(last_ai_index + 1, len(messages)):
                    message = messages[index]
                    if not isinstance(message, ToolMessage):
                        continue
                    updated = self._redact(message)
                    if updated is not message:
                        new_messages[index] = updated
                        changed = True
        if not changed:
            return None
        return {"messages": new_messages}

    def _redact_tool_result(self, result: ToolMessage | Command[Any]) -> ToolMessage | Command[Any]:
        if not self.apply_to_tool_results:
            return result
        if isinstance(result, Command):
            if result.update is None:
                return result
            new_update = _redact_value(result.update, self.detector, self.strategy)
            return Command(
                goto=result.goto,
                update=new_update,
                resume=result.resume,
                graph=result.graph,
            )
        updated = self._redact(result)
        assert isinstance(updated, ToolMessage)
        return updated

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], AIMessage],
    ) -> AIMessage:
        response = handler(self._redact_request(request))
        if self.apply_to_output:
            updated = self._redact(response)
            assert isinstance(updated, AIMessage)
            return updated
        return response

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[AIMessage]],
    ) -> AIMessage:
        response = await handler(self._redact_request(request))
        if self.apply_to_output:
            updated = self._redact(response)
            assert isinstance(updated, AIMessage)
            return updated
        return response

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        return self._redact_tool_result(handler(request))

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
    ) -> ToolMessage | Command[Any]:
        return self._redact_tool_result(await handler(request))
