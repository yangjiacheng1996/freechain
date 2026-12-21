"""M0 dependency-policy gates for the distributed package surface.

Covers AGENTS.md Q86 / Q87 / Q93:

* forbidden LangChain-family packages in runtime dependencies and src imports
  (existing gates);
* the declared base-dependency set matches the initiator-approved set (Q87 /
  Q97 — changing it is an approval matter);
* the recursive ``Requires-Dist`` closure of the installed distribution
  contains no forbidden package;
* every license in the closure is whitelisted (Q87) or a registered,
  documented exception (currently one entry, flagged for initiator
  confirmation — see ``_LICENSE_EXCEPTIONS``).
"""

from __future__ import annotations

import ast
import re
import tomllib
from importlib.metadata import Distribution, distributions
from pathlib import Path

from packaging.requirements import Requirement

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


# ---------------------------------------------------------------------------
# Q86 / Q87 / Q93: base-dependency set, closure scan, license whitelist
# ---------------------------------------------------------------------------

#: The initiator-approved base runtime dependency set (AGENTS.md Q85 / Q87 /
#: Q89 / Q38).  Adding or removing a base dependency is an approval matter
#: (Q97): update this set and ``pyproject.toml`` together and re-audit the
#: closure licenses below.
_APPROVED_BASE_DEPENDENCIES = frozenset({"freegraph", "pydantic", "httpx", "anyio"})

#: Licenses allowed by Q87.  ``BSD`` is the generic OSI "BSD License"
#: classifier carried by httpx / httpcore (BSD family).
_ALLOWED_LICENSES = frozenset({"MIT", "Apache-2.0", "BSD", "BSD-2-Clause", "BSD-3-Clause", "PSF"})

#: Registered license exceptions (package -> reason).  Each entry is a
#: deliberate, documented deviation — never add one silently.
_LICENSE_EXCEPTIONS = {
    "certifi": (
        "MPL-2.0 — hard transitive dependency of the approved base deps "
        "httpx / httpcore (Q89); MPL-2.0 is file-level copyleft and certifi "
        "ships data-only CA bundles, so it is unavoidable without dropping "
        "httpx. Approved by the initiator on 2026-12-22 (certifi is an "
        "extremely basic, OS-adjacent package; full rationale in "
        "harness/weekly/2026W52.md)."
    ),
}

_CLASSIFIER_LICENSE = {
    "MIT License": "MIT",
    "Apache Software License": "Apache-2.0",
    "Apache Software License 2.0": "Apache-2.0",
    "BSD License": "BSD",
    "BSD-3-Clause License": "BSD-3-Clause",
    "BSD-2-Clause License": "BSD-2-Clause",
    "Python Software Foundation License": "PSF",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
}

_FIELD_LICENSE = {
    "MIT": "MIT",
    "MIT License": "MIT",
    "BSD-3-Clause": "BSD-3-Clause",
    "BSD-2-Clause": "BSD-2-Clause",
    "MPL-2.0": "MPL-2.0",
    "Apache-2.0": "Apache-2.0",
    "PSF": "PSF",
}


def _normalized(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _installed_closure() -> dict[str, Distribution]:
    """BFS the installed-metadata dependency closure of ``freechain``.

    Only active requirements are followed: extra-conditional requires are
    skipped (freechain declares no extras today; if it ever does, Q93 wants
    those closures audited too) and environment markers are evaluated via
    ``packaging``.
    """
    by_name = {_normalized(d.metadata["Name"]): d for d in distributions() if d.metadata["Name"]}
    closure: dict[str, Distribution] = {}
    queue = ["freechain"]
    while queue:
        name = queue.pop(0)
        if name in closure:
            continue
        dist = by_name.get(name)
        if dist is None:
            raise AssertionError(f"dependency closure broken: {name!r} required but not installed")
        closure[name] = dist
        for raw in dist.requires or []:
            req = Requirement(raw)
            if req.marker is not None and not req.marker.evaluate():
                continue
            queue.append(_normalized(req.name))
    return closure


def _classify_license_text(text: str) -> str | None:
    low = text[:8192].lower()
    if "mozilla public license version 2.0" in low:
        return "MPL-2.0"
    if "apache license" in low and "version 2.0" in low:
        return "Apache-2.0"
    if "permission is hereby granted, free of charge" in low:
        return "MIT"
    if "bsd 3-clause" in low:
        return "BSD-3-Clause"
    if "redistribution and use in source and binary forms" in low:
        return "BSD"
    if "python software foundation" in low:
        return "PSF"
    return None


def _resolve_license(dist: Distribution) -> str:
    """Resolve a package's license: OSI classifier -> License field ->
    bundled license file (content signatures).  ``UNRESOLVED`` means the
    closure audit must be extended consciously — never guess.
    """
    for classifier in dist.metadata.get_all("Classifier", []):
        if classifier.startswith("License ::"):
            mapped = _CLASSIFIER_LICENSE.get(classifier.rsplit("::", 1)[-1].strip())
            if mapped:
                return mapped
    license_headers = dist.metadata.get_all("License") or []
    field = (license_headers[0] if license_headers else "").strip()
    if field and len(field) <= 64 and "\n" not in field:
        mapped = _FIELD_LICENSE.get(field)
        if mapped:
            return mapped
    for entry in dist.files or []:
        entry_name = str(entry).lower()
        if "licenses/" not in entry_name:
            continue
        try:
            located = Path(entry.locate())
            text = located.read_text(encoding="utf-8", errors="replace")
        except OSError:  # pragma: no cover — unreadable license file
            continue
        classified = _classify_license_text(text)
        if classified:
            return classified
    return "UNRESOLVED"


def test_base_dependencies_match_approved_set() -> None:
    """Q87 / Q97: the declared base dependencies are exactly the approved set."""
    project = _read_pyproject()["project"]
    assert isinstance(project, dict)
    declared = {_normalized(Requirement(str(dep)).name) for dep in project.get("dependencies", [])}
    assert declared == _APPROVED_BASE_DEPENDENCIES


def test_dependency_closure_excludes_forbidden_packages() -> None:
    """Q86 / Q93: recursively expanding ``Requires-Dist`` must never reach a
    LangChain-family package (dev-only ``differential`` groups are not part of
    the distribution metadata and are never entered by this closure).
    """
    closure = _installed_closure()
    forbidden = sorted(name for name in closure if _is_forbidden(name))
    assert forbidden == []


def test_dependency_closure_licenses_are_whitelisted() -> None:
    """Q87: every package in the closure is whitelisted or a registered
    exception; an unresolvable license fails the gate on purpose.
    """
    violations: list[str] = []
    for name, dist in sorted(_installed_closure().items()):
        license_id = _resolve_license(dist)
        if license_id in _ALLOWED_LICENSES or name in _LICENSE_EXCEPTIONS:
            continue
        violations.append(f"{name}: {license_id}")
    assert violations == []
