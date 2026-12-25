"""AskUserQuestionMiddleware — agent-initiated structured questions to the user.

Injects an ``ask_user_question`` tool (name configurable) that pauses the run
through the generic :mod:`~freechain.agents.middleware.interaction` protocol
(``kind="question"``): one or more questions with ``single_select`` /
``multi_select`` / ``text`` / ``boolean`` types, preset options, optional
custom input and required/default flags.  The run resumes with
``Command(resume=response)`` and the tool returns the validated answers as a
JSON string ``{"answers": {<question id>: <value>}}`` (or
``{"cancelled": true}`` when the user cancelled).

Concurrency: the middleware sets ``per_call_tools = True`` so batched tool
calls execute one call per graph step — there is at most one pending
interaction per run, and multiple asks happen strictly in sequence.  A
checkpointer is required (``requires_checkpointer = True``).
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from freechain.tools import Tool, ToolException, ToolRuntime

from .base import AgentMiddleware
from .interaction import (
    InteractionValidationError,
    answer_values,
    make_interaction_request,
    request_interaction,
)

__all__ = [
    "AskUserQuestionInput",
    "AskUserQuestionMiddleware",
    "QuestionOption",
    "QuestionSpec",
]

QuestionType = Literal["single_select", "multi_select", "text", "boolean"]


class QuestionOption(BaseModel):
    """One preset option for a select question."""

    model_config = ConfigDict(extra="forbid")

    value: str = Field(min_length=1, description="Value returned in the answers mapping")
    label: str = Field(min_length=1, description="Human-readable option label")
    description: str = ""


class QuestionSpec(BaseModel):
    """One question the agent asks the user."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Key used in the returned answers mapping")
    label: str = Field(min_length=1, description="Question text shown to the user")
    type: QuestionType = Field(description="single_select | multi_select | text | boolean")
    options: list[QuestionOption] = Field(default_factory=list)
    allow_custom: bool = False
    required: bool = True
    default: Any = None


class AskUserQuestionInput(BaseModel):
    """Input schema for the ``ask_user_question`` tool."""

    model_config = ConfigDict(extra="forbid")

    questions: list[QuestionSpec] = Field(min_length=1)


def _question_dict(spec: QuestionSpec | dict[str, Any]) -> dict[str, Any]:
    question_spec = spec if isinstance(spec, QuestionSpec) else QuestionSpec.model_validate(spec)
    question: dict[str, Any] = {
        "id": question_spec.id,
        "label": question_spec.label,
        "type": question_spec.type,
        "options": [option.model_dump() for option in question_spec.options],
        "allow_custom": question_spec.allow_custom,
        "required": question_spec.required,
    }
    if question_spec.default is not None:
        question["default"] = question_spec.default
    return question


class AskUserQuestionMiddleware(AgentMiddleware):
    """Provide an ``ask_user_question`` tool backed by the interaction protocol."""

    requires_checkpointer = True
    per_call_tools = True

    def __init__(
        self,
        tool_name: str = "ask_user_question",
        *,
        title: str = "Agent question",
        tool_description: str | None = None,
    ) -> None:
        if not isinstance(tool_name, str) or not tool_name:
            raise ValueError("tool_name must be a non-empty string")
        self.tool_name = tool_name
        self.title = title
        description = tool_description or (
            "Ask the user one or more questions (single select, multi select, free text "
            "or yes/no) and wait for the answers. Use it when requirements are ambiguous "
            "or a decision from the user is needed; answers come back as JSON keyed by "
            "question id."
        )

        def ask_user_question(questions: list[QuestionSpec], runtime: ToolRuntime) -> str:
            """Ask the user structured questions and return the answers as JSON."""
            question_dicts = [_question_dict(question) for question in questions]
            tool_call_id = runtime.tool_call_id or ""
            try:
                request = make_interaction_request(
                    kind="question",
                    questions=question_dicts,
                    title=self.title,
                    description="The agent needs your input to continue.",
                    metadata={
                        "tool_call_id": tool_call_id,
                        "question_count": len(question_dicts),
                    },
                    interaction_id=f"ask-{tool_call_id}" if tool_call_id else None,
                )
            except InteractionValidationError as exc:
                # Model-supplied questions are model-visible input: report as a tool error.
                raise ToolException(f"invalid questions: {exc}") from exc
            response = request_interaction(request)
            if response.get("cancelled"):
                return json.dumps({"cancelled": True}, ensure_ascii=False)
            answers = answer_values(request, response)
            return json.dumps({"answers": answers}, ensure_ascii=False, sort_keys=True)

        self._tool = Tool(
            ask_user_question,
            name=tool_name,
            description=description,
            args_schema=AskUserQuestionInput,
        )
        self.tools: tuple[Tool, ...] = (self._tool,)
