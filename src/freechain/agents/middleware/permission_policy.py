"""Permission policy middleware (0.1.4 rule engine, replaces the old policy).

Evaluates every tool call with :class:`PermissionEngine`
(``action + resource + effect`` rules with last-match-wins + tighten-only
guardrails) after an analyzer (:mod:`~freechain.agents.middleware.permission_analyzers`)
turns the call into a :class:`PermissionAssessment`.

* ``allow`` — run the tool;
* ``deny`` — do not run it; return an error ``ToolMessage``;
* ``ask`` — interrupt through the generic interaction protocol
  (``kind="tool_approval"``) with ``approve`` / ``reject`` and, only when the
  decision is saveable and ``allow_always=True``, ``always`` (a narrow
  ``allow`` rule for exactly these resources).

There is no LLM auto-approval and no per-tool-name whole-tool session memory:
"always allow" appends narrow rules to the in-memory engine (effective for
later matches, later rules win) and notifies ``on_save_rules(rules, assessment)``
so the application can persist them and pass them back in ``rules`` next time.
Irreversible actions are never auto-allowed and never offer ``always``.

The middleware owns no state fields; coexistence with the frozen
:class:`~freechain.agents.middleware.HumanInTheLoopMiddleware` is checked by
``create_agent`` (see :meth:`PermissionPolicyMiddleware.probe_gates_tool`).
"""

from __future__ import annotations

import threading
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from freegraph.contracts import Command

from freechain.messages import ToolMessage
from freechain.tools.base import ToolCallRequest, ToolMiddlewareError

from .base import AgentMiddleware, Runtime
from .interaction import answer_values, make_interaction_request, request_interaction
from .permission import (
    Effect,
    PermissionAssessment,
    PermissionDecision,
    PermissionEngine,
    PermissionRule,
)
from .permission_analyzers import (
    ShellAnalyzer,
    ToolAnalyzer,
    default_analyzers,
    invoke_analyzer_async,
    invoke_analyzer_sync,
    unknown_assessment,
)

__all__ = ["PermissionPolicyMiddleware"]

_DECISION_EVENT = "tool_permission.decision"

_APPROVE = "approve"
_REJECT = "reject"
_ALWAYS = "always"

_SAVE_CALLBACK = Callable[[tuple[PermissionRule, ...], PermissionAssessment], None]


class PermissionPolicyMiddleware(AgentMiddleware):
    """Rule-based tool call permission policy (action + resource + effect)."""

    requires_checkpointer = True
    per_call_tools = True

    def __init__(
        self,
        rules: Sequence[PermissionRule | Mapping[str, Any] | str] = (),
        *,
        guardrails: Sequence[PermissionRule | Mapping[str, Any] | str] = (),
        default_effect: Effect = "ask",
        analyzers: Mapping[str, ToolAnalyzer] | None = None,
        fallback_analyzer: ToolAnalyzer | None = None,
        shell_analyzer: ShellAnalyzer | None = None,
        allow_always: bool = True,
        on_save_rules: _SAVE_CALLBACK | None = None,
    ) -> None:
        if analyzers is not None and shell_analyzer is not None:
            raise ValueError("pass either 'analyzers' or 'shell_analyzer', not both")
        self.engine = PermissionEngine(rules, guardrails=guardrails, default_effect=default_effect)
        if analyzers is None:
            resolved: dict[str, ToolAnalyzer] = default_analyzers(shell_analyzer=shell_analyzer)
        else:
            if not isinstance(analyzers, Mapping):
                raise TypeError(f"analyzers must be a mapping; got {type(analyzers).__name__}")
            resolved = {}
            for name, analyzer in analyzers.items():
                if not isinstance(name, str) or not name:
                    raise ValueError("analyzers keys must be non-empty tool names")
                if not callable(analyzer):
                    raise ValueError(
                        f"analyzer for tool {name!r} must be callable; "
                        f"got {type(analyzer).__name__}"
                    )
                resolved[name] = analyzer
        if fallback_analyzer is not None and not callable(fallback_analyzer):
            raise ValueError(
                f"fallback_analyzer must be callable; got {type(fallback_analyzer).__name__}"
            )
        if on_save_rules is not None and not callable(on_save_rules):
            raise ValueError(f"on_save_rules must be callable; got {type(on_save_rules).__name__}")
        self.analyzers: dict[str, ToolAnalyzer] = resolved
        self.fallback_analyzer: ToolAnalyzer | None = fallback_analyzer
        self.shell_analyzer: ShellAnalyzer | None = shell_analyzer
        self.allow_always = bool(allow_always)
        self.on_save_rules = on_save_rules
        self._lock = threading.Lock()

    # -- analyzer selection / probing -----------------------------------------

    def analyzer_for(self, tool_name: str) -> ToolAnalyzer | None:
        """Resolve the analyzer for ``tool_name`` (exact map, then fallback)."""
        analyzer = self.analyzers.get(tool_name)
        if analyzer is not None:
            return analyzer
        return self.fallback_analyzer

    @staticmethod
    def _tool_name(request: ToolCallRequest) -> str:
        name = request.tool_call.get("name")
        return name if isinstance(name, str) else ""

    def _analyze_sync(self, request: ToolCallRequest) -> PermissionAssessment:
        tool_name = self._tool_name(request)
        analyzer = self.analyzer_for(tool_name)
        if analyzer is None:
            return unknown_assessment(tool_name, "no analyzer configured")
        return invoke_analyzer_sync(analyzer, request)

    async def _analyze_async(self, request: ToolCallRequest) -> PermissionAssessment:
        tool_name = self._tool_name(request)
        analyzer = self.analyzer_for(tool_name)
        if analyzer is None:
            return unknown_assessment(tool_name, "no analyzer configured")
        return await invoke_analyzer_async(analyzer, request)

    def probe_gates_tool(self, tool_name: str) -> bool:
        """Best-effort check whether this policy could gate ``tool_name``.

        Used by ``create_agent`` to detect HITL conflicts.  Analyzes a
        synthetic call with empty arguments; an async analyzer is
        conservatively treated as gating.  ``False`` only when the engine is
        certain to return ``allow``.
        """
        request = ToolCallRequest(
            tool_call={"id": "probe", "name": tool_name, "args": {}}, state={}
        )
        analyzer = self.analyzer_for(tool_name)
        if analyzer is None:
            assessment = unknown_assessment(tool_name, "no analyzer configured")
        else:
            try:
                assessment = invoke_analyzer_sync(analyzer, request)
            except ToolMiddlewareError:
                # async / awaitable analyzers are conservatively treated as gating
                return True
        decision = self.engine.evaluate(assessment)
        return decision.effect != "allow"

    # -- interaction helpers ---------------------------------------------------

    def _allowed_decisions(self, decision: PermissionDecision) -> list[str]:
        allowed = [_APPROVE, _REJECT]
        if self.allow_always and decision.can_save:
            allowed.insert(1, _ALWAYS)
        return allowed

    def _approval_request(
        self,
        request: ToolCallRequest,
        assessment: PermissionAssessment,
        decision: PermissionDecision,
    ) -> tuple[dict[str, Any], list[str]]:
        tool_name = self._tool_name(request)
        tool_call = request.tool_call
        tool_call_id = tool_call.get("id")
        tool_call_id_str = tool_call_id if isinstance(tool_call_id, str) else ""
        allowed = self._allowed_decisions(decision)
        options: list[dict[str, str]] = []
        for value in allowed:
            if value == _APPROVE:
                options.append({"value": _APPROVE, "label": "Allow once"})
            elif value == _ALWAYS:
                resources = ", ".join(decision.resources)
                options.append(
                    {
                        "value": _ALWAYS,
                        "label": f"Always allow {assessment.action} on {resources}",
                    }
                )
            else:
                options.append({"value": _REJECT, "label": "Reject"})
        metadata: dict[str, Any] = {
            "tool_name": tool_name,
            "tool_call_id": tool_call_id_str,
            "action": assessment.action,
            "resources": list(assessment.resources),
            "boundary": assessment.boundary,
            "irreversible": assessment.irreversible,
            "known": assessment.known,
            "reason": decision.reason,
            "allowed_decisions": allowed,
            "save_rules": [rule.to_mapping() for rule in decision.save_rules],
        }
        interaction = make_interaction_request(
            kind="tool_approval",
            questions=[
                {
                    "id": "decision",
                    "label": f"Allow tool call {tool_name}?",
                    "type": "single_select",
                    "options": options,
                    "allow_custom": False,
                    "required": True,
                }
            ],
            title=f"Approve tool call: {tool_name}",
            description=decision.reason or f"Tool call {tool_name} requires human approval.",
            metadata=metadata,
            interaction_id=f"perm-{tool_call_id_str}" if tool_call_id_str else None,
        )
        return interaction, allowed

    def _record_human_decision(
        self,
        interaction: Mapping[str, Any],
        response: Mapping[str, Any],
    ) -> tuple[bool, bool, str, str]:
        """Return ``(approved, save, note, choice)``."""
        if response.get("cancelled"):
            return False, False, "Tool call approval was cancelled by the user.", "cancelled"
        answers = answer_values(interaction, response)
        choice = str(answers.get("decision", ""))
        if choice == _APPROVE:
            return True, False, "", choice
        if choice == _ALWAYS:
            return True, True, "", choice
        if choice == _REJECT:
            return False, False, "Tool call rejected by the user.", choice
        return False, False, "Tool call was not approved.", choice

    def _save_rules(self, decision: PermissionDecision, assessment: PermissionAssessment) -> None:
        rules = decision.save_rules
        if not rules:
            return
        with self._lock:
            self.engine = self.engine.with_rules(rules)
        if self.on_save_rules is not None:
            try:
                self.on_save_rules(rules, assessment)
            except ToolMiddlewareError:
                raise
            except Exception as exc:
                raise ToolMiddlewareError(
                    f"on_save_rules callback failed ({type(exc).__name__}): {exc}"
                ) from exc

    @staticmethod
    def _emit(
        runtime: Runtime | None,
        *,
        tool: str,
        assessment: PermissionAssessment,
        engine_effect: str,
        effect: str,
        source: str,
        reason: str,
        saved: bool = False,
        saved_rules: Sequence[PermissionRule] = (),
    ) -> None:
        writer = getattr(runtime, "stream_writer", None)
        if not callable(writer):
            return
        event: dict[str, Any] = {
            "type": _DECISION_EVENT,
            "tool": tool,
            "action": assessment.action,
            "resources": list(assessment.resources),
            "known": assessment.known,
            "boundary": assessment.boundary,
            "irreversible": assessment.irreversible,
            "engine_effect": engine_effect,
            "effect": effect,
            "source": source,
            "reason": reason,
            "saved": saved,
        }
        if saved:
            event["saved_rules"] = [rule.to_mapping() for rule in saved_rules]
        try:
            writer(event)
        except Exception:  # pragma: no cover - observability must not break runs
            pass

    @staticmethod
    def _rejection_message(request: ToolCallRequest, message: str) -> ToolMessage:
        tool_call = request.tool_call
        tool_call_id = tool_call.get("id")
        name = tool_call.get("name")
        return ToolMessage(
            content=message,
            tool_call_id=tool_call_id if isinstance(tool_call_id, str) else "",
            name=name if isinstance(name, str) else None,
            status="error",
        )

    # -- wrapper track ---------------------------------------------------------

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        runtime = request.runtime
        tool_name = self._tool_name(request)
        assessment = self._analyze_sync(request)
        decision = self.engine.evaluate(assessment)
        if decision.effect == "allow":
            self._emit(
                runtime,
                tool=tool_name,
                assessment=assessment,
                engine_effect="allow",
                effect="allow",
                source=decision.source,
                reason=decision.reason,
            )
            return handler(request)
        if decision.effect == "deny":
            self._emit(
                runtime,
                tool=tool_name,
                assessment=assessment,
                engine_effect="deny",
                effect="deny",
                source=decision.source,
                reason=decision.reason,
            )
            return self._rejection_message(
                request, f"Tool call rejected by permission policy: {decision.reason}"
            )
        interaction, _ = self._approval_request(request, assessment, decision)
        response = request_interaction(interaction)
        approved, save, note, choice = self._record_human_decision(interaction, response)
        saved_rules: tuple[PermissionRule, ...] = ()
        if save:
            saved_rules = decision.save_rules
            self._save_rules(decision, assessment)
        self._emit(
            runtime,
            tool=tool_name,
            assessment=assessment,
            engine_effect="ask",
            effect="allow" if approved else "deny",
            source="human",
            reason=choice,
            saved=save,
            saved_rules=saved_rules,
        )
        if approved:
            return handler(request)
        return self._rejection_message(request, note or "Tool call rejected by the user.")

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
    ) -> ToolMessage | Command[Any]:
        runtime = request.runtime
        tool_name = self._tool_name(request)
        assessment = await self._analyze_async(request)
        decision = self.engine.evaluate(assessment)
        if decision.effect == "allow":
            self._emit(
                runtime,
                tool=tool_name,
                assessment=assessment,
                engine_effect="allow",
                effect="allow",
                source=decision.source,
                reason=decision.reason,
            )
            return await handler(request)
        if decision.effect == "deny":
            self._emit(
                runtime,
                tool=tool_name,
                assessment=assessment,
                engine_effect="deny",
                effect="deny",
                source=decision.source,
                reason=decision.reason,
            )
            return self._rejection_message(
                request, f"Tool call rejected by permission policy: {decision.reason}"
            )
        interaction, _ = self._approval_request(request, assessment, decision)
        response = request_interaction(interaction)
        approved, save, note, choice = self._record_human_decision(interaction, response)
        saved_rules: tuple[PermissionRule, ...] = ()
        if save:
            saved_rules = decision.save_rules
            self._save_rules(decision, assessment)
        self._emit(
            runtime,
            tool=tool_name,
            assessment=assessment,
            engine_effect="ask",
            effect="allow" if approved else "deny",
            source="human",
            reason=choice,
            saved=save,
            saved_rules=saved_rules,
        )
        if approved:
            return await handler(request)
        return self._rejection_message(request, note or "Tool call rejected by the user.")
