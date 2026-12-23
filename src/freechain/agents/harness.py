"""Optional pre-assembled Harness agent factory (AGENTS.md Q81/Q84, M3 P5).

``create_harness_agent`` is a thin convenience wrapper around
:func:`freechain.agents.create_agent` that wires the standard built-in harness
components according to explicit options.  It never enables filesystem access
without an explicit ``root_path`` (Q90), and leaves the core ``create_agent``
API untouched so users can keep composing middleware manually.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from freechain.messages import SystemMessage
from freechain.tools import Tool

from .factory import create_agent
from .middleware import (
    AgentMiddleware,
    FilesystemFileSearchMiddleware,
    FilesystemMiddleware,
    MemoryMiddleware,
    SkillsMiddleware,
    SubAgentMiddleware,
    SubAgentSpec,
    TodoListMiddleware,
)

__all__ = ["create_harness_agent"]


def create_harness_agent(
    model: Any,
    tools: Sequence[Tool] | None = None,
    *,
    system_prompt: str | SystemMessage | None = None,
    middleware: Sequence[AgentMiddleware] = (),
    root_path: str | Path | None = None,
    todo: bool = True,
    file_search: bool = True,
    filesystem: bool = True,
    read_only_filesystem: bool = False,
    skills_dirs: str | Path | Sequence[str | Path] | None = None,
    subagents: Sequence[SubAgentSpec | Mapping[str, Any]] | None = None,
    memory_namespace: str | Sequence[str] | None = None,
    read_only_memory: bool = False,
    **create_agent_kwargs: Any,
) -> Any:
    """Assemble a standard Harness agent on top of :func:`create_agent`.

    Enabled components are prepended in deterministic order: TodoList;
    FilesystemFileSearch and Filesystem (both only when ``root_path`` is
    given); Skills (when ``skills_dirs`` is set); SubAgent (when ``subagents``
    is non-empty); Memory (when ``memory_namespace`` is set).  User-supplied
    ``middleware`` entries are appended afterwards.  Remaining keyword
    arguments (checkpointer / store / goal_reviewer / response_format / ...)
    are forwarded to :func:`create_agent`.
    """
    assembled: list[AgentMiddleware] = []
    if todo:
        assembled.append(TodoListMiddleware())
    if root_path is not None:
        root = str(root_path)
        if file_search:
            assembled.append(FilesystemFileSearchMiddleware(root_path=root))
        if filesystem:
            assembled.append(FilesystemMiddleware(root, read_only=read_only_filesystem))
    if skills_dirs is not None:
        assembled.append(SkillsMiddleware(skills_dirs))
    if subagents:
        assembled.append(SubAgentMiddleware(subagents))
    if memory_namespace is not None:
        assembled.append(MemoryMiddleware(memory_namespace, read_only=read_only_memory))
    assembled.extend(middleware)
    return create_agent(
        model,
        tools,
        system_prompt=system_prompt,
        middleware=assembled,
        **create_agent_kwargs,
    )
