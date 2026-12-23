"""Subagent delegation middleware (AGENTS.md Q81 / Q84, M3 P4).

Adds a ``task`` tool that runs a configured :class:`SubAgentSpec` in an
isolated agent instance (fresh message state, its own model / tools /
middleware / prompt) and returns the subagent's final assistant text to the
parent agent.  Subagents are compiled lazily on first use.

This is a native freechain implementation (no ``deepagents`` / LangChain
dependency): each subagent is assembled through :func:`create_agent`.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from freechain.chat_models import BaseChatModel, init_chat_model
from freechain.messages import AIMessage, HumanMessage
from freechain.tools import Tool, ToolException

from .base import AgentMiddleware

if TYPE_CHECKING:
    from freegraph.contracts import Checkpointer, Store

    from freechain.agents.goal import GoalReviewer

__all__ = ["SubAgentSpec", "SubAgentMiddleware"]


@dataclass
class SubAgentSpec:
    """Configuration for one delegated subagent."""

    name: str
    description: str
    model: BaseChatModel | str
    tools: Sequence[Tool] = ()
    system_prompt: Any | None = None
    middleware: Sequence[AgentMiddleware] = ()
    goal_reviewer: GoalReviewer | None = None
    max_rounds: int = 8
    checkpointer: Checkpointer | None = None
    store: Store | None = None
    state_schema: type | None = None
    context_schema: type | None = None


class TaskInput(BaseModel):
    """Arguments for the subagent ``task`` tool."""

    description: str
    subagent_type: str | None = None


def _normalize_spec(raw: SubAgentSpec | Mapping[str, Any]) -> SubAgentSpec:
    if isinstance(raw, SubAgentSpec):
        return raw
    if isinstance(raw, Mapping):
        try:
            return SubAgentSpec(**raw)
        except TypeError as exc:
            raise TypeError(f"invalid subagent spec mapping: {exc}") from exc
    raise TypeError(
        f"subagent specs must be SubAgentSpec instances or mappings, got {type(raw).__name__}"
    )


def _final_text(message: Any) -> str:
    if isinstance(message, AIMessage):
        return message.text
    content = getattr(message, "content", message)
    return content if isinstance(content, str) else str(content)


def _run_coroutine_blocking(coro: Any) -> Any:
    """Run ``coro`` to completion in a fresh thread with a new event loop.

    Subagent delegation must work from sync tool nodes (which may run in worker
    threads without an event loop) as well as from async contexts; a dedicated
    thread keeps ``asyncio.run`` safe even when the caller lives in a loop.
    """
    outcome: list[Any] = []
    failure: list[BaseException] = []

    def runner() -> None:
        try:
            outcome.append(asyncio.run(coro))
        except BaseException as exc:  # noqa: BLE001 - re-raised in caller
            failure.append(exc)

    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    thread.join()
    if failure:
        raise failure[0]
    return outcome[0]


class SubAgentMiddleware(AgentMiddleware):
    """Expose configured subagents through a ``task`` tool."""

    def __init__(
        self,
        subagents: Sequence[SubAgentSpec | Mapping[str, Any]],
        *,
        tool_name: str = "task",
        tool_description: str | None = None,
    ) -> None:
        specs = [_normalize_spec(raw) for raw in subagents]
        seen: set[str] = set()
        for spec in specs:
            if not isinstance(spec.name, str) or not spec.name:
                raise ValueError("subagent name must be a non-empty string")
            if not isinstance(spec.description, str) or not spec.description:
                raise ValueError(f"subagent {spec.name!r} requires a description")
            if spec.name in seen:
                raise ValueError(f"duplicate subagent name {spec.name!r}")
            seen.add(spec.name)
        self.subagents: dict[str, SubAgentSpec] = {spec.name: spec for spec in specs}
        self._agents: dict[str, Any] = {}
        self._tool: Tool | None = None
        self._default_name = specs[0].name if len(specs) == 1 else None
        if tool_description is None:
            lines = [f"- {spec.name}: {spec.description}" for spec in specs]
            tool_description = (
                "Delegate a self-contained task to a specialized subagent. "
                "Available subagents:\n" + "\n".join(lines)
            )
        self.tool_name = tool_name
        self.tool_description = tool_description

        def resolve(name: str | None) -> tuple[str, Any]:
            resolved = name or self._default_name
            if resolved is None:
                available = ", ".join(sorted(self.subagents))
                raise ToolException(
                    "subagent_type is required when multiple subagents are "
                    f"configured; available: {available}"
                )
            if resolved not in self.subagents:
                available = ", ".join(sorted(self.subagents))
                raise ToolException(
                    f"unknown subagent {resolved!r}; available subagents: {available}"
                )
            return resolved, self._agent_for(resolved)

        def result_text(name: str, result: Any) -> str:
            messages = result.get("messages", []) if isinstance(result, Mapping) else []
            if not messages:
                raise ToolException(f"subagent {name!r} produced no result")
            return _final_text(messages[-1])

        def task(description: str, subagent_type: str | None = None) -> str:
            """Delegate a task to a configured subagent and return its result.

            Always drives the subagent through ``ainvoke`` in a dedicated thread
            with a fresh event loop, so subagents with async tools / async
            middleware work from every parent graph mode (sync ``invoke``,
            ``ainvoke`` on a sync-compiled graph, and async graphs via
            ``atask``).
            """
            name, agent = resolve(subagent_type)
            payload = {"messages": [HumanMessage(content=description)]}
            result = _run_coroutine_blocking(agent.ainvoke(payload))
            return result_text(name, result)

        async def atask(description: str, subagent_type: str | None = None) -> str:
            """Async delegation path (used in async agents via ``Tool.afunc``)."""
            name, agent = resolve(subagent_type)
            result = await agent.ainvoke({"messages": [HumanMessage(content=description)]})
            return result_text(name, result)

        if specs:
            # Inject the raw description explicitly via args_schema so
            # ``subagent_type`` is optional; runtime is not part of the schema.
            self._tool = Tool(
                task,
                name=tool_name,
                description=tool_description,
                args_schema=TaskInput,
                afunc=atask,
            )
            self.tools: tuple[Tool, ...] = (self._tool,)
        else:
            self._tool = None
            self.tools = ()

    def _agent_for(self, name: str) -> Any:
        cached = self._agents.get(name)
        if cached is not None:
            return cached
        # Lazy import avoids a module-load cycle (factory imports middleware).
        from freechain.agents.factory import create_agent

        spec = self.subagents[name]
        spec_model = init_chat_model(spec.model) if isinstance(spec.model, str) else spec.model
        agent = create_agent(
            spec_model,
            list(spec.tools),
            system_prompt=spec.system_prompt,
            middleware=list(spec.middleware),
            goal_reviewer=spec.goal_reviewer,
            max_rounds=spec.max_rounds,
            checkpointer=spec.checkpointer,
            store=spec.store,
            state_schema=spec.state_schema,
            context_schema=spec.context_schema,
        )
        self._agents[name] = agent
        return agent
