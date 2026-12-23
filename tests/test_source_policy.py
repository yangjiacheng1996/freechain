"""Static source-policy gates for ``src/`` (AGENTS.md Q87 / Q90 / Q93).

AST-level scans over every distributed source module:

1. **Environment reads** (Q66 / Q90): credentials and configuration come from
   explicit parameters only — ``os.environ`` / ``os.getenv`` (and the names
   re-exported from ``os``) must never appear.  ``putenv`` / ``unsetenv`` are
   banned too: freechain must not mutate the user's environment either;
2. **Typing ceiling** (Q87): no Python 3.12+ typing constructs or syntax —
   banned ``typing`` / ``typing_extensions`` names (``TypeAliasType`` /
   ``TypeIs`` / ``ReadOnly`` / ``override``), no PEP 695 ``type`` statements
   or generic syntax, and every file must parse under
   ``feature_version=(3, 11)``;
3. **Network imports** (Q68 / Q90): ``socket`` / ``urllib`` / ``requests`` /
   ``http`` must never appear; ``httpx`` (a declared base dependency reserved
   for the M2 provider adapters) is allowed only inside whitelisted adapter
   modules.  The whitelist is empty today — when an adapter lands, add its
   module path to ``_HTTPX_ALLOWED_MODULES`` consciously; never relax the
   other rules silently.

These complement the dynamic zero-egress gate (``tests/test_zero_egress.py``)
and the dependency gates (``tests/test_dependency_policy.py``).
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

_SRC = Path(__file__).resolve().parents[1] / "src"

#: ``httpx`` may only be imported by these src-relative module paths (posix,
#: no ``.py`` suffix): the zero-SDK OpenAI-compatible HTTP adapter (Q63).
_HTTPX_ALLOWED_MODULES: frozenset[str] = frozenset(
    {"freechain/chat_models/openai_compatible", "freechain/agents/middleware/mcp"}
)

#: Networking facilities banned outright in ``src/``.
_BANNED_NETWORK_ROOTS = frozenset({"socket", "urllib", "requests", "http"})

#: ``os`` members that read or mutate the process environment (Q66 / Q90).
_BANNED_OS_ENV_MEMBERS = frozenset({"environ", "getenv", "putenv", "unsetenv"})

#: typing / typing_extensions names banned by the 3.11 baseline (Q87).
_BANNED_TYPING_NAMES = frozenset({"TypeAliasType", "TypeIs", "ReadOnly", "override"})


def _source_files() -> list[Path]:
    return sorted(_SRC.rglob("*.py"))


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_source_parses_under_python_311() -> None:
    """Q87: every src module must be valid Python 3.11 (no 3.12+ syntax)."""
    violations: list[str] = []
    for path in _source_files():
        try:
            ast.parse(
                path.read_text(encoding="utf-8"),
                filename=str(path),
                feature_version=(3, 11),
            )
        except SyntaxError as exc:  # pragma: no cover — gates a regression
            violations.append(f"{path}: {exc}")
    assert violations == []


def test_no_pep_695_or_banned_typing_constructs() -> None:
    """Q87: no PEP 695 syntax, no banned 3.12+ typing names."""
    #: ``ast.TypeAlias`` only exists on Python 3.12+ (PEP 695).
    type_alias_node: Any = getattr(ast, "TypeAlias", None)
    violations: list[str] = []
    for path in _source_files():
        tree = _parse(path)
        for node in ast.walk(tree):
            # PEP 695 `type X = ...`
            if type_alias_node is not None and isinstance(node, type_alias_node):
                violations.append(f"{path}:{node.lineno}: PEP 695 type statement")
            # PEP 695 generic syntax `def f[T]() ...` / `class C[T] ...`
            if isinstance(node, ast.FunctionDef | ast.ClassDef):
                if getattr(node, "type_params", None):
                    violations.append(f"{path}:{node.lineno}: PEP 695 generic syntax")
            # banned names imported from typing / typing_extensions
            if isinstance(node, ast.ImportFrom) and node.module in {
                "typing",
                "typing_extensions",
            }:
                for alias in node.names:
                    if alias.name in _BANNED_TYPING_NAMES:
                        violations.append(f"{path}:{node.lineno}: banned typing name {alias.name}")
            # banned names used as `typing.X` / `typing_extensions.X`
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in {"typing", "typing_extensions"}
                and node.attr in _BANNED_TYPING_NAMES
            ):
                violations.append(
                    f"{path}:{node.lineno}: banned typing name {node.value.id}.{node.attr}"
                )
    assert violations == []


def test_no_environment_variable_reads() -> None:
    """Q66 / Q90: freechain never reads or mutates the process environment."""
    violations: list[str] = []
    for path in _source_files():
        tree = _parse(path)
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "os"
                and node.attr in _BANNED_OS_ENV_MEMBERS
            ):
                violations.append(f"{path}:{node.lineno}: os.{node.attr}")
            if isinstance(node, ast.ImportFrom) and node.module == "os":
                for alias in node.names:
                    if alias.name in _BANNED_OS_ENV_MEMBERS:
                        violations.append(f"{path}:{node.lineno}: from os import {alias.name}")
    assert violations == []


def test_no_unapproved_network_imports() -> None:
    """Q68 / Q90: no egress facilities in src outside the adapter whitelist."""
    violations: list[str] = []
    for path in _source_files():
        tree = _parse(path)
        module_path = path.relative_to(_SRC).with_suffix("").as_posix()
        for node in ast.walk(tree):
            roots: list[str] = []
            if isinstance(node, ast.Import):
                roots = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots = [node.module.split(".")[0]]
            else:
                continue
            for root in roots:
                if root in _BANNED_NETWORK_ROOTS:
                    violations.append(f"{module_path}:{node.lineno}: banned network import {root}")
                elif root == "httpx" and module_path not in _HTTPX_ALLOWED_MODULES:
                    violations.append(
                        f"{module_path}:{node.lineno}: httpx outside the adapter whitelist"
                    )
    assert violations == []
