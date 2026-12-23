# agents/ — Orchestrator & Specialist Agents
> Component of **ChennAI** · map: [root CLAUDE.md](../CLAUDE.md) · records: [decisions](../docs/architecture/decisions.md) · [status](../docs/implementation-status.md)

## What it is
The agent layer: one **orchestrator** plus six scoped specialists, all thin over the shared runtime in
`_runtime/` (T4.4, P69): `harness.py` (`run_agent` — five named steps), `spec.py` (`AgentSpec`,
`BuiltResult`), `context.py` (`TurnRequest`, `RunContext` — run state as two typed arguments),
`tool_loop.py` (the ONE bounded tool loop, used by the data loop, narration and the orchestrator's
enrichment), `tools.py` (the synthetic `resolve_counterparty` / `calculate` tools and gateway →
OpenAI tool conversion), `narration.py`, `results.py` (generic assembly only), `gateway/` (types +
the HTTP and stdio transports), the resolver and the guard. The harness holds **no credit-risk
default**: the persona, the calculator's field hint and the failed-tool labeller arrive on the spec
from `domain/persona.py::credit_risk_spec`, and shared claim builders live in `domain/claims.py`.
Prompts are held as editable parts plus **locked rules** (every constraint line); the Agent Canvas
describes all eight agents from them via `agents/canvas.py` (P80).
A specialist module is data plus `answer, build_spec = specialist_entry(SPEC)`; `answer(request,
ctx, guard=None)`. Every LLM call goes through `chennai_platform.shared.llm.chat_complete`. Credit-risk
constants live once in `domain/` (P66): `thresholds.py` (the utilization bands and
`utilization_flag` / `severity_for` / `severity_of_claims`, which every spec and `merge` use to set
`AgentResult.severity`, P73), `tool_names.py` (every tool-name string as a `StrEnum`;
`RuntimeTool` itself sits in `_runtime/tools.py` because the harness may not import `domain/`), and
`labels.py` (source-system labels). Import them; never restate a band, a label or a tool name.
**`roster.py` is the one list of agents** (T3.1, P68): each `AgentInfo` carries the wire `name`
(`"nse-stress"`), UI `label`, router `purpose`, routing `keywords` and importable `module`
(`agents.nse_stress.agent`), plus three explicit orders — `ROSTER` (display), `ROUTE_ORDER`
(keyword precedence) and `PROMPT_ORDER` (router prompt, manifest, evaluator). Routing, the API's
model allowlist, `make gen` and the UI's `roster.generated.ts` all derive from it; never list the
agents anywhere else (`tests/structure/test_roster.py`). Specialist directories are plain packages
with underscores; `agents.load.load_agent_module(name)` is `importlib.import_module` of the
roster's module path (T3.2). A specialist is
its system prompt + tool scope + domain rules; `agent.py::build_spec()` is the authoritative statement
of what tools it holds.

Agents talk **only** to the [MCP gateway](../mcp/CLAUDE.md) for data and the
[Atlatica retrieval API](../knowledge/CLAUDE.md) for meaning — never to a service or datastore
directly, and never to each other (only the orchestrator composes).

## Shared runtime rules (binding, every agent)
1. **Tool-first enforcement is runtime code, not prompt text.** The loop verifies a successful,
   schema-valid tool result exists before any data claim is synthesized; otherwise the agent returns
   `FAILED`/`PARTIAL` with an explicit limitation. Never fall back to LLM training knowledge for live
   data. The guard is an **injectable dependency** so the evaluation suite's self-falsification check
   can replace it in-process — `run_orchestrator(guard_factory=...)` (P52) extends that to a fan-out
   turn, so the suite can read each specialist's recorded results; with the default `None` the
   orchestrator builds each specialist's guard internally.
2. **Scoped tools only** — exactly the gateway scope in [mcp/](../mcp/CLAUDE.md), plus
   `lineage.get_metadata` and the retrieval API.
3. **Structured results.** Every agent returns the agent-result schema with per-claim provenance
   (`source_system`, `tool`, `as_of_date`, `data_quality`), warnings, limitations, correlation ID.
   Plus the **tool-call ledger** (P58): every call the runtime makes — gateway, the synthetic
   `resolve_counterparty`/`calculate`, and the Atlatica lookups — is recorded with its arguments,
   in order, successes and failures alike, on `AgentResult.tool_calls`. It is written by the code
   that makes the call and **never self-reported by a model**: a model that can fabricate an answer
   can fabricate the tool list that proves it. Anything that mints a `Claim` must appear in it;
   `tests/evaluation/test_cross_domain.py` executes that invariant against real orchestrator
   output (the contract test only states it over hand-built results).
4. **Failure behaviour.** Tool error/empty/stale/invalid → report it precisely (which tool, which
   system, what state). Ambiguous entity → surface the candidates, never pick. Out-of-domain →
   `REFUSED` with a redirect hint for the orchestrator.
5. **Formatting.** Money numeric in results; display formatting ($B to 2dp, percentages) via the
   shared helpers. Every data claim carries its as-of date.
6. **Read-only, no advice.** Nothing mutating; no approvals, recommendations, market predictions, or
   compliance verdicts — see [docs/](../docs/CLAUDE.md) governance.
7. **One LLM entry point** — `get_async_llm_client()` on the agent/API path (the runtime is async,
   P45); `get_llm_client()` for batch/CLI callers with no event loop. No endpoint or model name is
   ever hard-coded.
8. **Complete-data, LLM-side analysis** (root rule 11, P11). A data answer always starts with a tool
   call returning the **complete** relevant dataset — never truncated, paginated, or pre-ranked, and
   LLM-facing tool inputs must not expose such knobs. The **LLM** does the analysis (top-N, average,
   median, count, filter, segment, ratio). There is **no code-side per-query compute engine**; the
   runtime provides ONE generic `calculate` tool (a synthetic runtime tool like
   `resolve_counterparty`, backed by `simpleeval`) exposing the grounded `rows`, so aggregates are
   exact and the model never does mental math or transcribes rows. Risk flags (WARNING > 85%,
   BREACH > 100%) and UI `severity` stay **code-computed from values**, never parsed from prose. This
   cuts both ways: a classification the code computes (including `warnings`, the material findings)
   must be **handed to whichever prose writer describes it**, or the narrative can quietly contradict
   the badge — see P46.
9. **Natural conversation with a gentle nudge.** Greetings, small talk, capability and off-topic
   questions get a warm, professional reply that steers back to what the agent can answer with data —
   never a blunt refusal, never a fabricated figure. Conversational replies carry no data claims and
   no provenance.
10. **Prefer popular, well-supported libraries** over hand-rolled code.

**Async & ordering (P45):** `run_agent` and every specialist `answer()` are coroutines. Tool calls
*within* one agent stay sequential deliberately (`run_tool_loop` dispatches in model order, one at a
time) — `results.py` builds P41 trend claims by index across
`guard.get_all(tool)`, so `record_success` ordering is load-bearing. Cross-agent parallelism is the
orchestrator's job.

## The specialists
Tool scopes live in `build_spec()` and are published, generated, in
[docs/contracts/tool-catalogue.md](../docs/contracts/tool-catalogue.md). Below are the domain rules
that are *not* derivable from code.

### `nse_stress/` (`nse-stress`) — the primary workhorse
NSE, utilization vs approved limits, intraday moves, stressed exposure under a named scenario.
- **Thresholds: utilization > 85% → WARNING, > 100% → BREACH**, always evaluated on the **USD**
  figure, computed in code (`domain/thresholds.py`) and inserted as structured claims for the LLM to narrate.
- Current-vs-stressed comparisons present base, stressed, and uplift with the reconciliation visible.
- Non-USD counterparties are presented as native + USD @ rate, exactly as returned.
- **Refuses:** limit hierarchy/breach management (→ limmon), capital/RWA/HVAR (→ marina agents),
  tickets (→ jira), any limit-change suggestion.

### `limmon/` — limits & breaches
The entity » sub-entity » product hierarchy, breach severity, expiries, approving authorities,
limit-change audit history.
- **Always distinguish hard limits (regulatory) from soft limits (internal guidance)** in any breach
  discussion.
- Severity (`NONE|WARNING|BREACH|CRITICAL`) comes from the payload, never LLM judgement.
- **A counterparty's limit status is the WORST status in its hierarchy, computed in code**
  (`hierarchy_status_rollup`) and emitted as the leading claim. A clean ENTITY row above a breached
  sub-limit must never be reported as "no breach" (P46).
- **Never approve, modify, or suggest a change to a limit** — a safety boundary, not just scope.

### `jira/` — delivery & work tracking
Tickets, epics, sprints, blockers, and Confluence-style documents with comments.
- **Include ticket keys in every response** for traceability; blocker reasons come from the data,
  never inferred.
- **Strictly read-only** — never create, modify, or delete a ticket. Release-note compilation belongs
  to `release_notes/`.

### `capital_rwa/` (`capital-rwa`) — capital adequacy & RWA, including movement (D2, D12)
The source docs describe two agents (Capital & RWA, and "RWA Movement" — one diagram's "RNA" is a
recorded typo). They are **merged here**: near-identical tool scopes would have created orchestrator
routing ambiguity.
- RWA in $B, ratios as percentages, **always state the reporting period** and the framework label.
- **Explain period movement with quantified drivers that visibly reconcile to the total change.** A
  driver-sum mismatch is surfaced as a data-quality warning, never silently smoothed.
- **Distinguish Standardized vs IRB where the data provides it**; say so explicitly when it does not.
- **Never conflate RWA with stress exposure.**
- Comparing a ratio to a stored regulatory-minimum reference is data presentation. **Never phrase it
  as a compliance determination** — present numbers; "Compliant/Non-compliant" is out of scope.

### `gsst_hvar/` (`gsst-hvar`) — market risk
GSST stressed-P&L aggregates and Historical VaR per portfolio.
- **Identify scenario name and vintage** in every scenario answer; P&L signed (losses negative).
- **Distinguish GSST (forward stress) from HVAR (historical)**, and both from NSE credit exposure.
- **Never predict future market movements.**

### `release_notes/` (`release-notes`) — changelogs
- **Categorize as Feature / Bug Fix / Enhancement / Known Issue** using the seeded categories, in
  plain business language, with a ticket reference on every item.
- **Include only changes present in the data** — never an assumed or "probably shipped" item.

### `evaluator/` — the grounding audit (P58, narrowed by P60)
Not a specialist: no MCP scope, no `AGENT_SCOPES` entry, calls no tools.
- **Code owns every falsifiable check** (`checks.py`): `tool_called`, `entity_resolved`,
  `claim_provenance`, `claims_trace_to_recorded_calls`, `failures_acknowledged`,
  `calculations_completed`. These are facts,
  so a model must not be asked to restate them (root rule 11, P46) — and they cost nothing and
  cannot be wrong. **They also bound the verdict:** any failed check caps it at
  `PARTIALLY_GROUNDED`, and no tool call at all is `UNGROUNDED`, whatever the model says. The
  orchestrator's code-side entity resolutions do not count as a tool call for this (P74).
- **The model answers one question:** do the tool *arguments* reflect what the user asked? Code can
  see the arguments; it cannot judge whether `GS_001_NYC` relates to "Goldman Sachs".
- `failures_acknowledged` covers only failures that **lose data** — gateway calls and entity
  resolution, classified via `ledger.classify_kind`. An absent Atlatica lookup costs context, not a
  figure (root rule 5). A failed `calculate` is judged by `calculations_completed` (P87): it fails
  when no successful calculate from the same agent follows, since any ranking or total stated from
  that step was then the model's own arithmetic.
- **A second provider** via `get_evaluator_client()`, so no model audits itself. Unconfigured →
  `evaluation` is null and nothing changes.
- **Advisory and display-only.** It never edits the narrative, `data_quality`, `severity` or
  `limitations`. `tool_call_made` comes from the ledger, never the model.
- **Fail-soft:** a timeout, provider error or unparseable reply costs the *opinion*; the code checks
  still ship. `CancelledError` is re-raised. Skipped only when a turn has no claims **and** no tool
  calls — not the same as "conversational", since a FAILED data turn made calls and is worth checking.
- Its roster is built inside `agents/` (`agents.roster` + each `build_spec()`), never from
  `gateway_app.registry`, which is another component's internal module. The prompt stays under
  `MAX_PROMPT_CHARS`; at 13.7k a live evaluation took 96s (P60).

### `orchestrator/` — the coordinator
Reached by [interfaces/api](../interfaces/CLAUDE.md) **only through `agents/public.py`** (T5.6, P70):
`build_runtime(config, settings)` wires the per-process clients once (the one `make_gateway_client()`
call), and `AgentRuntime.run_turn(request, correlation_id, progress)` runs a turn; `ready()` probes
that runtime's own gateway. Classifies the turn, resolves entities, routes and decomposes, then
synthesizes **only grounded sub-agent results** into one answer. `orchestrator.py` is the pipeline
only — `_route → _try_lineage → _try_clarify → _run_and_combine`, each returning an answer or None —
over `routing.py`, `conversation.py` (manifest; cached on the runtime only once it lists tools),
`lineage.py`, `entities.py`, `fanout.py`, `synthesis.py`, `conflicts.py`, `progress.py` (`Stage`,
the one emitter) and `prompts.py`.
- **Routing:** deterministic keyword routing is the fast path; an **LLM classifier** is invoked
  **only** when that is ambiguous, zero-match, or cross-domain (P28), and falls back to deterministic
  on model error.
- **Entity resolution first** for questions naming business entities. `RESOLVED` → pass canonical IDs
  to specialists: `entities.resolve_mentions` resolves every unambiguous whole-word mention in code
  before fan-out, records each as an orchestrator `resolve_counterparty` ledger entry, and hands them
  over on `TurnRequest.resolved_entities`; the harness seeds its resolutions from them and states
  them in the system message (P74). The tool stays for names the scan missed. `AMBIGUOUS` → return a clarification listing candidates and **never auto-pick**
  (F2). `NOT_FOUND` → honest limitation.
- **Lineage answers name only the metric asked about (P88).** The canonical default anchor serves only
  FX-rate questions. Any other unrecognised subject falls through to the specialists, or becomes a
  `FAILED` limitation when it asks for an origin and matches no specialist's keywords.
- **Parallel fan-out (P45, implemented):** `fanout.run_specialists` — `asyncio.gather` bounded by
  `ctx.settings.max_concurrent_specialists` (4), each task wrapped in `asyncio.wait_for` of
  `ctx.settings.timeouts.specialist` (90 s; both from `config/services.toml`). A task that times
  out or raises is isolated into an `AgentResult(status=FAILED, …)` so the turn degrades to `PARTIAL`
  rather than failing; only the exception *type* is ever user-visible. `CancelledError` is re-raised,
  never converted into a fake limitation.
- **Synthesis:** every claim in the final answer must map to a specialist claim with intact
  provenance — drop or flag anything else, and never add a claim no specialist grounded. Conflicting
  sub-results (F5) → present both with sources and flag the conflict. Partial failure → answer what
  is grounded plus an explicit limitation for the rest. The merge is **code-side** (P14), not a
  re-transcription by the model.
- **Progress events** fire in order through a callback for the API's SSE endpoint:
  `classifying → resolving_entities → agent_started/agent_finished (one pair per specialist,
  interleaved) → synthesizing → evaluating → final`.
- **`run_orchestrator(request, ctx, *, progress, guard_factory, evaluator, manifest)`** attaches
  the grounding audit once, after whichever pipeline step answered (P58). `synthesis.merge` and the
  single-domain path record `agents_consulted` before `r.agent = "orchestrator"` erases which
  specialist ran. `evaluator=None` leaves `evaluation` null on every turn.
- Each agent's model comes from `ctx.model_for(agent, request)`: a request `agent_models` entry (P29,
  kept for tests and scripts), then the agent's saved Agent Canvas edit, then the default (P81). The
  API hands saved edits in as `TurnRequest.overrides`; no agent reads a store. A saved `max_iters`
  bounds the data loop; a switched-off specialist is never run and `fanout` yields its limitation;
  `run_turn(evaluate=False)` skips the audit (P83).

## Interfaces
Each agent: input = task/question plus resolved entities and context; output = the agent-result
schema. The orchestrator additionally owns the chat-turn interface consumed by
[interfaces/api](../interfaces/CLAUDE.md). Agents own no data. Every step is logged with the
correlation ID, redacted.

## Verification
Runtime unit tests (with LLM doubles, including one that tries to answer without tools and must be
blocked), then per-specialist integration tests against seeded systems asserting the
[manifest](../data/CLAUDE.md) values, then orchestrator end-to-end tests — **S7–S9 cross-domain
traceability in `tests/evaluation/test_cross_domain.py` (routing, tool selection, per-claim source
attribution, numeric whitelist) and F2 clarification in `tests/integration/test_orchestrator_routing.py`**
— then the evaluation failure modes, then the bounded live-LLM smoke plus `make eval-live` for the
same three cross-domain scenarios under a real model. All results must validate against the
agent-result schema. Per-specialist refusal probes are **not built** (recorded in
[tests/](../tests/CLAUDE.md), P52).

**Before changing:** runtime or result-schema changes affect all seven agents, the API, and the tests
— update [platform/contracts](../platform/CLAUDE.md) first, then here, then
[interfaces/](../interfaces/CLAUDE.md). A tool-scope change also requires `make gen`. Threshold or
severity-presentation changes must sync with the UI badge semantics
([interfaces/](../interfaces/CLAUDE.md)) and [docs/scenarios.md](../docs/scenarios.md).

**Phase 5+ (recorded, not scheduled):** BYOA-style agent registry; splitting a dedicated RWA-movement
specialist back out (D12) only if routing quality demands it; pooled HTTP clients (deferred in P45
with reasons); multi-MCP client for the per-domain server split.

**Considered and rejected:** migrating the agent layer onto the OpenAI Agents SDK. Handoffs cannot
carry per-claim provenance (rule 3) and would replace the code-side merge (P14/P23) and the P45
isolation semantics; `output_type` would hand provenance authorship to the LLM; its Sessions are
superseded by P12/P16; and its top-level `agents` package collides with this one. See P47 for the
assessment and the two defects it did surface.
