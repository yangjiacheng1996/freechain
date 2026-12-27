"""Tests for the 0.1.4 permission rule engine (action + resource + effect)."""

from __future__ import annotations

import pytest

from freechain.agents.middleware import (
    PermissionAssessment,
    PermissionDecision,
    PermissionEngine,
    PermissionRule,
    evaluate_permission,
    match_pattern,
)

# ---------------------------------------------------------------------------
# wildcard matching
# ---------------------------------------------------------------------------


def test_match_pattern_semantics() -> None:
    assert match_pattern("read", "read")
    assert not match_pattern("read", "Read")  # case-sensitive
    assert not match_pattern("read", "reading")  # whole-value
    assert match_pattern("*", "anything\nwith newline")
    assert match_pattern("/workspace/*", "/workspace/a/b.txt")
    assert match_pattern("/workspace/*", "/workspace/")
    assert not match_pattern("/workspace/*", "/other/a.txt")
    assert match_pattern("file?.txt", "file1.txt")
    assert not match_pattern("file?.txt", "file10.txt")
    assert match_pattern("a*b?c", "a__bxc")
    # other characters are literal (no regex / character classes / escaping)
    assert match_pattern("a.b", "a.b")
    assert not match_pattern("a.b", "axb")
    assert match_pattern("[ab]", "[ab]")
    assert not match_pattern("[ab]", "a")
    assert match_pattern("a\\b", "a\\b")


# ---------------------------------------------------------------------------
# rule construction
# ---------------------------------------------------------------------------


def test_permission_rule_constructors_and_validation() -> None:
    rule = PermissionRule("read", "/workspace/*", "allow")
    assert rule.matches("read", "/workspace/a.txt")
    assert not rule.matches("write", "/workspace/a.txt")

    assert PermissionRule.from_string("allow read /workspace/*") == rule
    assert (
        PermissionRule.from_mapping(
            {"action": "read", "resource": "/workspace/*", "effect": "allow"}
        )
        == rule
    )
    assert rule.to_mapping() == {
        "action": "read",
        "resource": "/workspace/*",
        "effect": "allow",
    }

    with pytest.raises(ValueError, match="action"):
        PermissionRule("", "*", "allow")
    with pytest.raises(ValueError, match="resource"):
        PermissionRule("read", "", "allow")
    with pytest.raises(ValueError, match="effect"):
        PermissionRule("read", "*", "maybe")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="effect action resource"):
        PermissionRule.from_string("allow read")
    with pytest.raises(ValueError, match="missing keys"):
        PermissionRule.from_mapping({"action": "read", "resource": "*"})
    with pytest.raises(ValueError, match="unknown keys"):
        PermissionRule.from_mapping(
            {"action": "read", "resource": "*", "effect": "allow", "extra": 1}
        )
    with pytest.raises(TypeError, match="mapping"):
        PermissionRule.from_mapping(["allow", "read", "*"])  # type: ignore[arg-type]


def test_permission_assessment_validation_and_defaults() -> None:
    assessment = PermissionAssessment(action="read", resources=[])
    assert assessment.resources == ("*",)
    assert assessment.boundary is False
    assert assessment.irreversible is False
    assert assessment.known is True
    with pytest.raises(ValueError, match="action"):
        PermissionAssessment(action="")
    with pytest.raises(ValueError, match="resources"):
        PermissionAssessment(action="read", resources=[""])
    with pytest.raises(ValueError, match="boundary"):
        PermissionAssessment(action="read", boundary="yes")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="reason"):
        PermissionAssessment(action="read", reason=1)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# rule evaluation
# ---------------------------------------------------------------------------


def test_default_effect_and_last_match_wins() -> None:
    assert evaluate_permission(PermissionAssessment("read", ["/a"])).effect == "ask"
    assert (
        evaluate_permission(PermissionAssessment("read", ["/a"]), default_effect="allow").effect
        == "allow"
    )
    assert (
        evaluate_permission(PermissionAssessment("read", ["/a"]), default_effect="deny").effect
        == "deny"
    )

    rules = [
        "allow read *",
        "deny read /secret/*",
        "allow read /secret/public.txt",
    ]
    engine = PermissionEngine(rules)
    assert engine.evaluate(PermissionAssessment("read", ["/doc"])).effect == "allow"
    secret = engine.evaluate(PermissionAssessment("read", ["/secret/key.txt"]))
    assert secret.effect == "deny"
    assert secret.source == "rule"
    assert secret.rule == PermissionRule("read", "/secret/*", "deny")
    assert "deny" in secret.reason
    public = engine.evaluate(PermissionAssessment("read", ["/secret/public.txt"]))
    assert public.effect == "allow"
    assert public.rule == PermissionRule("read", "/secret/public.txt", "allow")

    # reversed order: a later allow overrides an earlier deny
    reversed_engine = PermissionEngine(["deny read /secret/*", "allow read *"])
    assert (
        reversed_engine.evaluate(PermissionAssessment("read", ["/secret/key.txt"])).effect
        == "allow"
    )

    with pytest.raises(ValueError, match="default_effect"):
        PermissionEngine(default_effect="maybe")  # type: ignore[arg-type]


def test_wildcard_action_and_resource_matching() -> None:
    engine = PermissionEngine(["allow read_* /data/?.csv"])
    assert engine.evaluate(PermissionAssessment("read_file", ["/data/1.csv"])).effect == "allow"
    assert engine.evaluate(PermissionAssessment("read_file", ["/data/12.csv"])).effect == "ask"
    assert engine.evaluate(PermissionAssessment("write_file", ["/data/1.csv"])).effect == "ask"


def test_multi_resource_aggregation() -> None:
    engine = PermissionEngine(["allow read /a", "allow read /b", "ask read /c", "deny read /d"])
    both_allowed = engine.evaluate(PermissionAssessment("read", ["/a", "/b"]))
    assert both_allowed.effect == "allow"
    assert both_allowed.matched_resources == ("/a", "/b")

    ask_wins = engine.evaluate(PermissionAssessment("read", ["/a", "/c"]))
    assert ask_wins.effect == "ask"
    assert ask_wins.matched_resources == ("/c",)

    deny_wins = engine.evaluate(PermissionAssessment("read", ["/a", "/c", "/d"]))
    assert deny_wins.effect == "deny"
    assert deny_wins.matched_resources == ("/d",)
    assert deny_wins.source == "rule"
    assert deny_wins.resources == ("/a", "/c", "/d")

    default_ask = engine.evaluate(PermissionAssessment("read", ["/a", "/unknown"]))
    assert default_ask.effect == "ask"
    assert default_ask.source == "default"
    assert default_ask.matched_resources == ("/unknown",)


def test_guardrails_only_tighten_and_cannot_be_bypassed() -> None:
    with pytest.raises(ValueError, match="guardrails"):
        PermissionEngine(["allow read *"], guardrails=["allow read *"])

    engine = PermissionEngine(
        ["allow * *"],
        guardrails=["ask write *", "deny write /system/*"],
    )
    # allow rule still allows actions not covered by a guardrail
    assert engine.evaluate(PermissionAssessment("read", ["/a"])).effect == "allow"
    # guardrail ask tightens allow -> ask
    asked = engine.evaluate(PermissionAssessment("write", ["/home/a"]))
    assert asked.effect == "ask"
    assert asked.source == "guardrail"
    assert asked.rule == PermissionRule("write", "*", "ask")
    assert asked.can_save is False
    # guardrail deny tightens allow/ask -> deny
    denied = engine.evaluate(PermissionAssessment("write", ["/system/x"]))
    assert denied.effect == "deny"
    assert denied.source == "guardrail"
    assert denied.rule == PermissionRule("write", "/system/*", "deny")

    # a later allow rule cannot loosen a guardrail; guardrail is evaluated after rules
    engine2 = PermissionEngine(
        ["deny write /system/*", "allow write /system/ok.txt"],
        guardrails=["deny write /system/*"],
    )
    assert engine2.evaluate(PermissionAssessment("write", ["/system/ok.txt"])).effect == "deny"
    # a guardrail stricter than the matched rule wins
    engine3 = PermissionEngine(["deny write *"], guardrails=["ask write /tmp/*"])
    assert engine3.evaluate(PermissionAssessment("write", ["/tmp/x"])).effect == "deny"


def test_irreversible_never_auto_allowed_and_not_saveable() -> None:
    engine = PermissionEngine(["allow delete *"])
    decision = engine.evaluate(PermissionAssessment("delete", ["/a.txt"], irreversible=True))
    assert decision.effect == "ask"
    assert decision.source == "irreversible"
    assert decision.rule is None
    assert "irreversible" in decision.reason
    assert decision.can_save is False
    assert decision.save_rules == ()

    # deny stays deny
    deny_engine = PermissionEngine(["deny delete *"])
    denied = deny_engine.evaluate(PermissionAssessment("delete", ["/a.txt"], irreversible=True))
    assert denied.effect == "deny"
    assert denied.source == "rule"

    # default allow + irreversible still escalates to ask
    default_allow = PermissionEngine(default_effect="allow")
    assert (
        default_allow.evaluate(PermissionAssessment("delete", ["/a"], irreversible=True)).effect
        == "ask"
    )


def test_known_false_is_fail_closed_and_boundary_has_no_special_branch() -> None:
    engine = PermissionEngine()
    unknown = engine.evaluate(
        PermissionAssessment("mystery", ["*"], known=False, reason="no analyzer")
    )
    assert unknown.effect == "ask"
    assert unknown.source == "default"
    assert unknown.can_save is False
    assert unknown.save_rules == ()

    # known=True still honors default_effect="allow" (and offers always for narrow resources)
    default_allow = PermissionEngine(default_effect="allow")
    known_allow = default_allow.evaluate(PermissionAssessment("read", ["/some/path"]))
    assert known_allow.effect == "allow"
    assert known_allow.can_save is True

    # default_effect="allow" never auto-allows an unknown call with no explicit rule
    forced_ask = default_allow.evaluate(PermissionAssessment("read", ["/some/path"], known=False))
    assert forced_ask.effect == "ask"
    assert forced_ask.source == "default"
    assert "unknown" in forced_ask.reason
    assert "default effect 'allow' does not apply" in forced_ask.reason
    assert forced_ask.can_save is False
    assert forced_ask.save_rules == ()

    # default_effect="deny" stays deny for unknown calls
    default_deny = PermissionEngine(default_effect="deny")
    assert (
        default_deny.evaluate(PermissionAssessment("read", ["/some/path"], known=False)).effect
        == "deny"
    )

    # explicit allow rule may allow an unknown assessment; explicit deny denies;
    # unknown calls still never offer "always allow" (can_save=False, even with narrow resources)
    allow_engine = PermissionEngine(["allow mystery *"])
    allowed = allow_engine.evaluate(PermissionAssessment("mystery", ["*"], known=False))
    assert allowed.effect == "allow"
    assert allowed.can_save is False
    assert allowed.save_rules == ()
    narrow_allow = PermissionEngine(["allow read /some/path"]).evaluate(
        PermissionAssessment("read", ["/some/path"], known=False)
    )
    assert narrow_allow.effect == "allow"
    assert narrow_allow.can_save is False
    assert narrow_allow.save_rules == ()
    deny_engine = PermissionEngine(["deny mystery *"])
    assert (
        deny_engine.evaluate(PermissionAssessment("mystery", ["*"], known=False)).effect == "deny"
    )

    # explicit guardrails still tighten unknown calls; a guardrail deny stays deny
    guard_engine = PermissionEngine(default_effect="allow", guardrails=["deny read /some/path"])
    assert (
        guard_engine.evaluate(PermissionAssessment("read", ["/some/path"], known=False)).effect
        == "deny"
    )

    # boundary is metadata only: rules/default decide
    boundary = PermissionAssessment("write", ["/a"], boundary=True)
    assert engine.evaluate(boundary).effect == "ask"
    assert PermissionEngine(["allow write /a"]).evaluate(boundary).effect == "allow"


def test_save_rules_derivation_and_validation() -> None:
    engine = PermissionEngine()
    derived = engine.evaluate(PermissionAssessment("edit", ["/a.txt", "/b.txt"]))
    assert derived.can_save is True
    assert derived.save_rules == (
        PermissionRule("edit", "/a.txt", "allow"),
        PermissionRule("edit", "/b.txt", "allow"),
    )

    wildcard = engine.evaluate(PermissionAssessment("edit", ["*"]))
    assert wildcard.can_save is False
    assert wildcard.save_rules == ()

    explicit_rule = PermissionRule("edit", "/docs/*", "allow")
    explicit = PermissionEngine().evaluate(
        PermissionAssessment("edit", ["/a.txt"], save_rules=[explicit_rule])
    )
    assert explicit.can_save is True
    assert explicit.save_rules == (explicit_rule,)

    disabled = PermissionEngine().evaluate(PermissionAssessment("edit", ["/a.txt"], save_rules=[]))
    assert disabled.can_save is False
    assert disabled.save_rules == ()

    with pytest.raises(ValueError, match="effect 'allow'"):
        PermissionEngine().evaluate(
            PermissionAssessment(
                "edit",
                ["/a.txt"],
                save_rules=[PermissionRule("edit", "/a.txt", "ask")],
            )
        )
    with pytest.raises(ValueError, match="narrow"):
        PermissionEngine().evaluate(
            PermissionAssessment(
                "edit",
                ["/a.txt"],
                save_rules=[PermissionRule("edit", "*", "allow")],
            )
        )
    with pytest.raises(ValueError, match="PermissionRule"):
        PermissionEngine().evaluate(
            PermissionAssessment(
                "edit",
                ["/a.txt"],
                save_rules=["allow edit /a.txt"],  # type: ignore[list-item]
            )
        )


def test_with_rules_appends_without_mutating_original() -> None:
    base = PermissionEngine(["ask read *"], guardrails=["deny read /secret/*"])
    updated = base.with_rules([PermissionRule("read", "/a.txt", "allow")])
    assert base.rules == (PermissionRule("read", "*", "ask"),)
    assert updated.rules == (
        PermissionRule("read", "*", "ask"),
        PermissionRule("read", "/a.txt", "allow"),
    )
    assert updated.guardrails == base.guardrails
    assert base.evaluate(PermissionAssessment("read", ["/a.txt"])).effect == "ask"
    assert updated.evaluate(PermissionAssessment("read", ["/a.txt"])).effect == "allow"
    assert updated.evaluate(PermissionAssessment("read", ["/secret/x"])).effect == "deny"


def test_decision_type_fields() -> None:
    decision = evaluate_permission(
        PermissionAssessment("read", ["/a"], boundary=True, reason="meta"),
        ["allow read /a"],
    )
    assert isinstance(decision, PermissionDecision)
    assert decision.effect == "allow"
    assert decision.action == "read"
    assert decision.resources == ("/a",)
    assert decision.matched_resources == ("/a",)
    assert decision.source == "rule"
    assert decision.rule == PermissionRule("read", "/a", "allow")
    assert decision.can_save is True
    assert "allow" in decision.reason
