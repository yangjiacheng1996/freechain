# Tool permission policy

**English** · [简体中文](../../zh/harness/tool-permission.md)

> Since 0.1.4 the permission policy is an `action + resource + effect` rule
> engine. The old `ToolPermissionPolicyMiddleware` has been **removed** (no
> compatibility layer); see the migration table at the end.

Before a tool runs, `PermissionPolicyMiddleware` asks an **analyzer** to turn
the call into a `PermissionAssessment` (semantic action, resources, capability
boundary, irreversibility, whether the call is understood). A
`PermissionEngine` then decides `allow` / `ask` / `deny` from ordered rules
plus tighten-only **guardrails**. `ask` interrupts through the
[generic interaction protocol](interaction-protocol.md)
(`kind="tool_approval"`) to request human approval.

Risk is no longer a static label per tool name: the same `write_file` writing
inside the workspace vs. traversing paths, or the same shell tool running
`echo` vs. `rm -rf`, can be assessed completely differently. The policy has
**no LLM auto-approval** and **no per-tool-name whole-tool session memory**.

```python
from freegraph.persistence import MemorySaver
from freechain.agents import create_agent
from freechain.agents.middleware import (
    PermissionRule,
    PermissionPolicyMiddleware,
)

agent = create_agent(
    model,
    tools,
    middleware=[
        PermissionPolicyMiddleware(
            # rules are evaluated in order: the last match wins
            rules=[
                "allow read /workspace/*",
                "deny write /workspace/.git/*",
                "ask write /workspace/*",
            ],
            # hard guardrails run last and can only tighten (ask / deny)
            guardrails=[
                PermissionRule("delete", "*", "deny"),
            ],
            default_effect="ask",  # no matching rule: fail-closed ask
            # analyzers=None uses the built-in Filesystem / Shell adapters
            shell_analyzer=my_shell_analyzer,  # optional: classify shell commands
            allow_always=True,  # offer "always allow" (narrow + saveable only)
            on_save_rules=persist_rules,  # persistence belongs to the application
        )
    ],
    checkpointer=MemorySaver(),  # checkpointer + resume required
)
```

## Assessment model

An analyzer produces a `PermissionAssessment`:

| Field | Meaning |
|---|---|
| `action` | Semantic action (built-in: `read` / `write` / `delete` / `move` / `shell`) |
| `resources` | Resources touched by the call (paths, command, pattern; empty normalizes to `("*",)`) |
| `boundary` | Whether the call crosses a capability boundary (e.g. `..` / `~` traversal); decided by rules / default, no special branch |
| `irreversible` | Whether the call is irreversible (delete, move); **only `ask` or `deny`**, never auto-allowed, never offers "always allow" |
| `known` | Whether the call is understood / parseable; `known=False` defaults to fail-closed `ask`, only an explicit `allow` rule may allow |
| `reason` | Assessment note (included in payload and events) |
| `save_rules` | Optional narrow `allow` rules; `None` derives one per resource, `[]` disables saving |

## Rule engine

```python
from freechain.agents.middleware import (
    PermissionAssessment,
    PermissionEngine,
    PermissionRule,
    evaluate_permission,
    match_pattern,
)

rule = PermissionRule("read", "/workspace/*", "allow")
assert rule.matches("read", "/workspace/a.txt")
assert PermissionRule.from_string("allow read /workspace/*") == rule
assert (
    PermissionRule.from_mapping({"action": "read", "resource": "/workspace/*", "effect": "allow"})
    == rule
)

decision = evaluate_permission(
    PermissionAssessment(action="read", resources=["/workspace/a.txt"]),
    rules=[rule],
)
assert decision.effect == "allow"
```

Constructors: `PermissionRule(action, resource, effect)`,
`PermissionRule.from_mapping({"action", "resource", "effect"})`,
`PermissionRule.from_string("effect action resource")` (e.g. `"allow read *"`).
Middleware and engine `rules` / `guardrails` accept all three forms.

**Wildcards** (`match_pattern(pattern, value)`, whole-value, case-sensitive):

- `*` matches any character sequence (including `/` and newlines);
- `?` matches exactly one character;
- every other character is literal (`[ab]` is not a character class, `\` is not escaping).

**Evaluation** (`evaluate_permission(assessment, rules, guardrails, default_effect)`):

1. per resource, take the **last** rule matching both action and resource; no
   match falls back to `default_effect` (default `ask`);
2. apply `guardrails`: matched guardrails take the tightest effect
   (`deny > ask > allow`) and can only tighten, never loosen; **allow rules,
   saved rules, approval memory and models cannot bypass them**;
3. `irreversible=True`: unless `deny`, force `ask` (`source="irreversible"`)
   with `can_save=False`;
4. multi-resource aggregation: any `deny` → the whole call is `deny`; else any
   `ask` → `ask`; else `allow`; `matched_resources` lists the resources that
   determined the final effect;
5. `known=False` (unknown / unparseable) is fail-closed: when no explicit rule
   matches, even `default_effect="allow"` does not apply (it becomes `ask`;
   `default_effect="deny"` stays `deny`); only an explicit `allow` rule lets it
   through, a `deny` rule denies it, and unknown calls never offer `always`.

`PermissionDecision` carries `effect` / `reason` / `action` / `resources` /
`matched_resources` / `source` (`rule` `guardrail` `default` `irreversible`) /
`rule` / `can_save` / `save_rules`. `PermissionEngine(...).with_rules(extra)`
returns a new engine with appended rules (later rules win), safely immutable.

## Saving narrow rules ("always allow")

- `save_rules=None` derives one `allow` rule per resource; **if any resource is
  `*` (unknown call) nothing is derived**, to avoid whole-tool allow rules;
- an analyzer may override with explicit `save_rules` (`[]` disables saving);
  save rules must have `effect="allow"` and `resource != "*"`, else `evaluate`
  raises `ValueError`;
- `can_save = final effect is not deny ∧ known=True ∧ not irreversible ∧ no
  guardrail hit ∧ save_rules non-empty` (unknown / guardrail / irreversible calls
  never offer `always`);
- the `always` option is offered only when `allow_always=True` and `can_save=True`;
- choosing `always` appends the narrow rules to the middleware's in-memory
  engine (later calls with the same action+resource auto-allow), then calls
  `on_save_rules(rules, assessment)`; callback failures are wrapped in
  `ToolMiddlewareError` (preserving `__cause__`) and propagate;
- saved rules are **not written to State**; after restart the application
  passes persisted rules back through `rules`.

## Analyzers

`ToolAnalyzer = Callable[[ToolCallRequest], PermissionAssessment]` (may be
async; awaited on async agent paths, sync agents raise `ToolMiddlewareError`).
`ShellAnalyzer = Callable[[str], PermissionAssessment]` takes a command string
and returns an assessment (may be async).

Built-in adapters from `default_analyzers(shell_analyzer=None)`:

| Tool | action | resources | Notes |
|---|---|---|---|
| `ls` | `read` | normalized path (default `/`) | |
| `read_file` | `read` | path | missing/invalid path → `known=False`; traversal → `boundary=True` |
| `glob_search` / `grep_search` | `read` | `[path, pattern]` | pattern traversal → `boundary=True` |
| `write_file` / `edit_file` | `write` | path | traversal → `boundary=True` |
| `apply_patch` | `write` | all target paths in the patch | parse failure / empty → `known=False`, resources `["*"]` |
| `delete_file` | `delete` | path | **`irreversible=True`** |
| `move_file` | `move` | `[source, destination]` | **`irreversible=True`** |
| `run_command` / `run_background_command` | `shell` | `[command]` | classified by `shell_analyzer` when set; else `known=False` |
| `wait_background_command` | `shell` | `[command]` or `[command_id]` or `["*"]` | calls the hook only when `command` is provided and a hook exists; else `known=False` |

- paths are normalized to virtual absolute paths (`"/" + path.lstrip("/")`)
  without rewriting outside-root semantics;
- no analyzer / missing `fallback_analyzer` → assessment
  `PermissionAssessment(action=tool_name, resources=("*",), known=False,
  reason="no analyzer configured")`, default `ask` (fail-closed);
- analyzer exceptions or non-`PermissionAssessment` returns fail closed to an
  unknown assessment (`reason` records only the exception type, never arguments);
- middleware `analyzers=None` uses the built-in defaults (with
  `shell_analyzer`); passing `analyzers` replaces them completely (combine with
  `{**default_analyzers(shell_analyzer=h), ...}`); passing both `analyzers`
  and `shell_analyzer` raises `ValueError`.

## Middleware configuration

```python
PermissionPolicyMiddleware(
    rules=(),  # sequence of PermissionRule | mapping | "effect action resource"
    *,
    guardrails=(),  # ask / deny only; else ValueError at construction
    default_effect="ask",  # allow | ask | deny
    analyzers=None,  # Mapping[tool_name, ToolAnalyzer]
    fallback_analyzer=None,  # analyzer for unmapped tools
    shell_analyzer=None,  # classify commands for built-in shell analyzers
    allow_always=True,
    on_save_rules=None,  # Callable[[tuple[PermissionRule, ...], PermissionAssessment], None]
)
```

- `requires_checkpointer = True` (unconditional, fails at configuration time)
  and `per_call_tools = True` (each batched tool call is assessed and
  interrupted independently); no `state_schema` fields;
- `deny` does not run the tool and returns an error `ToolMessage`:
  `"Tool call rejected by permission policy: <reason>"`;
- `ask` interrupts through the generic interaction protocol with
  `kind="tool_approval"`; `interaction_id = f"perm-{tool_call_id}"` (content
  hash when no id is present);
- tool results (including `Command`) pass through unchanged; the middleware
  adds no State updates.

## Approval dialog and answers

Options of the single-select question `decision`:

- `approve` (Allow once) / `reject` (Reject);
- `always` (Always allow ...): offered **only when `allow_always and
  decision.can_save`** (never for irreversible, guardrail-hit, unknown calls
  with resource `*`, or when saving is disabled).

Payload `metadata`: `tool_name` / `tool_call_id` / `action` / `resources` /
`boundary` / `irreversible` / `known` / `reason` / `allowed_decisions` /
`save_rules` (list of mappings).

Handling answers:

- `approve` → run the tool;
- `reject` → error `ToolMessage` `"Tool call rejected by the user."`;
- `always` → save the narrow rules and run the tool;
- user cancellation (`cancelled=True`) counts as reject:
  `"Tool call approval was cancelled by the user."`;
- invalid answers (not an option / missing required answer) →
  `InteractionValidationError`.

Resuming is the same as HITL: `Command(resume=response)` (the
`resume_with_interaction` helper builds it).

## Observability

Whenever a final effect is determined (engine allow / deny, or the end of a
human approval), a custom stream event is emitted if `runtime.stream_writer` is
available:

```json
{
  "type": "tool_permission.decision",
  "tool": "edit_doc",
  "action": "write",
  "resources": ["/a.md"],
  "known": true,
  "boundary": false,
  "irreversible": false,
  "engine_effect": "ask",
  "effect": "allow",
  "source": "human",
  "reason": "always",
  "saved": true,
  "saved_rules": [{"action": "write", "resource": "/a.md", "effect": "allow"}]
}
```

- `engine_effect` is the engine verdict; `effect` is the final result
  (`allow` / `deny`);
- `source`: `rule` / `guardrail` / `default` / `irreversible` / `human`;
- `saved_rules` appears only when `saved=True`; writer failures are swallowed
  and never break runs.

## Coexistence / conflicts with HITL

- They work independently; when both are configured on one agent,
  `create_agent` checks conflicts before building the graph: for each tool name
  in HITL `interrupt_on` (not `False`), if the policy's
  `probe_gates_tool(name)` may gate it (analyzes a synthetic call with empty
  arguments; non-`allow` counts as gating; async analyzers are conservatively
  treated as gating) → **fail-fast `ValueError`** listing the conflicts;
- non-overlapping setups coexist: e.g. HITL handles some tools while the policy
  allows them via explicit allow rules / analyzers; or HITL sets
  `interrupt_on[name]=False`; or use a different middleware.

## 0.1.3 → 0.1.4 migration (breaking)

| 0.1.3 | 0.1.4 |
|---|---|
| `ToolPermissionPolicyMiddleware` | `PermissionPolicyMiddleware` |
| Exports `DecisionCallback` / `RiskLevel` / `PermissionMode` / `ToolPermissionState` | Removed; use `PermissionAssessment` / `PermissionRule` / `Effect` etc. |
| `mode="strict"/"smart"/"loose"` | `default_effect` + `rules` / `guardrails` (no `smart` mode) |
| `risk_levels` / `default_risk` | analyzer `action` / `resources` / flags + `rules` / `default_effect` |
| `decision_model` / `decision_callback` (LLM auto-approval) | **Removed** (no LLM auto-approval); only rules or human approval |
| State field `tool_permission_memory` + `reset_session_memory()` | **Removed** (no whole-tool session memory); `always` saves narrow allow rules into the in-memory engine and calls `on_save_rules`; persistence is the application's job |
| Options `approve_session` / `reject_session` | Only `always` (narrow rules, when saveable) |
| Payload `metadata.risk` / `metadata.mode` / `metadata.args` | `action` / `resources` / `boundary` / `irreversible` / `known` / `reason` / `allowed_decisions` / `save_rules` |
| Event fields `risk` / `decision` | `action` / `resources` / `known` / `boundary` / `irreversible` / `engine_effect` / `effect` / `source` / `reason` / `saved` (+`saved_rules`) |

## Pitfalls

- Requires a checkpointer (`requires_checkpointer=True`), otherwise
  `create_agent` raises;
- tools without an analyzer default to `known=False` → `ask` (even
  `default_effect="allow"` never auto-allows unknown calls); auto-allow needs an
  analyzer (or `fallback_analyzer`) matching an explicit `allow` rule; unknown
  calls never offer `always`;
- without `shell_analyzer` shell calls are always `known=False` (only an
  explicit allow rule or human approval lets them run); analyzers must not read
  environment variables or make network requests;
- an unparseable `apply_patch` becomes `known=False` with resource `["*"]`
  (never accidentally allowed);
- `delete_file` / `move_file` are irreversible: even an explicit `allow` rule
  escalates to `ask` and `always` is never offered;
- sync agents cannot use async analyzers (`ToolMiddlewareError`); build an
  async agent with async tools or async middleware.

Related: [HITL](hitl.md) · [interaction protocol](interaction-protocol.md) ·
[Filesystem](filesystem.md) · [Shell](shell.md) · [Tools](../concepts/tools.md)
