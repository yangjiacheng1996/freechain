"""Generic user-interaction protocol (shared by approval and question middleware).

A small, versioned, JSON-native request/response protocol for "pause the run,
ask the user to answer choice/form questions, resume with structured
answers".  It is **not** an ``AgentMiddleware`` and does not depend on the
frozen :class:`~freechain.agents.middleware.HumanInTheLoopMiddleware` — the
two new middleware (``ToolPermissionPolicyMiddleware`` and
``AskUserQuestionMiddleware``) reuse these primitives, while HITL keeps its
own LangChain-compatible payload untouched.

Request payload (stored in the interrupt checkpoint as plain JSON)::

    {
      "version": 1,
      "kind": "tool_approval" | "question",
      "id": "<content-hash id, stable across interrupt re-execution; override with interaction_id>",
      "title": "...",
      "description": "...",
      "questions": [
        {
          "id": "decision",
          "label": "Approve this tool call?",
          "type": "single_select" | "multi_select" | "text" | "boolean",
          "options": [{"value": "approve", "label": "Approve", "description": "..."}],
          "allow_custom": false,
          "required": true,
          "default": null
        }
      ],
      "metadata": {"tool_name": "...", "risk": "high", "...": "..."}
    }

Response payload::

    {"version": 1, "id": "<same interaction id>", "cancelled": false,
     "answers": {"decision": "approve"}}

Pause/resume uses freegraph's ``interrupt(payload)`` and
``Command(resume=response)`` (a checkpointer must be attached to the agent;
the consuming middleware declares ``requires_checkpointer = True``).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from freegraph.contracts import Command
from freegraph.graph import interrupt

from freechain.tools.base import ToolMiddlewareError

__all__ = [
    "INTERACTION_PROTOCOL_VERSION",
    "InteractionError",
    "InteractionKind",
    "InteractionValidationError",
    "QuestionType",
    "answer_values",
    "make_interaction_request",
    "make_interaction_response",
    "request_interaction",
    "resume_with_interaction",
    "validate_interaction_request",
    "validate_interaction_response",
]

#: Version of the interaction request/response schema.
INTERACTION_PROTOCOL_VERSION = 1
InteractionKind = Literal["tool_approval", "question"]
QuestionType = Literal["single_select", "multi_select", "text", "boolean"]

_QUESTION_TYPES: frozenset[str] = frozenset({"single_select", "multi_select", "text", "boolean"})
_SELECT_TYPES: frozenset[str] = frozenset({"single_select", "multi_select"})


class InteractionError(ToolMiddlewareError):
    """Base error for the generic user-interaction protocol."""


class InteractionValidationError(InteractionError):
    """Malformed request, unsupported version, or invalid user response."""


def _fail(message: str) -> InteractionValidationError:
    return InteractionValidationError(message)


def _validate_option(option: Any) -> dict[str, Any]:
    if not isinstance(option, Mapping):
        raise _fail(f"interaction option must be a mapping; got {type(option).__name__}")
    value = option.get("value")
    label = option.get("label")
    if not isinstance(value, str) or not value:
        raise _fail("interaction option 'value' must be a non-empty string")
    if not isinstance(label, str) or not label:
        raise _fail("interaction option 'label' must be a non-empty string")
    description = option.get("description", "")
    if not isinstance(description, str):
        raise _fail("interaction option 'description' must be a string")
    return {"value": value, "label": label, "description": description}


def _validate_question(question: Any) -> dict[str, Any]:
    if not isinstance(question, Mapping):
        raise _fail(f"interaction question must be a mapping; got {type(question).__name__}")
    qid = question.get("id")
    label = question.get("label")
    qtype = question.get("type")
    if not isinstance(qid, str) or not qid:
        raise _fail("interaction question 'id' must be a non-empty string")
    if not isinstance(label, str) or not label:
        raise _fail(f"interaction question {qid!r}: 'label' must be a non-empty string")
    if qtype not in _QUESTION_TYPES:
        raise _fail(
            f"interaction question {qid!r}: unsupported type {qtype!r}; "
            f"expected one of {sorted(_QUESTION_TYPES)}"
        )
    allow_custom = question.get("allow_custom", False)
    if not isinstance(allow_custom, bool):
        raise _fail(f"interaction question {qid!r}: 'allow_custom' must be a bool")
    required = question.get("required", True)
    if not isinstance(required, bool):
        raise _fail(f"interaction question {qid!r}: 'required' must be a bool")
    raw_options = question.get("options", [])
    if raw_options is None:
        raw_options = []
    if isinstance(raw_options, (str, bytes)) or not isinstance(raw_options, Sequence):
        raise _fail(f"interaction question {qid!r}: 'options' must be a sequence")
    options = [_validate_option(item) for item in raw_options]
    values = [item["value"] for item in options]
    if len(set(values)) != len(values):
        raise _fail(f"interaction question {qid!r}: duplicate option values")
    if qtype in _SELECT_TYPES and not options:
        raise _fail(f"interaction question {qid!r}: select questions need at least one option")
    if qtype not in _SELECT_TYPES and options:
        raise _fail(f"interaction question {qid!r}: {qtype} questions take no options")
    validated: dict[str, Any] = {
        "id": qid,
        "label": label,
        "type": qtype,
        "options": options,
        "allow_custom": allow_custom,
        "required": required,
    }
    if "default" in question and question["default"] is not None:
        default_value = question["default"]
        if not _answer_allowed(validated, default_value):
            raise _fail(
                f"interaction question {qid!r}: default {default_value!r} is not a valid "
                f"answer for type {qtype!r}"
            )
        if qtype == "text" and required and not default_value:
            raise _fail(
                f"interaction question {qid!r}: default for a required text question "
                "must not be empty"
            )
        validated["default"] = default_value
    return validated


def validate_interaction_request(request: Mapping[str, Any]) -> None:
    """Validate a request payload; raise :class:`InteractionValidationError`."""
    if not isinstance(request, Mapping):
        raise _fail(f"interaction request must be a mapping; got {type(request).__name__}")
    version = request.get("version")
    if version != INTERACTION_PROTOCOL_VERSION:
        raise _fail(
            f"unsupported interaction protocol version {version!r}; "
            f"supported: {INTERACTION_PROTOCOL_VERSION}"
        )
    kind = request.get("kind")
    if kind not in ("tool_approval", "question"):
        raise _fail(
            f"unsupported interaction kind {kind!r}; expected 'tool_approval' or 'question'"
        )
    iid = request.get("id")
    if not isinstance(iid, str) or not iid:
        raise _fail("interaction 'id' must be a non-empty string")
    title = request.get("title")
    if not isinstance(title, str) or not title:
        raise _fail("interaction 'title' must be a non-empty string")
    description = request.get("description", "")
    if not isinstance(description, str):
        raise _fail("interaction 'description' must be a string")
    questions_raw = request.get("questions")
    if (
        isinstance(questions_raw, (str, bytes))
        or not isinstance(questions_raw, Sequence)
        or not questions_raw
    ):
        raise _fail("interaction 'questions' must be a non-empty sequence")
    seen: set[str] = set()
    for question in questions_raw:
        validated = _validate_question(question)
        qid = validated["id"]
        if qid in seen:
            raise _fail(f"duplicate interaction question id {qid!r}")
        seen.add(qid)
    metadata = request.get("metadata", {})
    if metadata is not None and not isinstance(metadata, Mapping):
        raise _fail("interaction 'metadata' must be a mapping")


def _default_interaction_id(
    kind: str,
    title: str,
    description: str,
    questions: Sequence[Mapping[str, Any]],
    metadata: Mapping[str, Any],
) -> str:
    """Deterministic id derived from the request content.

    The graph node re-executes from the top when an interrupt resumes, so the
    request must be rebuilt with the *same* id (the response carries it).
    Callers needing a distinct id per call (e.g. the same question asked
    twice) pass ``interaction_id`` explicitly.
    """
    material = json.dumps(
        {
            "kind": kind,
            "title": title,
            "description": description,
            "questions": list(questions),
            "metadata": dict(metadata),
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return f"int-{digest[:24]}"


def make_interaction_request(
    *,
    kind: InteractionKind,
    questions: Sequence[Mapping[str, Any]],
    title: str,
    description: str = "",
    metadata: Mapping[str, Any] | None = None,
    interaction_id: str | None = None,
) -> dict[str, Any]:
    """Build and validate an interaction request dict."""
    meta = dict(metadata or {})
    normalized_questions = [_validate_question(question) for question in questions]
    request: dict[str, Any] = {
        "version": INTERACTION_PROTOCOL_VERSION,
        "kind": kind,
        "id": interaction_id
        or _default_interaction_id(kind, title, description, normalized_questions, meta),
        "title": title,
        "description": description,
        "questions": normalized_questions,
        "metadata": meta,
    }
    validate_interaction_request(request)
    return request


def make_interaction_response(
    request: Mapping[str, Any],
    *,
    answers: Mapping[str, Any] | None = None,
    cancelled: bool = False,
) -> dict[str, Any]:
    """Build and validate a response dict for ``request``."""
    response: dict[str, Any] = {
        "version": INTERACTION_PROTOCOL_VERSION,
        "id": request.get("id"),
        "cancelled": bool(cancelled),
        "answers": dict(answers or {}),
    }
    validate_interaction_response(request, response)
    return response


def _answer_allowed(question: Mapping[str, Any], value: Any) -> bool:
    qtype = question["type"]
    qid = question["id"]
    option_values = {option["value"] for option in question.get("options", [])}
    allow_custom = bool(question.get("allow_custom", False))
    if qtype == "single_select":
        return isinstance(value, str) and bool(value) and (value in option_values or allow_custom)
    if qtype == "multi_select":
        if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
            return False
        if not all(isinstance(item, str) and item for item in value):
            return False
        if len(set(value)) != len(value):
            return False
        return all(item in option_values or allow_custom for item in value)
    if qtype == "text":
        return isinstance(value, str)
    if qtype == "boolean":
        return isinstance(value, bool)
    raise _fail(f"interaction question {qid!r}: unsupported type {qtype!r}")


def validate_interaction_response(request: Mapping[str, Any], response: Any) -> None:
    """Validate a user response against ``request``."""
    validate_interaction_request(request)
    if not isinstance(response, Mapping):
        raise _fail(f"interaction response must be a mapping; got {type(response).__name__}")
    version = response.get("version")
    if version != INTERACTION_PROTOCOL_VERSION:
        raise _fail(
            f"unsupported interaction response version {version!r}; "
            f"supported: {INTERACTION_PROTOCOL_VERSION}"
        )
    if response.get("id") != request["id"]:
        raise _fail(
            f"interaction response id {response.get('id')!r} does not match "
            f"request id {request['id']!r}"
        )
    cancelled = response.get("cancelled", False)
    if not isinstance(cancelled, bool):
        raise _fail("interaction response 'cancelled' must be a bool")
    if cancelled:
        return
    answers = response.get("answers")
    if not isinstance(answers, Mapping):
        raise _fail("interaction response 'answers' must be a mapping")
    questions = {q["id"]: q for q in request["questions"]}
    unknown = sorted(key for key in answers if key not in questions)
    if unknown:
        raise _fail(f"interaction response has answers for unknown questions: {unknown}")
    for qid, question in questions.items():
        if qid not in answers:
            if question.get("required", True):
                raise _fail(f"interaction response is missing required answer {qid!r}")
            continue
        value = answers[qid]
        if not _answer_allowed(question, value):
            raise _fail(
                f"interaction answer for question {qid!r} ({question['type']}) is invalid: "
                f"{value!r}"
            )
        if question["type"] == "text" and question.get("required", True) and not value:
            raise _fail(f"interaction answer for required question {qid!r} must not be empty")


def answer_values(request: Mapping[str, Any], response: Mapping[str, Any]) -> dict[str, Any]:
    """Return validated answers with question defaults filled for absent ones."""
    validate_interaction_response(request, response)
    if response.get("cancelled"):
        return {}
    answers = dict(response.get("answers", {}))
    for question in request["questions"]:
        if question["id"] not in answers and question.get("default") is not None:
            answers[question["id"]] = question["default"]
    return answers


def request_interaction(request: Mapping[str, Any]) -> dict[str, Any]:
    """Pause via ``interrupt`` with the request payload and validate the answer.

    Must be called inside graph execution (a tool body or a middleware
    wrapper).  Returns the validated response dict; raises
    :class:`InteractionValidationError` when the resumed value is malformed.
    """
    payload = dict(request)
    validate_interaction_request(payload)
    raw = interrupt(payload)
    try:
        response = dict(raw) if isinstance(raw, Mapping) else raw
        validate_interaction_response(payload, response)
    except InteractionValidationError:
        raise
    except Exception as exc:  # pragma: no cover - defensive
        raise _fail(f"invalid interaction response: {exc}") from exc
    return dict(response)


def resume_with_interaction(response: Mapping[str, Any]) -> Command[Any]:
    """Build the ``Command(resume=...)`` for an interaction response."""
    return Command(resume=dict(response))
