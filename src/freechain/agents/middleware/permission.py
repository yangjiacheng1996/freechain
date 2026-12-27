"""Permission rule engine (0.1.4 permission policy refactor).

A tool call's risk is a function of **what the call actually does** — whether
it crosses a capability boundary, whether it is irreversible, and whether the
call could be understood (``known``) — not a static per-tool risk label.

Every tool call is first turned into a :class:`PermissionAssessment` by an
analyzer (see :mod:`freechain.agents.middleware.permission_analyzers`), then
:class:`PermissionEngine` decides ``allow`` / ``ask`` / ``deny`` from an
ordered list of :class:`PermissionRule` (``action + resource + effect``)
plus tighten-only ``guardrails``.

Semantics (see ``docs/zh/harness/tool-permission.md``):

* rules are evaluated in declaration order; **later matches win**
  (last-match-wins);
* wildcard matching is whole-value: ``*`` matches any character sequence and
  ``?`` matches exactly one character; every other character is literal
  (case-sensitive, no character classes or escaping);
* a call with multiple resources aggregates per-resource effects: any
  ``deny`` → the whole call is ``deny``; else any ``ask`` → ``ask``; else
  ``allow``; resources without any matching rule fall back to
  ``default_effect`` (default ``ask`` — fail-closed);
* hard ``guardrails`` run after rules and can only tighten (``deny`` /
  ``ask``) — an allow rule, a saved rule or an approval can never bypass
  them;
* ``irreversible=True`` can never be auto-allowed: an allow becomes ``ask``
  (or stays ``deny``); it never offers "always allow" rules;
* ``known=False`` (unknown / unparseable) is fail-closed: when no explicit
  rule matches, ``default_effect="allow"`` does **not** apply (it becomes
  ``ask``; ``default_effect="deny"`` stays ``deny``); only an explicit
  ``allow`` rule lets it through, and unknown calls never offer "always
  allow" rules (``can_save=False``).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal, cast

__all__ = [
    "Effect",
    "EvaluationSource",
    "PermissionAssessment",
    "PermissionDecision",
    "PermissionEngine",
    "PermissionRule",
    "evaluate_permission",
    "match_pattern",
]

Effect = Literal["allow", "ask", "deny"]
EvaluationSource = Literal["rule", "guardrail", "default", "irreversible"]

_EFFECTS: frozenset[str] = frozenset({"allow", "ask", "deny"})
_SEVERITY: dict[str, int] = {"allow": 0, "ask": 1, "deny": 2}


@lru_cache(maxsize=512)
def _compile_pattern(pattern: str) -> re.Pattern[str]:
    parts: list[str] = []
    for ch in pattern:
        if ch == "*":
            parts.append(".*")
        elif ch == "?":
            parts.append(".")
        else:
            parts.append(re.escape(ch))
    return re.compile("".join(parts), flags=re.DOTALL)


def match_pattern(pattern: str, value: str) -> bool:
    """Whole-value wildcard match (``*`` = any sequence, ``?`` = one character).

    Case-sensitive; all other characters match literally.  A pattern without
    wildcards is an exact equality check.
    """
    if "*" not in pattern and "?" not in pattern:
        return pattern == value
    return _compile_pattern(pattern).fullmatch(value) is not None


@dataclass(frozen=True)
class PermissionRule:
    """One ordered permission rule: ``action`` + ``resource`` → ``effect``."""

    action: str
    resource: str
    effect: Effect

    def __post_init__(self) -> None:
        if not isinstance(self.action, str) or not self.action:
            raise ValueError("permission rule 'action' must be a non-empty string")
        if not isinstance(self.resource, str) or not self.resource:
            raise ValueError("permission rule 'resource' must be a non-empty string")
        if self.effect not in _EFFECTS:
            raise ValueError(
                f"permission rule 'effect' must be one of {sorted(_EFFECTS)}; got {self.effect!r}"
            )

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> PermissionRule:
        if not isinstance(data, Mapping):
            raise TypeError(f"rule mapping expected; got {type(data).__name__}")
        expected = {"action", "resource", "effect"}
        missing = sorted(expected - set(data))
        if missing:
            raise ValueError(f"permission rule mapping missing keys: {missing}")
        unknown = sorted(set(data) - expected)
        if unknown:
            raise ValueError(f"permission rule mapping has unknown keys: {unknown}")
        return cls(
            action=str(data["action"]),
            resource=str(data["resource"]),
            effect=cast(Effect, data["effect"]),
        )

    @classmethod
    def from_string(cls, text: str) -> PermissionRule:
        """Parse ``"<effect> <action> <resource>"`` (e.g. ``"allow read *"``)."""
        parts = text.split()
        if len(parts) != 3:
            raise ValueError(
                f"permission rule string must be 'effect action resource'; got {text!r}"
            )
        effect, action, resource = parts
        return cls(action=action, resource=resource, effect=cast(Effect, effect))

    def to_mapping(self) -> dict[str, str]:
        return {"action": self.action, "resource": self.resource, "effect": self.effect}

    def matches(self, action: str, resource: str) -> bool:
        return match_pattern(self.action, action) and match_pattern(self.resource, resource)


def _coerce_rule(value: PermissionRule | Mapping[str, Any] | str) -> PermissionRule:
    if isinstance(value, PermissionRule):
        return value
    if isinstance(value, str):
        return PermissionRule.from_string(value)
    if isinstance(value, Mapping):
        return PermissionRule.from_mapping(value)
    raise TypeError(
        "permission rule must be a PermissionRule, mapping or 'effect action resource' "
        f"string; got {type(value).__name__}"
    )


@dataclass(frozen=True)
class PermissionAssessment:
    """Structured assessment of one tool call (produced by an analyzer)."""

    action: str
    resources: Sequence[str] = ("*",)
    boundary: bool = False
    irreversible: bool = False
    known: bool = True
    reason: str = ""
    save_rules: Sequence[PermissionRule] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.action, str) or not self.action:
            raise ValueError("assessment 'action' must be a non-empty string")
        resources = tuple(self.resources) if self.resources else ("*",)
        for resource in resources:
            if not isinstance(resource, str) or not resource:
                raise ValueError("assessment resources must be non-empty strings")
        object.__setattr__(self, "resources", resources)
        for flag in ("boundary", "irreversible", "known"):
            if not isinstance(getattr(self, flag), bool):
                raise ValueError(f"assessment {flag!r} must be a bool")
        if not isinstance(self.reason, str):
            raise ValueError("assessment 'reason' must be a string")


@dataclass(frozen=True)
class PermissionDecision:
    """Outcome of evaluating one :class:`PermissionAssessment`."""

    effect: Effect
    reason: str
    action: str
    resources: tuple[str, ...]
    matched_resources: tuple[str, ...]
    source: EvaluationSource
    rule: PermissionRule | None = None
    can_save: bool = False
    save_rules: tuple[PermissionRule, ...] = ()


class PermissionEngine:
    """Ordered allow/ask/deny rule engine with tighten-only guardrails."""

    def __init__(
        self,
        rules: Sequence[PermissionRule | Mapping[str, Any] | str] = (),
        *,
        guardrails: Sequence[PermissionRule | Mapping[str, Any] | str] = (),
        default_effect: Effect = "ask",
    ) -> None:
        if default_effect not in _EFFECTS:
            raise ValueError(
                f"default_effect must be one of {sorted(_EFFECTS)}; got {default_effect!r}"
            )
        self.rules: tuple[PermissionRule, ...] = tuple(_coerce_rule(rule) for rule in rules)
        guardrail_rules = tuple(_coerce_rule(rule) for rule in guardrails)
        for guardrail in guardrail_rules:
            if guardrail.effect not in ("ask", "deny"):
                raise ValueError(
                    "guardrails may only tighten (effect 'ask' or 'deny'); "
                    f"got {guardrail.effect!r}"
                )
        self.guardrails: tuple[PermissionRule, ...] = guardrail_rules
        self.default_effect: Effect = default_effect

    def with_rules(self, extra: Sequence[PermissionRule]) -> PermissionEngine:
        """Return a new engine with ``extra`` rules appended (later rules win)."""
        return PermissionEngine(
            (*self.rules, *extra),
            guardrails=self.guardrails,
            default_effect=self.default_effect,
        )

    def evaluate(self, assessment: PermissionAssessment) -> PermissionDecision:
        resources = tuple(assessment.resources) or ("*",)
        per_resource: list[tuple[str, str, str, PermissionRule | None]] = []
        guardrail_hit = False
        for resource in resources:
            rule_effect: str = self.default_effect
            rule_source = "default"
            matched_rule: PermissionRule | None = None
            for candidate in self.rules:
                if candidate.matches(assessment.action, resource):
                    rule_effect = candidate.effect
                    rule_source = "rule"
                    matched_rule = candidate
            if matched_rule is None and not assessment.known and rule_effect == "allow":
                # unknown / unparseable calls are fail-closed: default allow never applies
                rule_effect = "ask"
            guardrail_effect: str | None = None
            guardrail_rule: PermissionRule | None = None
            for guardrail in self.guardrails:
                if not guardrail.matches(assessment.action, resource):
                    continue
                guardrail_hit = True
                if (
                    guardrail_effect is None
                    or _SEVERITY[guardrail.effect] > _SEVERITY[guardrail_effect]
                ):
                    guardrail_effect = guardrail.effect
                    guardrail_rule = guardrail
            effect = rule_effect
            source = rule_source
            decisive = matched_rule
            if guardrail_effect is not None and _SEVERITY[guardrail_effect] >= _SEVERITY[effect]:
                effect = guardrail_effect
                source = "guardrail"
                decisive = guardrail_rule
            if assessment.irreversible and effect != "deny":
                effect = "ask"
                source = "irreversible"
                decisive = None
            per_resource.append((resource, effect, source, decisive))

        effects = [item[1] for item in per_resource]
        if "deny" in effects:
            final: Effect = "deny"
        elif "ask" in effects:
            final = "ask"
        else:
            final = "allow"
        decisive_items = [item for item in per_resource if item[1] == final]
        matched_resources = tuple(dict.fromkeys(item[0] for item in decisive_items))
        lead_resource, _, lead_source, lead_rule = decisive_items[0]
        source_literal = cast(EvaluationSource, lead_source)
        reason = self._describe(
            final,
            source_literal,
            lead_rule,
            assessment.action,
            lead_resource,
            known=assessment.known,
        )
        save_rules = self._resolve_save_rules(assessment, resources)
        can_save = (
            final != "deny"
            and assessment.known
            and not assessment.irreversible
            and not guardrail_hit
            and bool(save_rules)
        )
        if not can_save:
            save_rules = ()
        return PermissionDecision(
            effect=final,
            reason=reason,
            action=assessment.action,
            resources=resources,
            matched_resources=matched_resources,
            source=source_literal,
            rule=lead_rule,
            can_save=can_save,
            save_rules=save_rules,
        )

    def _describe(
        self,
        effect: Effect,
        source: EvaluationSource,
        rule: PermissionRule | None,
        action: str,
        resource: str,
        *,
        known: bool,
    ) -> str:
        if source == "rule" and rule is not None:
            return f"rule {rule.effect}: {rule.action} {rule.resource} matched {resource}"
        if source == "guardrail" and rule is not None:
            return f"guardrail {rule.effect}: {rule.action} {rule.resource} matched {resource}"
        if source == "irreversible":
            return f"irreversible action requires human approval: {action} -> {resource}"
        if effect == "deny":
            return f"denied: {action} -> {resource}"
        if effect == "allow":
            return f"allowed by default: {action} -> {resource}"
        if not known and self.default_effect == "allow":
            return (
                f"unknown call {action} -> {resource}: no explicit rule matched; "
                "default effect 'allow' does not apply to unknown calls"
            )
        return f"no rule matched {action} -> {resource}; default effect is {self.default_effect}"

    @staticmethod
    def _resolve_save_rules(
        assessment: PermissionAssessment, resources: tuple[str, ...]
    ) -> tuple[PermissionRule, ...]:
        if assessment.save_rules is None:
            if any(resource == "*" for resource in resources):
                return ()
            return tuple(
                PermissionRule(action=assessment.action, resource=resource, effect="allow")
                for resource in dict.fromkeys(resources)
            )
        rules = tuple(assessment.save_rules)
        for rule in rules:
            if not isinstance(rule, PermissionRule):
                raise ValueError("assessment save_rules must be PermissionRule objects")
            if rule.effect != "allow":
                raise ValueError("assessment save_rules must have effect 'allow'")
            if rule.resource == "*":
                raise ValueError(
                    "assessment save_rules must be narrow rules (resource must not be '*')"
                )
        return rules


def evaluate_permission(
    assessment: PermissionAssessment,
    rules: Sequence[PermissionRule | Mapping[str, Any] | str] = (),
    *,
    guardrails: Sequence[PermissionRule | Mapping[str, Any] | str] = (),
    default_effect: Effect = "ask",
) -> PermissionDecision:
    """Evaluate one assessment against rules + guardrails (pure function)."""
    engine = PermissionEngine(rules, guardrails=guardrails, default_effect=default_effect)
    return engine.evaluate(assessment)
