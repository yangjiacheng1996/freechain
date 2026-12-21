"""M0 dependency-policy gates for the distributed package surface."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

_FORBIDDEN_PREFIXES = ("langchain", "langgraph", "langsmith", "deepagents")
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_PYPROJECT = _PROJECT_ROOT / "pyproject.toml"
_SRC = _PROJECT_ROOT / "src"


def _read_pyproject() -> dict[str, object]:
    with _PYPROJECT.open("rb") as file:
        return tomllib.load(file)


def _is_forbidden(requirement: str) -> bool:
    name = requirement.strip().lower()
    for separator in ("[", "<", ">", "=", "!", "~", ";", " "):
        name = name.split(separator, 1)[0]
    normalized = name.replace("_", "-")
    return any(
        normalized == prefix or normalized.startswith(f"{prefix}-")
        for prefix in _FORBIDDEN_PREFIXES
    )


def test_runtime_dependencies_exclude_forbidden_packages() -> None:
    project = _read_pyproject()["project"]
    assert isinstance(project, dict)
    dependencies = project.get("dependencies", [])
    optional = project.get("optional-dependencies", {})
    assert isinstance(dependencies, list)
    assert isinstance(optional, dict)

    requirements = list(dependencies)
    for values in optional.values():
        assert isinstance(values, list)
        requirements.extend(values)

    forbidden = [str(item) for item in requirements if _is_forbidden(str(item))]
    assert forbidden == []


def test_source_does_not_import_forbidden_packages() -> None:
    violations: list[str] = []
    for path in sorted(_SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            modules: list[str] = []
            lineno = 0
            if isinstance(node, ast.Import):
                lineno = node.lineno
                modules.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                lineno = node.lineno
                modules.append(node.module)
            for module in modules:
                root = module.split(".", 1)[0].lower().replace("_", "-")
                if any(
                    root == prefix or root.startswith(f"{prefix}-")
                    for prefix in _FORBIDDEN_PREFIXES
                ):
                    violations.append(f"{path}:{lineno}: {module}")
    assert violations == []
