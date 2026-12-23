"""Skills middleware (AGENTS.md Q57 / Q82 / Q84, M3 P4).

Scans explicitly configured skill directories for ``SKILL.md`` files (root
level or direct child directories), parses YAML-style frontmatter
(``name`` / ``description``) plus the markdown body, and exposes progressive
disclosure:

* ``dynamic_prompt`` lists available skills (name + description);
* a ``load_skill`` tool returns a skill's full instructions on demand.

Directories are re-scanned on every access, so adding or editing a skill is
picked up without restarting (hot reload, Q57).  Deterministic order and
explicit errors on duplicate/malformed skills follow Q82.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from freechain.tools import Tool, ToolException

from .base import AgentMiddleware, Runtime

__all__ = ["Skill", "SkillsMiddleware", "scan_skill_dirs"]


@dataclass(frozen=True)
class Skill:
    """One parsed skill definition."""

    name: str
    description: str
    body: str
    path: Path
    root: Path


def _parse_frontmatter(text: str, path: Path) -> tuple[dict[str, str], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end_index: int | None = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end_index = index
            break
    if end_index is None:
        raise ValueError(f"malformed SKILL.md frontmatter (missing closing '---'): {path}")
    metadata: dict[str, str] = {}
    for line in lines[1:end_index]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in stripped:
            raise ValueError(f"malformed SKILL.md frontmatter line {line!r}: {path}")
        key, value = stripped.split(":", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        metadata[key] = value
    body = "\n".join(lines[end_index + 1 :]).strip()
    return metadata, body


def _load_skill_file(path: Path, root: Path) -> Skill:
    text = path.read_text(encoding="utf-8")
    metadata, body = _parse_frontmatter(text, path)
    name = metadata.get("name") or path.parent.name
    description = metadata.get("description", "")
    return Skill(
        name=name,
        description=description,
        body=body,
        path=path,
        root=root,
    )


def _expand_skill_dirs(skill_dirs: str | Path | Sequence[str | Path]) -> tuple[Path, ...]:
    if isinstance(skill_dirs, (str, Path)):
        dirs = [Path(skill_dirs)]
    else:
        dirs = [Path(item) for item in skill_dirs]
    if not dirs:
        raise ValueError("at least one skill directory is required")
    for directory in dirs:
        resolved = directory.expanduser().resolve()
        if not resolved.exists() or not resolved.is_dir():
            raise ValueError(f"skill directory not found: {directory}")
    return tuple(dirs)


def scan_skill_dirs(skill_dirs: str | Path | Sequence[str | Path]) -> dict[str, Skill]:
    """Scan configured skill directories and return skills keyed by name."""
    dirs = _expand_skill_dirs(skill_dirs)
    skills: dict[str, Skill] = {}
    for raw_root in dirs:
        root = raw_root.expanduser().resolve()
        candidates: list[Path] = []
        root_skill = root / "SKILL.md"
        if root_skill.is_file():
            candidates.append(root_skill)
        for child in sorted(root.iterdir(), key=lambda item: item.name):
            if child.is_dir():
                skill_file = child / "SKILL.md"
                if skill_file.is_file():
                    candidates.append(skill_file)
        for path in sorted(candidates):
            skill = _load_skill_file(path, root)
            if skill.name in skills:
                raise ValueError(
                    f"duplicate skill name {skill.name!r} in {skills[skill.name].path} and {path}"
                )
            skills[skill.name] = skill
    return skills


class SkillsMiddleware(AgentMiddleware):
    """Progressive-disclosure skill catalog + ``load_skill`` tool."""

    def __init__(
        self,
        skill_dirs: str | Path | Sequence[str | Path],
        *,
        tool_name: str = "load_skill",
    ) -> None:
        self.skill_dirs: tuple[Path, ...] = _expand_skill_dirs(skill_dirs)
        self.tool_name = tool_name

        def load_skill(name: str) -> str:
            """Load the full instructions for a skill by name."""
            skills = self._scan()
            skill = skills.get(name)
            if skill is None:
                available = ", ".join(sorted(skills)) or "(none)"
                raise ToolException(f"skill {name!r} not found; available skills: {available}")
            return skill.body

        self._tool = Tool(
            load_skill,
            name=tool_name,
            description=(
                "Load the full instructions for a skill by name. Available skills are "
                "listed in the system prompt."
            ),
        )
        self.tools: tuple[Tool, ...] = (self._tool,)

    def _scan(self) -> dict[str, Skill]:
        return scan_skill_dirs(self.skill_dirs)

    @property
    def skills(self) -> dict[str, Skill]:
        """Currently discovered skills (re-scanned for hot reload)."""
        return self._scan()

    def _format_prompt(self, skills: Mapping[str, Skill]) -> str | None:
        if not skills:
            return None
        lines = [
            "## Skills",
            "",
            f"Load specialized skill instructions on demand with the `{self.tool_name}` tool:",
        ]
        for name in sorted(skills):
            description = skills[name].description or "(no description)"
            lines.append(f"- {name}: {description}")
        return "\n".join(lines)

    def dynamic_prompt(self, state: Mapping[str, Any], runtime: Runtime) -> str | None:
        return self._format_prompt(self._scan())
