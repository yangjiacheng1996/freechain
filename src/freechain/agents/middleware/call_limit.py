"""Model / tool call limit middleware (M3 P1, AGENTS.md Q81).

* :class:`ModelCallLimitMiddleware` bounds model calls per thread (persisted
  across runs with a checkpointer) and per run (reset by ``before_agent``).
* :class:`ToolCallLimitMiddleware` bounds tool calls globally or for a named
  tool.  With ``exit_behavior="continue"`` blocked calls become error
  ``ToolMessage``s while allowed calls in the same batch still execute; with
  ``exit_behavior="end"`` every pending call is answered and the run jumps to
  the end; with ``exit_behavior="error"`` a structured error is raised.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal, TypedDict

from freechain.messages import AIMessage, ToolMessage

from .base import AgentMiddleware, Runtime

__all__ = [
    "ModelCallLimitExceededError",
    "ModelCallLimitMiddleware",
    "ModelCallLimitState",
    "ToolCallLimitExceededError",
    "ToolCallLimitMiddleware",
    "ToolCallLimitState",
]

ModelLimitExit = Literal["end", "error"]
ToolLimitExit = Literal["continue", "end", "error"]


class ModelCallLimitState(TypedDict, total=False):
    """State fields owned by :class:`ModelCallLimitMiddleware`."""

    thread_model_call_count: int
    run_model_call_count: int


class ToolCallLimitState(TypedDict, total=False):
    """State fields owned by :class:`ToolCallLimitMiddleware`."""

    thread_tool_call_count: dict[str, int]
    run_tool_call_count: dict[str, int]


def _limit_message(
    thread_count: int,
    run_count: int,
    thread_limit: int | None,
    run_limit: int | None,
) -> str:
    exceeded: list[str] = []
    if thread_limit is not None and thread_count >= thread_limit:
        exceeded.append(f"thread limit ({thread_count}/{thread_limit})")
    if run_limit is not None and run_count >= run_limit:
        exceeded.append(f"run limit ({run_count}/{run_limit})")
    return f"Model call limits exceeded: {', '.join(exceeded)}"


class ModelCallLimitExceededError(Exception):
    """Raised when a model call limit is exceeded with ``exit_behavior='error'``."""

    def __init__(
        self,
        thread_count: int,
        run_count: int,
        thread_limit: int | None,
        run_limit: int | None,
    ) -> None:
        self.thread_count = thread_count
        self.run_count = run_count
        self.thread_limit = thread_limit
        self.run_limit = run_limit
        super().__init__(_limit_message(thread_count, run_count, thread_limit, run_limit))


class ModelCallLimitMiddleware(AgentMiddleware):
    """Tracks model calls per thread / run and enforces configured limits."""

    state_schema = ModelCallLimitState
    can_jump_to = ("end",)

    def __init__(
        self,
        *,
        thread_limit: int | None = None,
        run_limit: int | None = None,
        exit_behavior: ModelLimitExit = "end",
    ) -> None:
        if thread_limit is not None and thread_limit <= 0:
            raise ValueError("thread_limit must be > 0")
        if run_limit is not None and run_limit <= 0:
            raise ValueError("run_limit must be > 0")
        if exit_behavior not in ("end", "error"):
            raise ValueError("exit_behavior must be 'end' or 'error'")
        self.thread_limit = thread_limit
        self.run_limit = run_limit
        self.exit_behavior = exit_behavior

    def before_agent(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
        return {"run_model_call_count": 0}

    def before_model(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
        thread_count = int(state.get("thread_model_call_count", 0))
        run_count = int(state.get("run_model_call_count", 0))
        thread_exceeded = self.thread_limit is not None and thread_count >= self.thread_limit
        run_exceeded = self.run_limit is not None and run_count >= self.run_limit
        if not (thread_exceeded or run_exceeded):
            return None
        if self.exit_behavior == "error":
            raise ModelCallLimitExceededError(
                thread_count=thread_count,
                run_count=run_count,
                thread_limit=self.thread_limit,
                run_limit=self.run_limit,
            )
        message = AIMessage(
            content=_limit_message(thread_count, run_count, self.thread_limit, self.run_limit)
        )
        return {"jump_to": "end", "messages": [message]}

    def after_model(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
        return {
            "thread_model_call_count": int(state.get("thread_model_call_count", 0)) + 1,
            "run_model_call_count": int(state.get("run_model_call_count", 0)) + 1,
        }


def _tool_message_content(tool_name: str | None) -> str:
    if tool_name:
        return f"Tool call limit exceeded. Do not call '{tool_name}' again."
    return "Tool call limit exceeded. Do not make additional tool calls."


def _final_ai_content(
    thread_count: int,
    run_count: int,
    thread_limit: int | None,
    run_limit: int | None,
    tool_name: str | None,
) -> str:
    tool_desc = f"'{tool_name}' tool" if tool_name else "Tool"
    exceeded: list[str] = []
    if thread_limit is not None and thread_count > thread_limit:
        exceeded.append(f"thread limit exceeded ({thread_count}/{thread_limit} calls)")
    if run_limit is not None and run_count > run_limit:
        exceeded.append(f"run limit exceeded ({run_count}/{run_limit} calls)")
    return f"{tool_desc} call limit reached: {' and '.join(exceeded)}. Execution stopped."


class ToolCallLimitExceededError(Exception):
    """Raised when a tool call limit is exceeded with ``exit_behavior='error'``."""

    def __init__(
        self,
        thread_count: int,
        run_count: int,
        thread_limit: int | None,
        run_limit: int | None,
        tool_name: str | None = None,
    ) -> None:
        self.thread_count = thread_count
        self.run_count = run_count
        self.thread_limit = thread_limit
        self.run_limit = run_limit
        self.tool_name = tool_name
        exceeded: list[str] = []
        if thread_limit is not None and thread_count > thread_limit:
            exceeded.append(f"thread limit ({thread_count}/{thread_limit})")
        if run_limit is not None and run_count > run_limit:
            exceeded.append(f"run limit ({run_count}/{run_limit})")
        label = f"'{tool_name}' tool call" if tool_name else "Tool call"
        super().__init__(f"{label} limits exceeded: {', '.join(exceeded)}")


class ToolCallLimitMiddleware(AgentMiddleware):
    """Tracks tool calls and blocks calls past thread / run limits."""

    state_schema = ToolCallLimitState
    can_jump_to = ("end",)

    def __init__(
        self,
        *,
        tool_name: str | None = None,
        thread_limit: int | None = None,
        run_limit: int | None = None,
        exit_behavior: ToolLimitExit = "continue",
    ) -> None:
        if thread_limit is not None and thread_limit <= 0:
            raise ValueError("thread_limit must be > 0")
        if run_limit is not None and run_limit <= 0:
            raise ValueError("run_limit must be > 0")
        if exit_behavior not in ("continue", "end", "error"):
            raise ValueError("exit_behavior must be 'continue', 'end' or 'error'")
        self.tool_name = tool_name
        self.thread_limit = thread_limit
        self.run_limit = run_limit
        self.exit_behavior = exit_behavior

    def _matches_tool_filter(self, tool_call: Mapping[str, Any]) -> bool:
        return self.tool_name is None or tool_call.get("name") == self.tool_name

    def _would_exceed(self, thread_count: int, run_count: int) -> bool:
        thread_exceeded = self.thread_limit is not None and thread_count >= self.thread_limit
        run_exceeded = self.run_limit is not None and run_count >= self.run_limit
        return thread_exceeded or run_exceeded

    def before_agent(self, state: Mapping[str, Any], runtime: Runtime) -> dict[str, Any] | None:
        return {"run_tool_call_count": {}}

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

        count_key = self.tool_name or "__all__"
        thread_counts = dict(state.get("thread_tool_call_count") or {})
        run_counts = dict(state.get("run_tool_call_count") or {})
        current_thread = int(thread_counts.get(count_key, 0))
        current_run = int(run_counts.get(count_key, 0))

        allowed: list[dict[str, Any]] = []
        blocked: list[dict[str, Any]] = []
        temp_thread = current_thread
        temp_run = current_run
        for raw_call in last_ai.tool_calls:
            call = dict(raw_call)
            if not self._matches_tool_filter(call):
                continue
            if self._would_exceed(temp_thread, temp_run):
                blocked.append(call)
            else:
                allowed.append(call)
                temp_thread += 1
                temp_run += 1

        thread_counts[count_key] = temp_thread
        run_counts[count_key] = temp_run + len(blocked)

        if not blocked:
            if allowed:
                return {
                    "thread_tool_call_count": thread_counts,
                    "run_tool_call_count": run_counts,
                }
            return None

        final_thread = int(thread_counts[count_key])
        final_run = int(run_counts[count_key])

        if self.exit_behavior == "error":
            raise ToolCallLimitExceededError(
                thread_count=final_thread + len(blocked),
                run_count=final_run,
                thread_limit=self.thread_limit,
                run_limit=self.run_limit,
                tool_name=self.tool_name,
            )

        content = _tool_message_content(self.tool_name)
        artificial: list[AIMessage | ToolMessage] = [
            ToolMessage(
                content=content,
                tool_call_id=str(call.get("id")),
                name=call.get("name"),
                status="error",
            )
            for call in blocked
        ]
        if self.exit_behavior == "continue":
            return {
                "thread_tool_call_count": thread_counts,
                "run_tool_call_count": run_counts,
                "messages": artificial,
            }

        blocked_ids = {call.get("id") for call in blocked}
        pending = [call for call in last_ai.tool_calls if call.get("id") not in blocked_ids]
        artificial.extend(
            ToolMessage(
                content=(
                    "Execution stopped before this tool call could run because "
                    "another tool call in the same batch exceeded the limit."
                ),
                tool_call_id=str(call.get("id")),
                name=call.get("name"),
                status="error",
            )
            for call in pending
        )
        hypothetical_thread = final_thread + len(blocked)
        artificial.append(
            AIMessage(
                content=_final_ai_content(
                    hypothetical_thread,
                    final_run,
                    self.thread_limit,
                    self.run_limit,
                    self.tool_name,
                )
            )
        )
        thread_counts[count_key] = current_thread
        return {
            "thread_tool_call_count": thread_counts,
            "run_tool_call_count": run_counts,
            "jump_to": "end",
            "messages": artificial,
        }
