"""Todo list / planning middleware (AGENTS.md Q81, M3 P2).

Injects a ``write_todos`` tool that replaces the agent's structured task list
(state key ``todos``), a planning guidance system prompt (via
:meth:`dynamic_prompt`) and an ``after_model`` guard rejecting parallel
``write_todos`` calls within one model turn.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, Literal, TypedDict

from freegraph.contracts import Command
from pydantic import BaseModel

from freechain.messages import AIMessage, ToolMessage
from freechain.tools import InjectedToolCallId, Tool

from .base import AgentMiddleware, Runtime

__all__ = [
    "PlanningState",
    "Todo",
    "TodoItem",
    "TodoListMiddleware",
    "WriteTodosInput",
    "WRITE_TODOS_SYSTEM_PROMPT",
    "WRITE_TODOS_TOOL_DESCRIPTION",
]

WRITE_TODOS_TOOL_DESCRIPTION = """Use this tool to create and manage a structured task
list for your current work session. This helps you track progress and organize
complex tasks.

Only use this tool if the task is complex enough to benefit from explicit
planning. For simple tasks, complete the work directly.

When using this tool:
1. Mark a task in_progress before starting it.
2. Mark tasks completed as soon as they are done.
3. Update the list when new work is discovered or tasks become irrelevant.
4. Never call write_todos multiple times in parallel."""


WRITE_TODOS_SYSTEM_PROMPT = """## `write_todos`

You have access to the `write_todos` tool to help you manage and plan complex objectives.
Use it for multi-step work to track each necessary step, mark tasks completed as soon as
they are done, and revise the list when needed. For simple objectives that only need a
few steps, prefer completing the work directly without using this tool."""


class Todo(TypedDict):
    """A single todo item (state representation)."""

    content: str
    status: Literal["pending", "in_progress", "completed"]


class TodoItem(BaseModel):
    """Validated todo item accepted from the model."""

    content: str
    status: Literal["pending", "in_progress", "completed"]


class WriteTodosInput(BaseModel):
    """Input schema for the ``write_todos`` tool."""

    todos: list[TodoItem]


class PlanningState(TypedDict, total=False):
    """State fields owned by :class:`TodoListMiddleware`."""

    todos: list[Todo]


def _write_todos(
    todos: list[TodoItem],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command[Any]:
    normalized: list[dict[str, Any]] = [item.model_dump() for item in todos]
    return Command(
        update={
            "todos": normalized,
            "messages": [
                ToolMessage(
                    content=f"Updated todo list to {normalized}",
                    tool_call_id=tool_call_id,
                )
            ],
        }
    )


async def _awrite_todos(
    todos: list[TodoItem],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command[Any]:
    return _write_todos(todos, tool_call_id)


class TodoListMiddleware(AgentMiddleware):
    """Provide the ``write_todos`` planning tool and todo state tracking."""

    state_schema = PlanningState

    def __init__(
        self,
        *,
        system_prompt: str = WRITE_TODOS_SYSTEM_PROMPT,
        tool_description: str = WRITE_TODOS_TOOL_DESCRIPTION,
    ) -> None:
        self.system_prompt = system_prompt
        self.tool_description = tool_description
        self._tool = Tool(
            _write_todos,
            name="write_todos",
            description=tool_description,
            args_schema=WriteTodosInput,
        )
        self.tools: tuple[Tool, ...] = (self._tool,)

    def dynamic_prompt(self, state: Mapping[str, Any], runtime: Runtime) -> str | None:
        return self.system_prompt or None

    def after_model(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
        messages = state.get("messages", [])
        if not messages:
            return None
        last_ai: AIMessage | None = None
        for message in reversed(messages):
            if isinstance(message, AIMessage):
                last_ai = message
                break
        if last_ai is None or not last_ai.tool_calls:
            return None
        calls = [call for call in last_ai.tool_calls if call.get("name") == self._tool.name]
        if len(calls) <= 1:
            return None
        errors = [
            ToolMessage(
                content=(
                    "Error: The `write_todos` tool should never be called multiple times "
                    "in parallel. Please call it only once per model invocation to update "
                    "the todo list."
                ),
                tool_call_id=str(call.get("id")),
                name=self._tool.name,
                status="error",
            )
            for call in calls
        ]
        return {"messages": errors}
