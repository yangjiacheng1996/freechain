# Philosophy

**English** · [简体中文](../zh/philosophy.md)

> Translated from the Chinese documentation of freechain 0.1.1.

> The purpose of freechain: to let developers build **reliable** agents out of
> the smallest, sturdiest primitives instead of piling up abstractions. These
> beliefs run through every design decision (each one corresponding to a ruling
> in AGENTS.md's 100 questions).

## 1. Trunk-first, leaves mounted as needed

First get the minimal ReAct trunk running end to end (messages + tools + model
+ Agent Loop + Goal + Middleware + freegraph mapping), and accept it with a
runnable vertical slice. Leaf components — HITL, summarization, Harness tools,
MCP, Providers — are then mounted one by one as dependencies and needs dictate.
**Do not hard-cut Features**: no heavyweight spec splitting; a short design
note plus a runnable example is the standard.

## 2. Minimal primitives, no second mechanism

- The four primitive groups — messages / tools / models / middleware — cover
  every scenario;
- The message reducer **reuses freegraph's `add_messages`**; no second reducer
  is written;
- Tool schemas and structured output **share the same Pydantic validation
  system**;
- No unified `Runnable` base class across components; Node / Model / Tool /
  Middleware each keep a minimal duck-typing contract, and composition is
  handed to the freegraph graph.

## 3. Offline-first, zero active egress

The framework itself makes **no network calls whatsoever** at import,
construction, schema validation, credential checks, or tool discovery; network
requests happen only when the user explicitly calls a model / tool API. No
telemetry, no update checks, no implicit discovery requests. Credentials travel
only through explicit parameters, and **environment variables are never read**.
CI enforces this promise with a socket gate plus a static source-code scan.

## 4. Zero LangChain dependency, but compatible naming

At runtime freechain has nothing whatsoever to do with LangChain: it does not
import it, does not carry its message / tool objects, and the dependency-closure
scan forbids `langchain*` / `langgraph*` / `langsmith*` / `deepagents`. Yet
within the v1 scope, public symbols are, **as far as possible, same-named and
same-signed as LangChain v1, with equivalent key behavior**, to lower migration
cost; per-symbol differences are registered in [`COMPAT.md`](../../COMPAT.md),
and 39 differential scenarios anchor the behavior. Independent implementation
notice: not a LangChain Inc. product.

## 5. Mandatory Goal review: no "false completion" allowed

At the idle boundary (the moment the model tries to wrap up), the agent loop
**mandatorily** passes Goal review: a standalone model call plus a structured
verdict (done / continue / blocked / paused / wait) that trusts only session
evidence, never the assistant's claim of completion; the `max_rounds`
guardrail prevents endless continuation. The reviewer is replaceable
(rule-based acceptance / custom judge), but the mandatory review itself cannot
be bypassed.

## 6. Reliability is middleware, not a hardcoded core

Retries, fallbacks, call limits, approvals, redaction, summarization, context
cleanup… all of it is **pluggable middleware**; the core loop stays thin. The
middleware dual-track (node track / wrapper track) has deterministic ordering
and short-circuit semantics, and pure wrapper middleware costs zero graph nodes.

## 7. Tests protect refactoring, gates protect promises

Offline fake / mock contract tests + sync/async conformance + differential
tests + CI gates (zero egress / source policy / dependency closure / package
purity / isolated imports / license scans) jointly protect observable behavior;
manual acceptance records land in `harness/`. Public contracts are frozen on
demand (see `harness/reports/public-contract-freeze-proposal.md`).

## Framework autonomy and the hammering loop (initiator's view, 2026-12-23, reinforced by industry research)

> The core claim: **only a framework held in your own hands can be hammered;
> hammering is the source of reliability.**
> freegraph was hammered by freechain into two releases — 0.0.6 (general
> duck-typed serialization) and 0.0.7 (checkpoint type fixes); agent
> applications will later turn around and hammer freechain in return. For this
> loop to be sustainable, contracts and gates must protect it (see "The two
> constraints" below).

### The initiator's four steps

1. **Your own graph runtime**: agents can be interrupted and resumed
   (interrupt / checkpoint / resume are runtime primitives, not framework
   features);
2. **The agent framework**: uniform abstraction of the complex concepts (the
   four primitives — messages / tools / models / middleware), the Agent Loop
   hammered reliable (mandatory Goal review + deterministically ordered
   middleware dual-track + test gates);
3. **Web-based agents**: the only human-machine interface is the browser; a web
   app can become a GUI desktop via Electron;
4. **Package GUI / command-line / mobile agents on top of the web base**,
   achieving cross-platform compatibility.

### Research corroboration (industry evidence)

- **Runtime primitives are the moat**: LangGraph built its own runtime for
  durable execution / resumable streams (Agent Server's threads / runs +
  resumable stream protocol); proof that "resumable / interruptible /
  streamable" belongs to the runtime layer, while the framework only does
  abstraction.
- **Start simple, take ground truth at every step, keep human checkpoints**:
  Anthropic's *Building Effective Agents* argues for weighing workflow against
  agent, having the agent take ground truth from the environment at each step,
  and keeping human checkpoints at critical judgments — corresponding to
  freechain's mandatory Goal review (evidence-only review) and HITL middleware.
- **Protocol first, thin UI**: the AG-UI protocol (typed JSON events:
  streaming / tool orchestration / HITL / state sync) and the LangGraph Agent
  Streaming Protocol show that the UI layer should consume an open event
  protocol — web / desktop / mobile are all thin clients of it; do not
  specialize the core API for the browser.
- **agent-as-model is an adapter, not the core**: the Cherry Studio API gateway
  (`127.0.0.1:23333` exposes configured models / agent capabilities as
  OpenAI / Anthropic-compatible APIs + MCP endpoints) proves the
  interoperability value of "exposing an agent to the outside as a model"; but
  it is only a client speaking another protocol, not the human interface
  itself. The two coexist above the same agent server protocol layer.

### The two constraints (PM concurrence)

1. **Owning the framework = a lifetime maintenance surface**: bugs / security /
   docs / ecosystem are on you. Constraint measures: minimal core + leaves
   mounted as needed (capabilities you do not need are firmly deferred), CI
   gates protecting the promises, public contracts frozen on demand
   (`COMPAT.md` §0 and the freeze-proposal process).
2. **"Browser-only" lands as protocol-first, thin UI**: the core emits a
   **data protocol** outward (invoke / stream / interrupt / resume / state);
   web UI / Electron / CLI / mobile / agent-as-model gateways are all clients
   of that protocol, so a second core is never forced into existence.

### Engineering the hammering loop

Every "hammer" follows a unified flow: proposal → regression / differential
re-run → freeze declaration / CHANGELOG sync. Hammer the runtime without
breaking downstream (contract baseline C1–C27 + differential anchoring); hammer
the framework without breaking applications (public-contract freezing).

### Sources

- [AG-UI: Agent-User Interaction Protocol](https://docs.ag-ui.com/introduction) ·
  [AG-UI Events](https://docs.ag-ui.com/concepts/events)
- [LangGraph Agent Server / Deployment (Agent Streaming Protocol, resumable streams)](https://docs.langchain.com/oss/javascript/langgraph/deploy.md)
- [Cherry Studio API gateway (port 23333, OpenAI/Anthropic-compatible + MCP endpoints)](https://github.com/CherryHQ/cherry-studio/blob/main/docs/references/api-gateway/README.md)
- [Anthropic: Building Effective Agents](https://anthropic.com/engineering/building-effective-agents)