"""Skills adapter (AGENTS.md Q48 / Q57 / Q84, M3 P5).

Adapts a Skills source (explicit skill directories in ``SKILL.md`` format, or
a loader callable returning :class:`Skill` objects) into freechain's unified
:class:`Tool` contract:

* :meth:`SkillsAdapter.tools` exposes one zero-argument tool per discovered
  skill (named after the skill, optionally prefixed); invoking it returns the
  full skill instructions;
* :meth:`SkillsAdapter.loader_tool` returns a single progressive-disclosure
  ``load_skill(name)`` tool;
* :meth:`SkillsAdapter.load_skills` re-scans on every access (hot reload, Q57).

Skills are re-read lazily; malformed/duplicate skills raise explicit errors.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict, create_model

from freechain.tools import Tool, ToolException

from .skills import Skill, scan_skill_dirs

__all__ = ["SkillsAdapter"]


def _sanitize_tool_name(name: str) -> str:
    cleaned = re.sub(r"[^0-9a-zA-Z_-]", "_", name)
    if not cleaned:
        raise ValueError(f"skill name {name!r} cannot be converted to a valid tool name")
    return cleaned


class SkillsAdapter:
    """Expose skills as freechain tools (per-skill or loader tool)."""

    def __init__(
        self,
        source: str | Path | Sequence[str | Path] | Callable[[], Sequence[Skill]],
        *,
        tool_prefix: str = "",
    ) -> None:
        if callable(source) and not isinstance(source, (str, Path)):
            self._loader: Callable[[], Sequence[Skill]] | None = source
            self.skill_dirs: tuple[Path, ...] | None = None
        else:
            self.skill_dirs = (
                (Path(source),)
                if isinstance(source, (str, Path))
                else tuple(Path(item) for item in source)
            )
            # Validate directory config eagerly (same explicit errors as SkillsMiddleware).
            scan_skill_dirs(self.skill_dirs)
            self._loader = None
        self.tool_prefix = tool_prefix

    def load_skills(self) -> list[Skill]:
        """Return currently available skills, re-scanned for hot reload."""
        if self._loader is not None:
            loaded = list(self._loader())
            for item in loaded:
                if not isinstance(item, Skill):
                    raise TypeError(
                        f"skills loader must return Skill objects, got {type(item).__name__}"
                    )
            skills = {skill.name: skill for skill in loaded}
            if len(skills) != len(loaded):
                raise ValueError("duplicate skill names from loader")
        else:
            assert self.skill_dirs is not None
            skills = scan_skill_dirs(self.skill_dirs)
        return [skills[name] for name in sorted(skills)]

    def tools(self) -> list[Tool]:
        """One tool per skill; invoking a skill tool returns its instructions."""
        empty_args = create_model("SkillToolArgs", __config__=ConfigDict(extra="forbid"))
        tools: list[Tool] = []
        seen: set[str] = set()
        for skill in self.load_skills():
            tool_name = f"{self.tool_prefix}{_sanitize_tool_name(skill.name)}"
            if tool_name in seen:
                raise ValueError(f"duplicate adapted skill tool name {tool_name!r}")
            seen.add(tool_name)
            body = skill.body

            def make_skill_runner(instructions: str) -> Callable[..., str]:
                def run_skill(**kwargs: object) -> str:
                    del kwargs
                    return instructions

                return run_skill

            tools.append(
                Tool(
                    make_skill_runner(body),
                    name=tool_name,
                    description=(
                        skill.description or f"Load instructions for the {skill.name!r} skill."
                    ),
                    args_schema=empty_args,
                )
            )
        return tools

    def loader_tool(self, *, tool_name: str = "load_skill") -> Tool:
        """Single progressive-disclosure tool loading a skill by name."""

        class LoadSkillInput(BaseModel):
            model_config = ConfigDict(extra="forbid")
            name: str

        def load_skill(name: str) -> str:
            skills = {skill.name: skill for skill in self.load_skills()}
            skill = skills.get(name)
            if skill is None:
                available = ", ".join(sorted(skills)) or "(none)"
                raise ToolException(f"skill {name!r} not found; available skills: {available}")
            return skill.body

        return Tool(
            load_skill,
            name=tool_name,
            description="Load the full instructions for a skill by name.",
            args_schema=LoadSkillInput,
        )
