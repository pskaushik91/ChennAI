# ChennAI — Architecture Decision Log

Freeform ADR log, and the authoritative record for every decision the root `CLAUDE.md` cites by ID.
Decisions D1–D12 are recorded first — the binding reconciliations of contradictions in the upstream
source documents; later material decisions (P1…) are appended with date, context, decision, and
consequences.


---

## D1 — Namespaced MCP tool names (not `getMadRiskData`/`getCreditRiskData`)
**Context:** Source docs use both `getMadRiskData` and `getCreditRiskData` for the same MadRisk
tool, plus other camelCase names.
**Decision:** Tools are namespaced `<domain>.<action>` (e.g. `credit_risk.get_nse`). Legacy
camelCase names are future compatibility aliases only; not implemented in Phase 1.
**Consequences:** All agents/tests reference namespaced names; a name regex guards the registry.

## D2 — "RNA Agent" is a typo for RWA
**Decision:** Scope is RWA, implemented inside `agents/capital-rwa` (see D12). Phase 2.

## D3 — Marina is a REST simulator over SQLite
**Decision:** Snowflake/S3 is production-only context; POC Marina is a FastAPI+SQLite service. Phase 2.

## D4 — GSST split between stress-analyzer and marina
**Decision:** Scenario definitions/runs live in stress-analyzer; aggregated GSST/HVAR/RWA/capital
reporting lives in marina. Phase 2.

## D5 — MadAuth JWT / Quill / MRM/NAC are production concepts
**Decision:** POC implements no auth and no governance workflow; documented in `docs/governance`.
**Scope clarification (2026-07-25):** this decision covers **governance and auth concepts only** —
enterprise authentication (MadAuth JWT), the document/integration layer (Quill), and model-risk
governance (MRM/NAC). It does **not** cover limit monitoring. **LimMon is fully implemented** in the
POC: a running FastAPI simulator on port **8103** (`services/limmon`, `source_system="lms"`) with
three gateway tools (`limits.get_status`, `limits.get_breaches`, `limits.get_limit_audit`) and its
own specialist agent (`agents/limmon`). It is exercised by scenarios S2, S12, S19, F5 and the live
gate. An earlier revision of this list wrongly included LimMon, which contradicted that; see P44.

## D6 — RAGi / vector-DB RAG (superseded by P26)
**Decision (original):** Atlatica used deterministic lexical retrieval; embeddings optional later.
**Update:** RAGi (embeddings/semantic retrieval on top of the lexical baseline) is scheduled for
**Phase 3** — see **P26**. Lexical matching remains the deterministic fallback.

## D7 — UI is `interfaces/analyst-ui` (not `madrisk-agent-ui`).

## D8 — Phase-1 shared MCP gateway, namespaced for later per-domain split.

## D9 — Source-doc figures are illustrative only
**Decision:** Seed data is generated property-based with reconciliation invariants; no pinned
figures (including the "uplift 0.48%" arithmetic typo).

## D10 — Real institution names appear only as aliases of fictional demo entities
**Decision:** e.g. `GS_001_NYC` has alias "Goldman Sachs"; all data is fabricated; no figures are
tied to real institutions.

## D11 — Realistic generated dataset, no pinned figures, expectations manifest
**Decision:** Smallest dataset satisfying the scale spec; scenarios asserted against a generated
manifest, not hard-coded numbers.

## D12 — Merged Capital & RWA agent (owns movement analysis too)
**Decision:** One Capital & RWA agent owns broad ratios and movement/driver analysis. Phase 2.

---

## Phase-1 implementation decisions (this build)

## P1 — Single shared Python virtualenv for the whole POC
**Date:** 2026-07-17
**Context:** Root §5.9 mandates Python+FastAPI for all backend components but does not require
per-service isolation; this is a locally-run POC.
**Decision:** One `.venv` at the repo root with one installable package `chennai_platform`
(subpackages `contracts`, `shared`, `observability`, `security`). Services, gateway, agents, and
the API import `chennai_platform`; they never import each other's internal modules (Lego rule
still enforced by import discipline and the layering grep).
**Consequences:** Simpler local runs (`make dev-up`). Per-service venvs remain a Phase-2 option if
dependency isolation is ever needed.

## P2 — MCP gateway is an HTTP JSON tool server, not an MCP-transport (stdio) server
**Date:** 2026-07-17
**Context:** `mcp/shared-gateway` §"What must be built later" permits "a plain FastAPI JSON-RPC
shim ... record why in decisions.md" instead of a FastMCP stdio server. Every other component in
the POC is HTTP; agents run in-process in the API for Phase 1.
**Decision:** The gateway is a FastAPI service on port 8300 exposing `GET /tools` (discovery,
optionally scoped by `?agent=`) and `POST /tools/{tool_name}/invoke` (execution). Tool contracts,
namespacing, scoping matrix, envelope propagation, and structured errors are all honored — only
the transport differs from stdio MCP.
**Consequences:** Uniform HTTP testing across the stack; the tool-registry/description/scoping
design is transport-agnostic, so a later swap to a FastMCP stdio server is contained to the
gateway. Recorded as a deliberate deviation from a literal MCP stdio server.

## P3 — Configured model for the Phase-1 live gate: `gpt-4o-mini`
**Date:** 2026-07-17
**Context:** Root §6 — the model is a configuration choice selected when live testing requires it.
The provided `.env` contained only `OPENAI_API_KEY` (an OpenAI key; no `OPENAI_BASE_URL`, so the
client targets the default OpenAI endpoint) and no `OPENAI_MODEL`.
**Decision:** Added `OPENAI_MODEL=gpt-4o-mini` to `.env` (config, not source). `gpt-4o-mini`
supports OpenAI function/tool calling reliably and is economical for a bounded tracer-bullet loop.
No model name is hard-coded in source — `load_config()` reads it from env only.
**Consequences:** If the Phase-1 gate shows the model cannot drive the tool-first loop reliably,
changing `OPENAI_MODEL` (e.g. to `gpt-4o`) is the sanctioned fix and will be recorded here with
evidence. The acceptance report names the model actually used.

## P10 — Bulk `credit_risk.get_utilization_overview` tool + GFM table rendering
**Date:** 2026-07-17
**Context:** Users ask for portfolio-wide answers ("list all 30 counterparties with their
utilization as a table"). The only tools returned one counterparty at a time, and the bounded
agent loop can't call `get_nse` 30×, so the model produced a partial/garbled answer. Separately,
`react-markdown` without `remark-gfm` rendered markdown tables as raw pipes.
**Decision:** (1) Added madrisk endpoint `GET /api/v1/utilization` (all counterparties' NSE/limit/
utilization at one as-of date, paginated) and gateway tool `credit_risk.get_utilization_overview`
wrapping it; the NSE/Stress agent grounds one claim per counterparty and synthesizes a
WARNING/BREACH-band summary; the LLM renders a table from the verified rows. (2) Enabled
`remark-gfm` in the UI so markdown tables render as real HTML tables (with horizontal scroll).
**Consequences:** Portfolio-wide/table/ranking questions are answered from a single grounded bulk
call (every row has provenance). Registry now has 4 `credit_risk.*` tools. Grounding unchanged —
figures still come only from tools.

## P12 — Per-conversation chat memory via a libSQL knowledge graph (supersedes P9)
**Date:** 2026-07-17
**Context:** Product owner asked for a "lightweight libSQL knowledge graph" chat memory to make
conversations natural; root §5.9 was updated to permit SQLite/libSQL KGs.
**Decision:** New top-level `memory/` component — a nodes/edges graph over an **embedded libSQL**
database with recursive-CTE traversal (mirrors the Atlatica KG pattern). Scope is **per-conversation**
(keyed by `conversation_id`, resets on New chat). Extraction is **hybrid**: deterministic entity-
linking (canonical registry) + a light LLM fact pass (user name/interests). The **API orchestrates**
memory (writes turns/entities/facts, retrieves a compact context injected into the agent) so agents
stay pure. The UI sends a stable `conversation_id` (new uuid per chat). This supersedes the
browser-localStorage stopgap (P9); the UI still persists the visible transcript locally.
**Client choice:** `libsql-experimental`/`libsql` (native Rust bindings) do **not** build on Python
3.14; **`libsql-client`** (embedded `file:` URL) does and is used. The sync client keeps a background
thread, so scripts/tests must `close()`; the long-lived API process reuses one instance. Fact
extraction runs only when the message has first-person cues (avoids an LLM call on data queries).
**Consequences:** Natural multi-turn chat ("Hi Kaushik…", resolving "its limit"); memory failures
never block or unground an answer.

## P13 — UI visual identity: brand palette, distinctive type, no "AI-slop" tells
**Date:** 2026-07-17
**Context:** Product owner set a look-and-feel direction (root rule 12).
**Decision:** Refined enterprise-fintech dark console on a neutral gray foundation with the brand
palette used semantically — `#209dd7` blue (interactive/brand), `#ecad0a` amber (WARNING), `#753991`
purple (secondary accent: brand mark, provenance header), plus a clear red for BREACH. Type:
**Hanken Grotesk** (UI) + **IBM Plex Mono** (figures, IDs, provenance) via Google Fonts. Explicitly
avoids the banned "AI-generated" tells: no background gradients, no purple backgrounds, no gradient
buttons, no single-side accent-border cards (provenance is a full-bordered panel). A three-diamond
amber/blue/purple mark is the distinctive brand element.
**Consequences:** All badge/table/provenance class names preserved (browser tests unaffected).

## P11 — LLM-side analysis over complete grounded data (project-wide, all phases)
**Date:** 2026-07-17
**Context:** RCA of the "wrong top 10" / "false BREACH badge" bugs showed neither was an LLM
hallucination — code handed the LLM a name-sorted truncated subset, and the UI derived a badge from
prose. Product owner's chosen direction: LLM-side analysis, not a code-side query engine (which
would bloat the system and can't anticipate every query).
**Decision (binding for every agent, Phase 1 and later):**
1. Data answers always start with a tool call returning the COMPLETE relevant dataset — never a
   truncated/paginated subset. LLM-facing tool inputs must not expose truncation/ordering knobs
   (the overview tool now takes only `as_of_date` and always returns all counterparties + entity
   type; ranking/aggregation/filtering is the LLM's job over the full data).
2. The LLM performs all analysis (top-N, average, median, count, filter, segment, ratio) from that
   grounded data. Exact arithmetic/selection is done via ONE generic `calculate` tool (simpleeval)
   that exposes the grounded `rows` to the model — so it never does mental math, transcribes, or
   miscounts. This is a single generic capability, NOT a per-query function library.
3. Domain risk flags (WARNING > 85%, BREACH > 100%) and UI `severity` are computed in code from
   values (never parsed from prose); the LLM layers additional analysis on top. Band definitions
   are pinned in the analysis prompt so "warning band" etc. resolve to the authoritative thresholds.
**Evidence (live, gpt-5.4-nano):** avg-all 56.83%, avg-top-5 86.41%, count>80%=5, avg NSE of 13
banks $1.46B, warning-band=3, median 48.89% — all exact vs ground truth (before the calculator,
nano returned 52.55% / 86.01% and mis-selected banks).
**Consequences:** Any analytical NL query is answerable and exact without pre-coding it. The
`calculate` tool is a runtime synthetic tool (like `resolve_counterparty`), not a gateway/MCP tool.

## P7 — Model changed to `gpt-5.4-nano` (supersedes P3's gpt-4o-mini)
**Date:** 2026-07-17
**Context:** Product owner requested `gpt-5.4-nano` as the underlying model.
**Decision:** `OPENAI_MODEL=gpt-5.4-nano` in `.env` (config only; no model name in source).
**Evidence:** Probed live — the model accepts `temperature=0` and OpenAI tool-calling, answers
conversationally, and drove the tool-first loop end-to-end. The Phase-1 live gate
(`scripts/live_smoke.py`) passed with it: grounded GS_001_NYC 87.00% WARNING answer with full
provenance. Acceptance report names the model actually used.
**Consequences:** Supersedes P3. If a future check shows it can't drive the loop reliably,
changing `OPENAI_MODEL` remains the sanctioned fix (root §6).

## P8 — Grounding applies to DATA CLAIMS; conversation may be natural
**Date:** 2026-07-17
**Context:** The tool-first guard was refusing ALL turns without a tool result, so greetings
("Hi") and capability questions got a blunt "refusing to answer from model knowledge" limitation
— poor UX that hides what the tool can do.
**Decision:** Tool-first grounding is enforced on **data claims** (the provenance-bearing figures
the UI shows), not on the whole conversation. The agent now: (a) replies naturally to greetings/
capability/off-topic without inventing figures; (b) for data questions still MUST call tools and
NEVER states a counterparty figure without a tool result in that turn; (c) on unknown counterparty
or upstream failure, gives a friendly nudge that lists what IS available instead of a bare "no".
Conversational replies carry **no claims and no provenance block**, so nothing ungrounded is ever
presented as data. The runtime still produces zero data claims without a successful tool result
(the self-falsification guarantee is preserved and unit-tested).
**Consequences:** Natural chat with grounding intact. `agents §shared rule 1` reinterpreted as
"no *data claim* without a tool result" (documented here); the injectable guard is unchanged.

## P9 — Chat persistence via browser localStorage (NOT libSQL)
**Date:** 2026-07-17
**Context:** Product owner asked for persistent chat memory, suggesting "lightweight libsql".
Root §5.9 explicitly forbids libSQL (out-of-scope future option), and interfaces/api lists
server-side conversation persistence as a non-goal (context travels with the request).
**Decision:** Durable chat memory is implemented **client-side in the browser (`localStorage`)**:
the conversation survives page reloads and is cleared by "New chat". Conversation *memory* for the
LLM is provided by threading the full turn history into each request (already supported end-to-end).
No banned dependency and no server-side conversation store is added.
**Consequences:** Meets the intent (persistent, natural multi-turn chat) within the architecture.
A server-side conversation store (plain SQLite, which the stack already uses — never libSQL) can be
a Phase-2 item if cross-device history is ever required; that would need an interfaces/api spec change.

## P6 — Added `credit_risk.list_counterparties` gateway tool
**Date:** 2026-07-17
**Context:** Users reasonably ask "which counterparties do you have data on?" The NSE/Stress
agent only had `credit_risk.get_nse` and `credit_risk.get_exposure_products`, so this in-scope
question hit a tool-first refusal (no tool could ground a listing) even though madrisk-credit
already exposes `GET /api/v1/counterparties`.
**Decision:** Register `credit_risk.list_counterparties` (within the approved `credit_risk`
namespace, permitted per mcp/CLAUDE.md) wrapping that endpoint; add it to the NSE/Stress scope;
extend the agent's result-builder to ground a listing answer. Tool-first grounding is preserved
(the listing comes from the tool, never model knowledge).
**Consequences:** "What can I ask about / list counterparties" now returns a grounded,
provenance-carrying answer. Registry now has 3 `credit_risk.*` tools.

## P5 — Unique FastAPI package names per service (not a shared `app`)
**Date:** 2026-07-17
**Context:** Each service's suggested layout is `app/`. With a single shared venv (P1), pytest
imports several services in one process, and multiple packages named `app` collide in
`sys.modules` (first import wins), breaking test collection.
**Decision:** Each Python app uses a unique top-level package name: `madrisk_app`
(services/madrisk-credit), `gateway_app` (mcp/shared-gateway), `api_app` (interfaces/api).
uvicorn targets and tests reference these names. Relative imports inside each package are
unchanged.
**Consequences:** Collision-proof imports across the test suite; uvicorn `--app-dir` still
scopes each service. Future services follow the same `<name>_app` convention.

## P4 — Phase-1 seed scope: madrisk-credit only
**Date:** 2026-07-17
**Context:** Phase-1 tracer bullet needs only the `credit_risk.*` slice (root §4).
**Decision:** The seed generator in Phase 1 produces the full canonical registry plus
madrisk-credit exposure history and the S1 manifest entry. The remaining five systems' seeds land
in Phase 2. The generator is structured so those modules are additive.
**Consequences:** The S1 scenario is fully exercised end-to-end now; other scenarios (S2–S9,
F2–F5) are Phase 2.

---

## Phase-2 planning decisions (risk-adjusted, pre-build)

## P14 — Code-side claim merging in the orchestrator (no LLM re-transcription)
**Date:** 2026-07-17
**Context:** Phase-2 risk review. `gpt-5.4-nano` is weak at mental math/transcription (the reason
P11's `calculate` tool exists). Orchestrator synthesis re-stating specialist figures in prose
would reintroduce the "wrong figure" bug class one layer up.
**Decision:** Specialist agent-results (already structured with per-claim provenance) are merged
**in code** by the orchestrator; the synthesis LLM writes narrative *around* claims it references
but never re-types figures. Extends the P11 pattern to the synthesis layer. Conflicting
sub-results (F5) are presented side-by-side with both sources, flagged in code.
**Consequences:** Cross-domain answers stay exact and per-claim traceable regardless of model
strength; synthesis-quality risk on a nano model is largely defused.

## P15 — Deterministic-first routing; LLM classification only as fallback
**Date:** 2026-07-17
**Context:** Every chat turn through a pure-LLM orchestrator pays classification + decomposition
+ synthesis LLM calls on top of each specialist's own loop — slow, costly, and the riskiest part
for a nano model. The orchestrator spec already permits a direct fast path for trivial lookups.
**Decision:** A rule/keyword classifier routes clearly single-domain questions straight to one
specialist; the LLM classifier runs only for ambiguous/cross-domain turns. Routing decisions are
logged under the correlation ID and are testable without a live model.
**Consequences:** S1-class questions keep Phase-1 latency; routing is deterministic and cheap to
test; the live model's job shrinks to what actually needs it.

## P16 — Memory orchestration stays in the API (resolves the handoff §6.11 open question)
**Date:** 2026-07-17
**Context:** `docs/phase-2-handoff.md` left open whether per-conversation memory (P12) moves into
the orchestrator when it replaces the direct route.
**Decision:** Memory orchestration remains in `interfaces/api` — it writes turns/entities/facts
and injects compact context, exactly as in Phase 1. The orchestrator stays stateless; agents stay
pure.
**Consequences:** Zero churn to working, verified code; the orchestrator swap touches routing
only.

## P17 — Fault injection for F1/F4 via a debug-gated `X-Fault` header
**Date:** 2026-07-17
**Context:** Scenarios F1 (unavailable service) and F4 (malformed/schema-invalid upstream
response) require a controlled trigger; `docs/scenarios` says "via test hook" without a design.
**Decision:** Every simulator honors an `X-Fault: unavailable | malformed` request header **only
when a debug env flag is set** (default off). `unavailable` → 503; `malformed` → a deliberately
schema-invalid body. Normal operation and seed data are never polluted.
**Consequences:** F1/F4 are deterministic in integration/evaluation suites and reproducible in
browser demos; the hook contract lives in `platform/contracts`.

## P18 — The F5 conflict pair is manifest-marked and consistency-checker-exempt
**Date:** 2026-07-17
**Context:** F5 requires one *deliberate* cross-system conflict for the same fact, while the seed
consistency checker requires cross-system reconciliation — unresolved, generation would correctly
fail on its own required scenario.
**Decision:** The generator seeds exactly one intentional conflict pair, records it in the
expectations manifest as `intentional_conflict`, and the consistency checker exempts that pair
(and only that pair) from reconciliation assertions. Everything else must reconcile exactly.
**Consequences:** F5 is demonstrable end-to-end without weakening the invariant suite.

## Phase-2 implementation decisions (this build)

## P19 — Shared FastAPI service scaffold + fault hook on all six simulators
**Date:** 2026-07-17
**Context:** Five new simulators needed the same correlation middleware, error handler, health/
ready, and the P17 fault hook. Copy-pasting invited drift.
**Decision:** `platform/shared/service.py::install_common(app, name, ready_check)` wires all four
concerns once; the five new services call it, and madrisk gained the same fault hook inline. Each
service still owns its own SQLite + endpoints (no shared app package — P5 preserved).
**Consequences:** F1/F4 are injectable on every service uniformly; service `main.py` files are just
their domain endpoints.

## P20 — As-of semantics: latest snapshot on-or-before the requested date
**Date:** 2026-07-17
**Context:** The nano model sometimes supplies `as_of_date = today` (2026-07-17) to a tool, which an
exact-match query answered with NOT_FOUND — a spurious limitation for a cross-domain answer.
**Decision:** madrisk / lms / stress resolve a requested date to the latest as-of on or before it
(else the latest available); marina resolves an unknown period to the latest. This is correct
real-world as-of behaviour and makes answers robust to the model's date choices. Contract tests
that pass the exact anchor date are unaffected.
**Consequences:** Cross-domain and single-domain answers stay grounded even when the model guesses a
date; no fabricated gaps.

## P21 — Orchestrator resolves entities via Atlatica retrieval, resolver as fallback
**Date:** 2026-07-17
**Context:** Layering rule 2 wants agents to resolve entities through the Atlatica retrieval API; the
canonical `RegistryResolver` (static reference context) was the Phase-1 stand-in.
**Decision:** The orchestrator confirms ambiguous aliases (F2) through the retrieval service
(`/entities/resolve`) and falls back to the resolver when retrieval is unreachable — never
fabricating. The synthetic `resolve_counterparty` runtime tool still uses the resolver (fast,
deterministic, same canonical data). Both draw from the one canonical model, so they agree.
**Consequences:** F2 clarification is retrieval-backed and degrades gracefully; specialists stay thin.

## P22 — Contract field renames to avoid envelope-field collision
**Date:** 2026-07-17
**Context:** `MetadataResponse` and `ConceptDetailResponse` both extend the common `Envelope` (which
owns `data_quality`) yet also needed a *concept-level* data-quality field — a name clash that made
the models un-constructable.
**Decision:** The concept-level fields are `data_quality_detail` (lineage `MetadataResponse`) and
`attribute_data_quality` (retrieval `ConceptDetailResponse`); the envelope keeps `data_quality`.
**Consequences:** Both responses carry the response-level quality AND the attribute's own quality
without ambiguity.

## P23 — Orchestrator: deterministic routing, code-side merge, sectioned synthesis
**Date:** 2026-07-17
**Context:** Implementing P14/P15 concretely for the merge/synthesis step on a nano model.
**Decision:** Cross-domain answers are merged in code (claims concatenated with per-claim
provenance); the combined narrative is assembled from each specialist's OWN grounded narrative under
a source-labelled section header — the synthesis step never re-types a figure through an LLM. A
detected madrisk-vs-LimMon conflict for the same counterparty is appended as a flagged warning (F5).
**Consequences:** Cross-domain answers are exact and traceable by source regardless of model strength.

## Phase-3 planning decisions (this phase)

## P24 — MCP dual transport for Phase 3: stdio MCP server, HTTP retained for tests
**Date:** 2026-07-18
**Context:** Phase 3 moves agents onto a real MCP (stdio/JSON-RPC) transport. A full stdio-only
replacement would also force the deterministic contract/integration tests (which drive the gateway
over HTTP with `httpx`) to be rewritten as MCP clients — extra work and risk to a green suite.
**Decision:** Add a **stdio MCP server** wrapping the existing gateway registry (same 15 namespaced
tools, descriptions, scoping, structured errors) as the agent-facing path in the running stack;
**retain the HTTP tool surface** so contract tests stay simple. Transport is env-selected
(`GATEWAY_TRANSPORT=stdio|http`, default `http`). This supersedes **P2** for the running stack only.
**Consequences:** Real MCP transport is exercised end-to-end while the deterministic suite is
untouched; full stdio-only replacement and the per-domain MCP-server split are **Phase 4+**.

## P25 — Atlatica graph store on libSQL (contained swap behind the retrieval API)
**Date:** 2026-07-18
**Context:** The Phase-2 Atlatica graph is a `sqlite3` nodes/edges store; the memory KG already uses
libSQL successfully on Python 3.14 (`libsql-client`, P12).
**Decision:** Migrate `knowledge/atlatica/graph_store.py` to **libSQL** (`create_client_sync(url=
"file:…")`, `.close()` in scripts/tests), preserving the recursive-CTE traversal. The retrieval API
is the stable seam, so nothing agent-facing changes.
**Consequences:** One graph technology across the platform; the swap is invisible above the retrieval
API. A real graph DB remains a Phase-4+ option behind that same seam.

## P26 — RAGi: embeddings/semantic retrieval on top of the lexical baseline
**Date:** 2026-07-18
**Context:** D6 deferred vector RAG. Phase 3 adds it, but retrieval must stay deterministic-capable.
**Decision:** **RAGi** adds embedding-backed semantic search + similarity ranking to
`retrieval/store.py` **on top of** today's deterministic lexical matching, which remains the
**fallback** when embeddings are unavailable. Embeddings go through the existing OpenAI-compatible
client via an optional `OPENAI_EMBED_MODEL`; vectors live in the libSQL graph. (This is the **RAGi**
capability — the name the vector-RAG concept now carries; supersedes D6's "out of scope".)
**Consequences:** Better recall on paraphrased queries; deterministic behaviour preserved for tests
and offline runs.

## P27 — Incremental Atlatica ingestion (delta upsert) with a --full escape hatch
**Date:** 2026-07-18
**Context:** Ingestion currently wipe-and-rebuilds the graph every run.
**Decision:** `ingest.py` computes a **delta** vs the current graph and upserts changed nodes/edges
(idempotent); a `--full` flag keeps the wipe-rebuild. A delta run must yield a graph **equivalent**
to a full rebuild.
**Consequences:** Faster refreshes; the equivalence invariant is the ingestion round-trip test's new
assertion.

## P28 — SSE progress events + LLM-driven routing as a fallback to deterministic
**Date:** 2026-07-18
**Context:** The orchestrator routes deterministically (P15); the chat contract already anticipates
progress events, and the UI wants live status.
**Decision:** Add an SSE endpoint emitting ordered progress events (`classifying` →
`resolving_entities` → `agent_running:<name>` → `synthesizing` → `final`) via an orchestrator
progress callback; the non-streaming endpoint stays as the honest fallback. Add an **LLM classifier**
used **only** when deterministic keyword routing is ambiguous/zero-match/cross-domain (extends P15;
deterministic stays the fast path and the fallback when the model errors).
**Consequences:** Live progress in the UI and better routing on hard turns, without losing the
deterministic fast path or a non-streaming fallback.

## P29 — Per-agent, per-session model selection (nano/mini), request-scoped
**Superseded in part by P50:** the allowlist is now `{gpt-5.4-nano, gpt-5.6-luna}`. The mechanism
below is unchanged; only the second model differs. The text is left as recorded.
**Date:** 2026-07-18
**Context:** The user wants to choose the model each agent (orchestrator + 6 specialists) runs on,
from a fixed set.
**Decision:** Add `ChatRequest.agent_models: dict[str,str]` (agent name → model), validated against a
fixed allowlist **`{gpt-5.4-nano, gpt-5.4-mini}`** in `platform/shared/config.py`. The UI holds the
selection and sends it **per request** (per session); it is **not persisted server-side** and resets
on New chat. The API threads it through; the orchestrator picks the right model per specialist and
for its own classify/synthesis. A disallowed model → `VALIDATION_ERROR`.
**Consequences:** Users tune cost/quality per agent within a session; no server state to manage.

## P30 — Terminology standardization (RAGi; legacy auth-gateway codename removed)
**Date:** 2026-07-18
**Context:** Product-owner request to standardize naming across ChennAI docs.
**Decision:** The vector-RAG / semantic-retrieval capability is named **RAGi** everywhere in
`ChennAI/` (see P26). A legacy production auth-gateway codename that had appeared only as illustrative
context is **removed** from `ChennAI/` docs; where a doc previously invoked it as the POC analogue, it
now names "the POC's single env-configured OpenAI-compatible LLM client". Scope is `ChennAI/` **only**
— the six upstream source architecture documents (one level above `ChennAI/`) are read-only and keep
their original terminology **by design**.
**Consequences:** ChennAI docs use one consistent name (RAGi) and carry no legacy gateway codename; a
grep of `ChennAI/` for the legacy tokens returns zero. A documented, intentional mismatch with the
read-only upstream source docs remains.

## Phase-3 implementation decisions

## P31 — WS4 enrichment surfaces are HTTP-only in Phase 3; gateway tool count stays 15
**Date:** 2026-07-18
**Context:** WS4 adds new service surfaces (madrisk intraday, lms limit-audit, marina desk RWA +
query, work documents/comments). P24 pins the stdio MCP server to "the same 15 tools" for HTTP↔stdio
parity, and no Phase-3 acceptance item requires agents to answer over the new surfaces.
**Decision:** The new WS4 endpoints are exposed and contract-tested over **HTTP only**; the gateway
tool registry keeps exactly its 15 tools. Additive response fields (NSE `pfe_usd`/`mtm_usd`, limit
`status`, scenario `parameters`) flow through the **existing** tools unchanged. Promoting new
surfaces to gateway tools is deferred to the Phase-4+ per-domain MCP split.
**Consequences:** The P24 parity matrix stays crisp (15 tools on both transports); agents gain the
enriched fields without new tool scopes.

## P32 — Phase-3 scenario IDs S10–S14 + V1; deterministic manifest timestamp
**Date:** 2026-07-18
**Context:** WS4 requires the expectations manifest to grow and regeneration to be byte-identical;
the manifest previously stamped `generated_at` from the wall clock.
**Decision:** New manifest scenarios: **S10** madrisk PFE/MtM + intraday, **S11** parameterized
shock + authoring, **S12** temporary/pending limits + audit chain, **S13** desk-level RWA rollups,
**S14** documents/comments, **V1** AI-variance anomaly seeds (STALE / LOW_COMPLETENESS /
MISSING_OWNER / ORPHAN_LINEAGE). `generated_at` is now derived from the anchor date
(`<anchor>T00:00:00+00:00`) so two runs are byte-identical. Universe grew to 36 counterparties,
90 daily dates, 6 quarters, and 14 desks (2 per business line) — all inside the spec bands.
**Consequences:** Tests assert the new facts via the manifest; determinism is a hard test; the
`V1` orphan attribute (`ATTR-XVA` → retired domain) is an intentional referential anomaly exempt
from the zero-orphan-ID rule, mirroring the F5 exemption pattern (P18).

## P33 — Orchestrator owns the conversation; specialists do only domain work
**Date:** 2026-07-18
**Context:** After P28 added the LLM router, a conversational turn (e.g. "Hi") — which the
deterministic keyword classifier returns `[]` for — was refined by the LLM into *multiple* agents,
each of which ran its own conversational path (runtime rule 9) and greeted separately; `_merge`
stitched the greetings with `---`, and a specialist occasionally called a tool for a greeting,
attaching provenance. Product-owner feedback: the orchestrator should be the single voice, talk to
the user directly, and only reach into specialists when a turn needs data — specialists do only
their part; the orchestrator synthesizes and replies.
**Decision:** (1) The router (`llm_route`, replacing `llm_classify`) now decides
**conversational-vs-data**; a conversational turn is answered by ONE orchestrator reply
(`_conversational_reply`) with no specialists, no tools, no provenance. Greetings can never fan out.
(2) Capability answers are grounded in the **live tool manifest** the orchestrator can access
(`_capability_manifest` via `gateway.list_tools("orchestrator")`, whose scope is `{"*"}` — all 15
tools across the six subsystems + lineage, including every sub-agent's tools), memoized; awareness
never implies invocation. (3) Cross-domain data answers are composed by the orchestrator into ONE
flowing narrative (`_synthesize`) that restates the specialists' already-grounded, already-formatted
claim figures verbatim; on any synthesis failure it falls back to the deterministic source-sectioned
narrative. Provenance, `source_systems`, `tools_used`, as-of, data-quality, and `severity` remain
**code-derived from the claims** — the prose can never change them; F5 conflict flagging stays
code-enforced. This extends P14/P15/P28; the deterministic single-domain fast path is unchanged.
**Consequences:** "Hi"/capability/personal turns get one clean reply (no stitched sections, no stray
provenance) that accurately reflects the real manifest; cross-domain answers read as one voice while
staying fully traceable. On a router error for a no-keyword turn the orchestrator gives an honest
single-voiced conversational nudge rather than inventing a specialist. Grounding is not weakened —
specialists already narrate their own grounded data with an LLM (`_narrate`); the hard guarantees
live in the structured claims, not the prose.

## Phase-4 planning decisions

## P34 — Phase-4 scope: data richness + context + accessibility; the rest deferred to Phase 5+
**Date:** 2026-07-19
**Context:** Phase 3 was accepted 2026-07-18. The root "Phase 4+" backlog mixed locally runnable
functional work with infra/governance that conflicts with hard rules 9–10 or needs cloud
resources. Product direction for Phase 4: make the data layer richer and more contextual —
including upgrades to lineage and Atlatica, and matching additions to the agents' tool surface —
plus the UI accessibility item; keep the platform topology stable.
**Decision:** Phase 4 (root §4 steps 20–23; self-contained brief in `docs/phase-4-handoff.md`)
comprises four workstreams, in dependency order:
- **WS1 — Multi-currency + FX:** currency reference data + a per-counterparty booking currency +
  deterministic daily FX series. Money-bearing responses gain native currency + FX provenance as
  **additive** contract fields; **USD remains the reporting/threshold currency** (warn/breach
  thresholds keep evaluating USD figures, so Phase-1–3 scenario severities are unchanged). Marina
  exposes the FX-rates reporting surface. New manifest scenarios: S15 (cross-currency answer),
  S16 (FX-driven breach).
- **WS2 — Contextual enrichment + Atlatica/lineage upgrades:** the seeds and atlas-lineage carry
  an enriched universe (desks, documents, currencies/FX feed, intraday & audit concepts; deeper
  lineage chains; richer entity aliases) with no breaking schema change; Atlatica ingestion
  (incremental and --full, delta ≡ full re-proven), retrieval, RAGi, and AI Variance cover the new
  node/edge types behind unchanged endpoint contracts. New scenario S17 (lineage-grounded
  contextual answer) + V2 anomaly seeds over the new types.
- **WS3 — Agent tool-surface expansion:** the Phase-3 enriched surfaces + the WS1 FX surface are
  promoted to namespaced gateway tools on **both transports**, with HTTP↔stdio parity maintained
  at the new tool count. This **partially reverses P31**, which had frozen the registry at 15
  pending the per-domain split; the split itself stays deferred. Specialist scopes and prompts
  extend per domain; the orchestrator's `*` scope and capability manifest (P33) pick the new tools
  up automatically; the complete-data rule (P11) applies to every new tool.
- **WS4 — UI accessibility:** axe-driven audit + fixes — zero serious/critical violations, full
  keyboard operability, aria-live streaming updates, focus management — preserving the brand look
  (root rule 12).
Deferred to **Phase 5+**: per-domain MCP servers + full stdio-only replacement + D1 compatibility
aliases + per-domain credentials/audit; BYOA agent registry + a dedicated RWA-movement agent
(D12); quality-gate infra (CI, coverage floor, load smoke, visual regression, OpenAPI schema-drift
snapshots); the D5 governance layer (would amend rule 10 — a product decision, not an engineering
default); Docker/Kafka/Redis/Kubernetes/cloud (rule 9; the workspace is not a git repository, so
cloud CI has no anchor today); Neo4j; OpenTelemetry; versioned contract packaging;
chaos/adversarial testing; service feature depth (four-eyes limit workflow, live user-authored
stress runs, worklogs/edit history, tick-level feeds, position-level attribution, multi-release
publishing, counterparty-level RWA drill-down, learned retrieval ranking, streaming ingestion);
rate limiting/authn; cross-session user history; docs site.
**Consequences:** Phase 4 stays fully local, inside the hard rules, and topology-stable (all ports
unchanged; both gateway transports retained; retrieval endpoint contracts unchanged). Component
CLAUDE.md roadmap notes now distinguish scheduled Phase-4 work (tagged WS1–WS4, P34) from the
Phase-5+ backlog. The canonical "money stored numerically in USD" constant gains native-currency +
FX fields (additive) when WS1 lands. In-phase implementation decisions start at P35.

## Phase-4 implementation decisions

## P35 — WS1 currency set, FX model, and additive money contract
**Date:** 2026-07-19
**Context:** WS1 adds multi-currency + FX while USD stays the reporting/threshold currency and every
Phase-1–3 response must validate unchanged.
**Decision:**
- **Currency set:** USD (base) + four quote currencies **EUR, GBP, JPY, SGD** (`data/canonical`
  `CURRENCIES`). INR was considered but dropped — no seeded entity is domiciled in India, so it
  would carry no booking data. Booking currency is derived deterministically from each
  counterparty's location suffix (`booking_currency_for`), keeping a clear USD majority (19/36).
- **FX series:** deterministic daily mid-rates (USD per 1 unit of quote currency, `native*rate=usd`)
  over the 90-day window + the six quarter-end anchors, a smooth per-currency walk seeded from the
  code (`data/seeds/gen_fx.py`); EUR carries a mild upward trend so the S16 crossing has a usable
  date pair. Marina serves it at **`GET /api/v1/fx/rates`** (latest-on-or-before, P20).
- **Contract:** additive only. New `MoneyEnvelope(Envelope)` carries `currency`/`fx_rate_used`/
  `fx_as_of` (USD/None default) on money-bearing responses; per-record native twins
  (`nse_native`, `limit_native`, `utilized_native`, …) are added where a record can be non-USD;
  new `FxRate`/`FxRatesResponse`. No field renamed or removed — the entire prior contract suite
  passes unmodified.
- **Exactness:** non-USD money is stored native at the row's rate so `usd == round(native*rate,2)`
  holds exactly (helper `to_native`); USD rows stay byte-identical to Phase 3. The **S16**
  counterparty (`BNP_008_PAR`, EUR) is the intentional mixed-currency case: a fixed native
  exposure against a fixed USD limit, so its USD utilization crosses 100% purely from the FX move
  (WARNING→BREACH between two dates). Its USD-denominated limit's native twin is a display value
  (≤$1 tolerance), documented like the F5/V1 exemptions.
- **New scenarios:** **S15** (cross-currency record) and **S16** (FX-driven breach) in the manifest.
**Consequences:** Cross-currency answers carry native + USD + FX provenance; USD-booked records are
explicitly USD; the anchor-date utilization overview now legitimately contains the S16 breach.

## P36 — WS2 enriched lineage universe via additive graph nodes/edges
**Date:** 2026-07-19
**Context:** WS2 enriches Atlatica with new concept types (desks, documents, currencies, an FX feed,
intraday/audit concepts) and a deeper FX lineage chain, while the retrieval endpoint contracts and
the graph nodes/edges tables stay unchanged.
**Decision:**
- **Transport:** the enriched universe rides two **additive** atlas-lineage endpoints
  (`GET /api/v1/graph/nodes`, `GET /api/v1/graph/edges`, backed by two additive tables) that only
  ingestion reads. Existing atlas endpoints (definitions/attributes/lineage/data-quality/mappings)
  are untouched, so the gateway `lineage.*` tool and S5 are unaffected.
- **New graph kinds** (as `kind` values, not new graph tables — P25 schema unchanged): `Desk`,
  `Document`, `Currency`, `FxFeed`, `BusinessLine`, `Concept`, plus the `System` node `FX
  Conversion`. Ingestion maps them through the same node/edge model on **both** the full and delta
  paths, so **delta ≡ full** still holds on the enriched graph.
- **FX lineage:** an FX branch (`Netting Engine → FX Conversion → FX Rates Feed`) hangs off the
  existing NSE chain, giving NSE upstream lineage a **≥4-hop** path into the FX Rates Feed (S17).
  The atlas `lineage_edges` table (and thus S5) keeps only the original 4-edge chain; the FX branch
  lives in `graph_edges`, so only the retrieval graph sees it — S5 is unchanged, S17 is new.
- **RAGi** embeds the new concept kinds; the lexical fallback is unchanged.
- **AI Variance** now scans **all** node kinds: `STALE` on any node's data_quality, `MISSING_OWNER`
  on owner-required kinds (`Attribute`/`Document`/`Desk` only — Currency/System/BusinessLine are
  legitimately steward-less, so no false positives), `ORPHAN_LINEAGE` on any node with an
  unresolved `domain_id`. **V2** seeds one anomaly per new kind (ownerless document, orphan desk,
  legacy STALE fx_feed); **V1** is unchanged.
- **S17** (lineage-grounded context) records the FX chain, owning desk, and related document.
**Consequences:** The enriched graph answers S17 deterministically through the unchanged retrieval
contracts; incremental ≡ full re-proven; variance covers old + new types; existing retrieval tests
pass unmodified except the one NSE-chain *data* assertion, now branch-aware (the FX branch is by
design).

## P37 — WS3 tool-surface expansion + tool-level scope grants (partial reversal of P31)
**Date:** 2026-07-19
**Context:** WS3 promotes the Phase-3/WS1 enriched surfaces to namespaced gateway tools on both
transports, partially reversing **P31** (which froze the registry at 15 pending the per-domain
split). The per-domain MCP split itself stays Phase 5+.
**Decision:**
- **7 new tools** (registry 15 → 22, all within existing domains + the namespacing regex):
  `credit_risk.get_intraday`, `limits.get_limit_audit`, `marina.get_desk_rwa`, `marina.run_query`,
  `marina.get_fx_rates`, `work.list_documents`, `work.get_document`. Both transports serve the ONE
  shared registry via the shared execution core, so HTTP↔stdio parity holds by construction at the
  new count.
- **Path-param tools:** `ToolSpec` gains an optional `path_builder` (used by `work.get_document`
  for `/documents/{doc_id}`); the shared `execute_tool` builds the path from it. Query-param tools
  are unchanged.
- **Tool-level scope grants:** `AGENT_SCOPES` entries may now contain a specific tool name as well
  as domains, and `agent_can_call` allows a tool if its domain OR its exact name is in scope. This
  lets nse-stress and lms call `marina.get_fx_rates` (to explain FX) without the whole `marina`
  domain — capital-rwa/gsst-hvar keep the full `marina` domain; jira/release-notes keep `work`.
- **run_query bounds:** `marina.run_query` is read-only and whitelisted by the marina service
  (unknown metric/group/filter key → typed VALIDATION_ERROR); no free-form SQL passthrough.
- **Complete-data (P11):** every new list/rollup tool returns the complete relevant set (all
  snapshots, all audit entries, all desks, all documents, all comments); `run_query` returns
  grouped SUM rows over the full data. Specialist prompts name their new tools and when to reach
  for them; severity/classification stays code-computed; `calculate` stays the arithmetic path.
- **Money display (WS1×WS3):** nse-stress narrates non-USD figures as native + USD @ rate via the
  shared `format_fx_money` helper; a reusable `fx_rate_claims`/`document_claims`/`money_claim_text`
  live in `agents/_runtime/results.py` so specialists stay thin and never import each other.
**Consequences:** All six specialists gain grounded, provenance-carrying answers over the enriched
data on both transports; scoping is enforced (domain + tool level); the original 15 tools are
untouched in name and shape. P31 is partially reversed; the per-domain split remains Phase 5+.

## P38 — WS4 UI accessibility (axe-clean, keyboard-operable, brand preserved)
**Date:** 2026-07-19
**Context:** WS4 requires zero serious/critical axe violations across the app's states, full keyboard
operability, aria-live streaming, and focus management — without changing the brand look (root rule 12).
**Decision:**
- **Audit:** added `@axe-core/playwright` (dev-dependency) + `e2e/a11y.spec.ts` scanning six states
  (initial · grounded answer w/ provenance+badges · streaming in progress · model pane open · sidebar
  with multiple conversations · clarification/limitation). Audits run with **reduced-motion emulated**
  so axe measures stable colors (not mid-entrance-animation opacity blends) and exercises the
  reduced-motion path. WCAG 2 A/AA tags; assert zero serious/critical.
- **Contrast fix:** `--faint` bumped `#6c7681 → #97a1ad` so the message-role labels and disclaimer
  clear 4.5:1 on the surface backgrounds. Only in-palette grays changed — brand accents untouched.
- **Landmarks/roles:** header/main/nav/footer already present; the message list `<main>` is now a
  labeled **aria-live="polite"** log so streamed stages + answers are announced; the model pane is a
  **role="dialog" aria-modal** with a focus trap.
- **Focus management:** composer is focused on load and after New chat; opening the model pane moves
  focus to its close button and traps Tab within it; **Esc** closes it and focus returns to the Models
  trigger; a global `:focus-visible` ring (brand blue, no gradient) makes focus visible.
- **Reduced motion:** a `@media (prefers-reduced-motion: reduce)` block disables animations/
  transitions/smooth-scroll (JS auto-scroll also honors the media query).
- **Keyboard-only:** `e2e/keyboard.spec.ts` drives the full flow with no mouse — send an S1 question,
  open the model pane and set nse-stress to `gpt-5.4-mini`, create/switch/rename a conversation, New
  chat — asserting focus at each step.
**Consequences:** Zero serious/critical axe violations across all audited states; full keyboard
operability with visible focus and aria-live announcements; brand look preserved; all 12 prior
Playwright flows + the vitest component tests still pass; UI typecheck clean.

## P39 — Atlatica retrieval enrichment: LLM-callable knowledge tools in orchestrator synthesis
**Date:** 2026-07-20
**Context:** The Atlatica *Retrieval* service (8200) — the agent-facing knowledge-graph adapter (root
rule 2, D6) — was reaching answers only through three narrow deterministic orchestrator branches
(entity resolution F2, the S17 lineage-context reply, an FX lookup). Its `RetrievalClient` wrapped
only 3 of 5 endpoints (`concept_detail` and `variance` were unwrapped), and it was never exposed as
an LLM tool, so ordinary figure answers carried no definition / lineage / data-quality / anomaly
context and never credited Atlatica in provenance. (Note: the atlas-lineage `/metadata` endpoint is
already a façade over definitions + lineage + data-quality + entity-mappings, exposed to every agent
via `lineage.get_metadata` — that path was already fine; the gap was the graph/semantic knowledge
behind Retrieval.)
**Decision:**
- **Complete the client:** `RetrievalClient` gains `concept_detail(id)` → `/concepts/{id}` and
  `variance()` → `/variance`; graceful None-on-error contract unchanged.
- **LLM-callable knowledge tools (orchestrator-only):** new `agents/orchestrator/knowledge_tools.py`
  defines four synthetic tools (`atlatica_search_concepts`, `atlatica_get_concept`,
  `atlatica_get_lineage`, `atlatica_data_quality_anomalies`) + a None-safe `dispatch`, mirroring the
  `_RESOLVE_TOOL`/`_CALCULATOR_TOOL` pattern in `_runtime/loop.py`. Specialists stay narrow/data-only.
- **Enrichment synthesis:** the orchestrator's synthesis is a bounded tool-loop (`_run_enrichment_loop`)
  offering these tools **only when a RetrievalClient is present** — so with retrieval absent it is
  exactly the prior single completion (deterministic suites unchanged). Cross-domain `_synthesize`
  restates the grounded claim texts verbatim and may enrich; single-domain answers keep the
  specialist's richer narrative and are enriched in place (`_enrich_single`) — a **change to the
  single-domain fast path**, which previously returned the specialist result with no LLM step. The
  specialist's own narrative is the deterministic fallback, so a synthesis failure changes nothing.
- **Anomaly gating (per user intent):** `atlatica_data_quality_anomalies` is described so the model
  calls it **only** when the user explicitly asks about data quality / anomalies / completeness /
  freshness — not to decorate ordinary figure answers.
- **Provenance:** each consulted knowledge tool appends a compact context `Claim`
  (`source_system="atlatica"`, `tool="atlatica.search|concept|lineage|variance"`, `value=None`), so
  Atlatica visibly appears in the answer's provenance. Figures/severity stay code-derived upstream;
  Atlatica remains context, never data (root rule 5).
- **Docs/UI:** the System Architecture panel corrected — `/variance` moved off Atlas (8105; it lives
  on Retrieval, 8200), the real catalogue endpoints added, and the "only /metadata" wording replaced
  with an accurate description of the `/metadata` façade + the Retrieval enrichment path.
**Consequences:** ordinary answers can now weave in grounded definitions/lineage/data-quality (and,
on request, anomaly flags) with Atlatica credited in provenance; deterministic behaviour is preserved
whenever retrieval is absent (all prior orchestrator/streaming/evaluation suites stay green); new unit
+ integration tests cover the client, the tool dispatch, single/cross-domain enrichment, the anomaly
gating, and the retrieval-absent no-op.

## P40 — "LMS" → "LimMon" rebrand (code + display, data tokens kept) + chat UX: read-from-top scroll & Stop control
**Date:** 2026-07-20
**Context:** Post-Phase-4 product-owner requests: (1) rebrand the limit system (previously carrying
the legacy label "LMS" plus a second legacy acronym) to
**"LimMon"** across the repo; (2) the transcript auto-scrolled to the *bottom* of a finished answer,
forcing the user to scroll back up to read a long reply from the start; (3) no way to cancel an
in-flight response. The rebrand's depth was an explicit user choice among three options; they chose
**"code + display, keep data tokens."**
**Decision:**
- **Rename depth (user-selected):** renamed everything a user/reader sees AND every code symbol —
  display strings (`DISPLAY_NAME`, agent prompts, orchestrator labels, MCP tool descriptions, UI
  labels, all docs prose), directories (`services/lms`→`services/limmon`, `agents/lms`→
  `agents/limmon`), the FastAPI package (`lms_app`→`limmon_app`), the contracts module
  (`contracts/lms.py`→`contracts/limmon.py`), the seed generator (`gen_lms.py`/`generate_lms`→
  `gen_limmon.py`/`generate_limmon`), env vars (`LMS_*`→`LIMMON_*`), the **agent identity key**
  (`"lms"`→`"limmon"`: agent registry, orchestrator routes/`_ALL_AGENTS`/purpose map, gateway
  `AGENT_SCOPES`, API `_MODEL_AGENTS`, UI `MODEL_AGENTS`/`ModelPane`), and generator display strings
  baked into the knowledge graph (atlas domain owner "Limit Monitoring (LimMon)", work tickets/release
  notes) — seeds regenerated for those, **byte-identical/deterministic**.
- **Kept data-plane tokens (the scope boundary):** `source_system="lms"` (every tool declaration,
  service envelope, canonical `source_system_id`, and the orchestrator source→display **map key** that
  renders "LimMon"), the `LMS-…` entity-ID prefix, the `lms_utilized_usd` field + its F5 invariant,
  and the data-artifact filenames `data/seeds/_out/lms.json` / `<svc>/lms.sqlite`. No ID/source_system
  churn, no manifest re-pinning; the technical **provenance panel still shows the raw code `lms`**
  (a kept token, asserted by `e2e/chat.spec.ts`) alongside `marina`, `madrisk-credit`, etc. — users
  see "LimMon" everywhere else (labels, answers, architecture pane).
- **`limits.*` MCP namespace is unchanged** (it was already independent of the "LMS" token); ports,
  REST paths, and the parent read-only architecture docs are untouched.
- **Read-from-top scroll (`App.tsx`):** on answer completion, a flag (`scrollToAnswerRef`) makes the
  scroll effect align the **top** of the new assistant bubble into view (`scrollIntoView({block:
  "start"})`) instead of jumping to `scrollHeight`; during streaming/progress and conversation
  switches it still follows the bottom; the `localStorage` persistence and `prefers-reduced-motion`
  handling are preserved.
- **Stop control (`api.ts`, `App.tsx`, `styles.css`):** an `AbortController` is threaded through
  `sendChatStream`/`sendChat` (`fetch(..., {signal})`); on abort the stream **re-throws** the
  `AbortError` rather than silently restarting on the non-streaming endpoint. A **Stop** button is
  shown next to Send while `busy`; clicking it aborts, drops the pending placeholder (keeping the
  user's message so they can resend), and shows no error bubble. `.stop` is a solid red `#c0392b`
  (WCAG-AA ≥4.5:1 with white — the theme `--red` #e5484d failed axe at 3.9:1).
**Consequences:** no user-facing legacy limit-system label remains; an `lms` grep now returns only
the intentionally-kept internal data tokens/handles. Verified: **237 pytest + 28 vitest** green;
Playwright chat + phase3 + **a11y (zero serious/critical)** green plus a targeted browser check of
read-from-top scroll and clean Stop; seeds byte-identical; live smoke (gpt-5.4-nano) returns a
grounded **BREACH** for a LimMon limit question with `source_system: lms` provenance. **Known
over-reach at the time, since resolved:** the rename was applied by token, so a second legacy
acronym that named a production *governance framework* (listed in D5 alongside MadAuth JWT, Quill,
and MRM/NAC) was also rewritten to "LimMon" — which wrongly implied limit monitoring was an
unimplemented governance concept. Resolved in **P44**.

## Post-Phase-4 implementation decisions

## P41 — Month-end reporting snapshots so trends and date comparisons are answerable

**Date:** 2026-07-25
**Context:** The product owner asked for data "as of three different dates" so users can ask how a
figure moved over time. Auditing the seeds showed the platform was only *partly* time-aware:
madrisk exposures/products carried 90 daily dates and marina carried 6 quarters + 95 daily FX
dates, but **LimMon limits (182 rows), stress results (312 rows) and madrisk intraday were each a
single anchor-date snapshot** — so the two most natural "how did this change?" questions (limit
utilization, stress uplift) had no history at all. Worse, where daily history *did* exist it was
i.i.d. noise around a fixed level (`anchor_util + uniform(-0.06, +0.04)` per day), so a trend
question would have produced jitter narrated as signal.
**Decision:**
- **Snapshot dates (user-selected):** the three **month-ends** `2026-04-30`, `2026-05-31`,
  `2026-06-30`, plus the existing anchor `2026-07-01` retained as "current" — four as-of dates in
  every previously single-date domain. The anchor is kept because dropping it would break the
  cross-system reconciliation invariant (LimMon entity `utilized_usd` == madrisk NSE at the anchor)
  and invalidate ~46 existing test literals. Defined once in
  `platform/chennai_platform/shared/calendar.py` (`SNAPSHOT_DATES`), imported by
  `data/canonical/build.py`, published as `calendar.snapshot_dates` in the registry and as
  `snapshot_dates` at the top level of the expectations manifest so tests read them, never literals.
- **No new tools (user-selected):** trend answers use repeated dated calls to the existing tools —
  the pattern S16 already proved. Zero contract, gateway or transport change; tool count stays 22 on
  both transports. The mitigation is prompt-side: `run_agent` appends a REPORTING DATES line
  (`snapshot_dates_sentence()`) to every specialist's system prompt, because otherwise the model has
  no way to know a dated tool can be asked for anything but "latest" (the same gap that motivated P20).
- **Behaviour archetypes, not one drift model (user request: "natural variances across
  counterparties"):** each counterparty is assigned one of seven shapes — `STABLE`, `CLIMB`,
  `DETERIORATE`, `IMPROVE`, `VOLATILE`, `SPIKE_RECOVER`, `STEP` (`data/seeds/common.py`) — pinned for
  the scenario-critical names and drawn from a weighted pool otherwise. Targets land **exactly** on
  the snapshot dates (so month-over-month arithmetic and cross-system reconciliation are clean);
  intermediate days interpolate with archetype-scaled noise. The resulting book is 12 rising, 10
  falling, 14 flat. Archetypes are drawn *after* `limit`/`anchor_util` so the anchor distribution
  (`_WARNING_TARGETS`, `_MID_IDS`) and S1/S16 are unchanged in character.
- **Per-day RNG sub-streams** (`f"{RANDOM_SEED}:{cid}:{d}"`) replace the sequential per-counterparty
  stream, so changing the date set no longer shifts every downstream money draw.
- **Two runtime defects fixed** — found by the new tests, and blocking regardless of the data:
  `ToolFirstGuard` keyed successes by tool name alone, so calling one tool once per date kept **only
  the last date** (now retains every call; `get()` still returns the latest, new `get_all()` returns
  all, `all_successes()` maps repeats to a list so the LLM sees every date).
  `build_standard_result` likewise built claims from the latest call only (now builds one round per
  call, warnings from the final round, and stamps `[as of <date>]` into claim text when a tool spans
  several dates). `_severity_from_claims` took the max across all dates, so an April breach kept a
  red badge forever — now scoped to the latest date present.
- **New scenarios S18/S19/S20**: NSE utilization trend (78.0 → 81.0 → 85.0 → 87.0, crossing into the
  warning band), limit-breach *emergence* (NONE → WARNING → BREACH → BREACH on the S2 hard-breach
  product), and stressed-exposure trend (base moves, uplift constant at ~48%). Generation fails if
  any of their invariants break (`_check_trend`, plus the cross-system checks now run at **every**
  snapshot date rather than only the anchor).
**Consequences:** LimMon 182→728 rows, stress 312→1,248, intraday 144→576; madrisk exposures
unchanged at 3,240. Seed regeneration stays byte-identical (P32). Seeded figures changed on every
date — absorbed because tests assert against the manifest, and the anchor date itself did not move.
Verified: **256 pytest** (was 237: +9 multi-date contract, +3 trend integration, +6 trend runtime,
+1 manifest snapshot_dates) and **28 vitest** green.

## P42 — Marina reports the queried period's own as-of date, and resolves periods backwards

**Date:** 2026-07-25
**Context:** Two marina defects made historical answers untrustworthy, which only mattered once
trend questions became possible (P41). `main.py:_anchor(conn)` returned `meta['anchor']` for
`/hvar`, `/gsst`, `/rwa`, `/rwa/desks`, `/query` and `/capital-ratios` regardless of the period
queried, so a 2026-Q1 answer carried provenance claiming it was as-of the anchor. Separately
`db.resolve_period` did an exact-match existence check and fell back to *latest*, so an unknown
historical period silently returned **newer** data — the opposite of decision P20's
latest-on-or-before rule that madrisk/limmon/stress all follow.
**Decision:** added `db.period_end_date()` (`YYYY-Qn` → the date the quarter closes) and a
`_as_of(conn, period)` helper; every period-scoped envelope now reports the resolved period's end
date, falling back to the anchor only when there is no period. `/query` and the full
`/capital-ratios` series report the latest period present in the result. `resolve_period` now
selects `MAX(period) WHERE period <= requested`, matching P20.
**Consequences:** blast radius was small — the contract suites' `_envelope_ok` helper asserts
envelope *shape*, not the date value, and the one chat-level date assertion is on a madrisk claim.
Covered by `tests/contract/test_multi_date.py` (`test_marina_envelope_reports_the_queried_period_not_the_anchor`,
`test_marina_period_resolution_is_latest_on_or_before`).

## P43 — Narration must know the entity resolution and see every fetched row

**Date:** 2026-07-25
**Context:** Found by the first *live* trend turns (P41's deterministic tests passed throughout —
these were narration-layer faults the doubles could not catch). Two separate failures, both of which
made a correctly-grounded trend answer read as a refusal:
1. Asked "how has **Goldman Sachs** utilization changed…", the agent fetched all four dates for
   `GS_001_NYC` correctly, then replied *"the dataset does not contain any rows for Goldman Sachs…
   what I do have is Golden State Securities (demo)"* and asked the user to confirm the mapping.
   `_narrate` only ever received the grounded rows — never the alias→entity resolution the tool loop
   had already performed — so the business name in the question and the fictional display name in the
   rows looked like different entities (decision D10 makes this collision the norm, not an edge case).
2. With that fixed, the answer became *"the grounded `rows` data is empty in the calculation
   environment"*. `_extract_rows` only walked `dict` values containing an `items` list, so it missed
   **both** shapes a trend turn produces: a *list* of responses (one per date) and the **flat
   single-record** response of `credit_risk.get_nse`, which has no `items` at all. The latter is
   long-standing — `rows` was empty for *every* single-record answer; it went unnoticed because a
   one-record answer can be read straight from the JSON without the calculator.
**Decision:**
- `run_agent` accumulates `resolutions` (alias → `{counterparty_id, display_name}`) as
  `resolve_counterparty` runs, and passes them to `_narrate`, which prepends an ENTITY RESOLUTION
  line: *"'Goldman Sachs' IS GS_001_NYC (Golden State Securities (demo))… never say the entity is
  missing, never ask the user to confirm the mapping."*
- `_extract_rows` now handles three shapes: a primary row collection (`items`/`snapshots`/`rows`,
  each row stamped with the response's `as_of_date` so dates stay distinguishable), a flat record
  (the record *is* the row), and a list of responses (flattened). `products` is deliberately **not**
  a collection key — it is a breakdown nested inside a record, so the record is the row we want; an
  empty list also falls through to the record rather than yielding nothing.
**Consequences:** the same question now returns a per-date table with exact figures, `calculate`-
derived percentage-point deltas, direction, and the OK→WARNING transition. `rows` is now non-empty
for single-record answers too, so aggregate questions over them can be computed exactly rather than
mentally. Verified: **259 pytest** green (+3 `_extract_rows` shape tests); live gate 6/6 on
`gpt-5.4-nano`; live S18 (NSE trend) and S19 (breach emergence) answers both correct across four dates.

## P44 — D5 covers auth/governance only; LimMon is implemented. Legacy acronym removed repo-wide

**Date:** 2026-07-25
**Context:** Two related problems, both documentation-side, surfaced by a full doc-vs-code audit.
1. **A semantic contradiction.** P40's rename was applied by token, so a legacy acronym that named a
   production *governance framework* — listed in **D5** next to MadAuth JWT, Quill, and MRM/NAC — was
   rewritten to "LimMon" along with the limit system. Four lines (the D5 heading, root §9's D5 row,
   and two lines in `docs/governance/CLAUDE.md`) therefore asserted that **limit monitoring is an
   unimplemented production governance concept**, while LimMon is in fact a running service on 8103
   with three gateway tools and its own specialist agent. This contradicted the root index and D5 —
   the two documents a fresh session treats as most authoritative.
2. **Residual legacy token.** The acronym still appeared in the historical P40 record and the
   implementation-status report. Product-owner instruction: the token must not appear anywhere in the
   repo, and the docs must state the real status of limit monitoring.
**Decision:**
- **D5's scope is narrowed to auth/governance only** — MadAuth JWT (authentication), Quill
  (document/integration layer), MRM/NAC (model-risk governance). The legacy acronym is **removed, not
  restored**: reverting it would have reintroduced a token the owner does not want in the repo, so the
  governance concept is now referred to descriptively where it must be referenced at all.
- **LimMon's implemented status is stated explicitly** in all four places, and the root §9 D5 row plus
  `docs/governance/CLAUDE.md` now carry a "limit monitoring is NOT in this set" carve-out. The
  `enterprise-concepts-map.md` deliverable spec is instructed **not** to list limit monitoring as out
  of scope.
- **P40's grep gate is amended:** the gate is `lms` (data tokens only, intentionally kept) — the second
  legacy acronym is now absent from `ChennAI/` entirely, so it needs no carve-out. P40's own text
  records the over-reach and points here.
- **Historical records are corrected, not rewritten:** P40 and the implementation-status entry keep
  their dates, counts, and findings; only the legacy token is replaced with a neutral description and
  the "flagged for the owner" item is closed as resolved. The upstream read-only source documents
  (outside `ChennAI/`) keep their original terminology by design (root §2, §10) — the same intentional
  mismatch P30 already records.
**Consequences:** the token returns **zero** word-boundary hits inside `ChennAI/` (`grep -rnw`; note a
plain substring search still matches unrelated identifiers that happen to contain those four letters,
such as the plural of "domain" — so the gate is a word-boundary grep). D5 no longer contradicts the
implemented system; a reader of root §9 or D5
now learns that LimMon is live and where it lives. Documentation-only — **no code, tests, seeds, IDs,
`source_system` tokens, tool names, or display strings changed**. Verified: **259 pytest** green,
zero broken internal doc links.

## P45 — Parallel async specialist fan-out, per-specialist timeout + isolation, start/finish progress events

**Date:** 2026-07-26
**Context:** The orchestrator ran its specialists in a **sequential `for` loop**
(`agents/orchestrator/orchestrator.py`, whose own comment read *"Sequential — each is
independent"*). Every component spec claimed otherwise: root `CLAUDE.md` §5 rule 6 and
`docs/phase-2-handoff.md` promised "safe parallel lookups"; `agents/orchestrator/CLAUDE.md`
promised "run independent tasks in parallel **with per-task timeouts**", "parallel fan-out **via
asyncio**", and "integration tests for … parallelism"; `agents/CLAUDE.md` stated "orchestrator
handles cross-agent parallelism". None of it was implemented, no ADR recorded the deviation, and
no parallelism test existed. Cost: each specialist makes up to ~12 sequential model round-trips
(5 tool-loop + 6 narration + a flush), and routing selects up to 3 specialists via the LLM router
(up to 6 via deterministic keywords), so a cross-domain turn serialised work that is almost
entirely network wait. Three gaps travelled with it: **no per-specialist timeout**, **no failure
isolation** (any specialist raising propagated to the API's blanket handler and discarded every
other specialist's completed work), and **no concurrency cap**.

**Decision:**
- **Full asyncio conversion, not a thread pool.** The whole I/O chain became coroutines: the
  gateway clients (`httpx.AsyncClient`), the retrieval client, `knowledge_tools.dispatch`, the
  shared runtime loop (`run_agent`/`_narrate`/`_execute_tool_call`), all six specialist
  `answer()` functions, every LLM-calling orchestrator helper, and the API's `_handle_chat`/
  endpoints. Threads were rejected because the stdio MCP client is **natively async underneath**
  and was only sync because of a `ThreadPoolExecutor(max_workers=1)` + nested `asyncio.run`
  bridge — async **deletes** that bridge outright and makes stdio timeouts genuinely cancellable
  (a nested `asyncio.run` on a worker thread cannot be interrupted). It also stops `async def
  chat` blocking the FastAPI event loop for a whole turn, which previously limited the API to one
  in-flight chat at a time.
- **`get_async_llm_client()`** added beside `get_llm_client()` in `platform/chennai_platform/
  shared/llm.py`. This **extends** rather than breaks the single-factory rule (`agents/CLAUDE.md`
  rule 7): config is still read in exactly one place, no endpoint or key is hard-coded. The sync
  factory stays for `knowledge/atlatica/ingestion/ingest.py`, a batch CLI with no event loop.
- **`LLM_TIMEOUT_SECONDS` (default 60) is set on both clients.** Found during live verification:
  the OpenAI SDK's own default is **600 s per request** with retries, so one stalled provider call
  could outlast any sane specialist budget. It did exactly that once — a live S18 turn hung ~15.5
  min. That run also exposed a subtlety worth recording: `asyncio.wait_for` raises `TimeoutError`
  only after the inner coroutine *finishes cancelling*, so a 600 s deadline surfaced at 934 s.
  A late `TimeoutError` therefore means slow cancellation, **not** a blocked event loop — the
  initial diagnosis here was wrong, and re-measuring (plain asyncio, uvloop, and under uvicorn,
  all 16–22 s) is what corrected it. With a 60 s per-call bound the specialist timeout is now the
  effective ceiling and a stuck provider degrades to an honest `PARTIAL`.
- **Fan-out via `asyncio.gather(..., return_exceptions=True)`**, which returns results in **input
  order** regardless of completion order. That is load-bearing, not incidental:
  `_sectioned_narrative` zips `agents` with `results` positionally, `_merge` flattens claims in
  results order, and the API reads `claims[0].as_of_date`. A dedicated test pins it.
- **Bounds:** `SPECIALIST_TIMEOUT_SECONDS` (default **90**) and `MAX_CONCURRENT_SPECIALISTS`
  (default **4**), both env-overridable. 90 s covers a legitimate ~12-round-trip specialist while
  staying below the Playwright and live-smoke client timeouts, so a hung provider surfaces as an
  honest partial answer rather than a client-side hang. 4 exceeds the LLM router's own cap of 3
  while bounding provider concurrency when deterministic keyword routing matches more agents.
  The `Semaphore` is constructed **inside** `run_orchestrator` — a module-level one would latch
  onto whichever event loop touched it first, which breaks across the suite's many loops.
- **Failure isolation → honest `PARTIAL`.** A specialist that times out or raises becomes an
  `AgentResult(status=FAILED, claims=[], limitations=[...])` via `_failed_specialist`. Zero claims
  means zero fabricated provenance, so root rules 3 and 4 hold **structurally**, not by prompt.
  Only the exception *type* is user-visible; detail stays in the logs (root §6). `_merge` now
  returns `PARTIAL` when some specialists produced claims and others failed, `FAILED` only when
  nothing grounded. No new contract types — `AgentStatus.PARTIAL/FAILED` already existed.
- **`_result_to_chat` changed in the same step, deliberately.** It branched on
  `status == AgentStatus.OK`, so introducing `PARTIAL` without touching it would have *silently
  discarded the grounded answer* and shown only the limitation text. It now accepts `OK` **and**
  `PARTIAL`, and appends `DataQuality.PARTIAL` to the quality set so the wire response says
  PARTIAL (`_worst_quality` keeps `STALE` winning).
- **`CancelledError` is re-raised.** `gather(return_exceptions=True)` captures a *child's*
  `CancelledError` into the results list; without an explicit re-raise, a user pressing Stop would
  render as every specialist "failing". The SSE endpoint now also **cancels the orchestrator on
  client disconnect** — the previous `threading.Thread(daemon=True)` could not be cancelled, so a
  Stop left the whole fan-out running server-side.
- **Progress events:** `agent_running` is replaced by **`agent_started` / `agent_finished`**, and
  `ChatProgressEvent` gains an optional `status` (the specialist's outcome). The ordering promise
  in P28 is deliberately weakened: `classifying` first, `final` last, every `agent_finished(X)`
  after its `agent_started(X)`, `synthesizing` after all finishes — but the pairs **interleave
  arbitrarily**. `ProgressCallback` is now 3-arity. `agent_started` fires **inside** the semaphore
  so the UI reports what is running, not what is queued.
- **`load_agent_module` is cached** (`agents/load.py`) with a `preload_all()` warm-up. This is a
  correctness prerequisite, not an optimisation: it previously ran `exec_module` on *every* call,
  which under `gather` means concurrent module execution racing on import side effects.
- **Tests use `anyio`, not `pytest-asyncio`.** `anyio` was already an installed dependency with
  its pytest plugin registered, so no new test dependency, no `pytest.ini`, and `make test` is
  unchanged. `tests/conftest.py` (the repo's first) pins the backend to asyncio.

**Deliberately deferred, with reasons:**
- **HTTP client pooling** (a fresh `httpx.AsyncClient` per call). A cached client binds to one
  event loop while `_STATE` is a process global and the suite creates many loops — a real
  cross-loop `RuntimeError`. The payoff is also tiny: a local TCP connect is ~0.1 ms against
  multi-second model round-trips.
- **Persistent stdio MCP sessions** (a gateway subprocess still spawns per call). A long-lived
  session must live inside one task and cancel scope, which conflicts directly with per-specialist
  `asyncio.wait_for` cancellation. Peak concurrent subprocesses is bounded by the semaphore (4),
  since each specialist's own tool calls stay serial.
  *(Superseded by **P47**: a session-owner task holds the scope so cancellation lands on the
  borrower, not the owner. The hazard was real; the conflict was avoidable.)*
- **Intra-specialist tool-call parallelism.** `results.py` builds P41 trend claims by *index*
  across `guard.get_all(tool)` lists, so `record_success` ordering is load-bearing. The
  `for tc in tool_calls` loop stays serial.
- **Async memory store.** `memory/store.py` uses `libsql_client.create_client_sync`; the calls are
  local file I/O and memory is explicitly "enhancement, not correctness".

**Consequences:** a cross-domain turn now costs roughly the slowest specialist instead of the sum.
The build was staged so the risky part was provable: step 3 converted the entire I/O chain to
async **while keeping the loop sequential**, so all 259 pre-existing tests — including the exact
progress-event ordering assertion — had to pass unchanged before any semantics moved. Verified:
**267 pytest** green (259 existing + 8 new in `tests/integration/test_orchestrator_parallel.py`),
also green under `-W error::RuntimeWarning` (the un-awaited-coroutine gate) and
`PYTHONASYNCIODEBUG=1`; **41 vitest** green (+14 for the new `src/progress.ts`); the new
concurrency test was falsified by forcing `MAX_CONCURRENT_SPECIALISTS=1`, which fails it with
"expected 3 concurrent specialists, saw 1". Two assertions in `test_streaming_routing.py` were
rewritten from exact event sequences to lifecycle invariants, since asserting a fixed interleaving
of parallel work would assert a scheduling accident.

**Live verification (2026-07-26, model `gpt-5.4-nano`, `GATEWAY_TRANSPORT=stdio`):**
- `scripts/live_smoke.py` — **6/6 turns passed** (S1, S15, S16, S17, S18, F2 ambiguity).
- **Parallelism proven on the wire**, not merely by wall clock. A cross-domain SSE turn emitted
  `agent_started(nse-stress)` → `agent_started(limmon)` → `agent_finished(limmon)` →
  `agent_finished(nse-stress)`: both specialists in flight before either finished, and completion
  order inverted relative to start order while the merged result order stayed routed order.
- **Partial degradation proven against a genuinely dead dependency** — the `lms` simulator was
  killed mid-session. The cross-domain turn returned **HTTP 200, `data_quality=PARTIAL`**, kept the
  grounded madrisk-credit NSE figures, and named the failure precisely
  (`limits.get_status` / LimMon / `UPSTREAM_UNAVAILABLE`). No LimMon figure was invented; the one
  limit value shown was `credit_risk.get_nse`'s own, attributed to MadRisk Credit.
- **28 Playwright** end-to-end specs green; **267 pytest** re-run green after the timeout change.
- Logs across all nine services: no unhandled exceptions (every `ERROR`/`NOT_FOUND` match is an
  `INFO … handled error` from deliberate negative-path traffic) and no secret-shaped tokens.

## P46 — A limit hierarchy's status is code-computed as the worst level, and code-computed findings reach the narrator

**Date:** 2026-07-26

**Context:** Asked "for DB_002_FRA, what is the NSE utilization and the limit breach status?", the
cross-domain answer's prose read *"Limit breach status: NONE (no breach)"* while the code-computed
`severity` field on the same response was correctly `BREACH`. Both statements were traceable to real
data: per the seed manifest, `S2.expected.entity_unbreached.breach_status = NONE` and
`S2.expected.hard_breach.breach_status = BREACH` (`PRD-FXD`, $0.91B utilized vs a $0.88B HARD limit).
The narrator had answered from the ENTITY row of a hierarchy whose PRODUCT sub-limit was in hard
breach. The Playwright S2 and cross-domain specs stayed green because the badge they assert is derived
from claim values, so the contradiction lived only in the prose — the part a user actually reads.

**Root cause (two defects, one principle).** Root rule 11 requires classifications be computed in code
from values, never left to prose. "Is this counterparty in breach?" is a classification, and for the
limit hierarchy nothing in code ever computed it:

1. `agents/limmon/agent.py` emitted one claim per hierarchy row and nothing else, so the claim set was
   a **flat list with no rollup**. Which row represents "the" status was genuinely undetermined in the
   facts; the narrator picked one. This is unlike NSE utilization, where the WARNING/BREACH threshold
   *is* code-computed — the rule was honoured there and silently skipped here.
2. Specialists compute material findings into `warnings` (the HARD BREACH row was correctly there all
   along), but **neither prose writer was given them**: `_narrate` in `agents/_runtime/loop.py`
   received only the raw rows, and `_synthesize` in the orchestrator received only `r.claims`. So a
   classification the code had already made could not constrain the sentence describing it.

**Decision:**
- `hierarchy_status_rollup()` in `agents/_runtime/results.py` computes the worst stored status across a
  hierarchy (`NONE < WARNING < BREACH < CRITICAL`) and returns the row carrying it. The ranking lives
  in code, not in a prompt.
- LimMon emits that rollup as its **leading claim**, naming the worst status, its HARD/SOFT type, and
  the level that carries it — and, when a clean ENTITY row sits above a breached sub-limit, saying
  explicitly that the entity level does not clear it. It carries `value=None`/`unit=None`, so the
  API's `_severity_from_claims` (which reads `%` claim values) is provably unaffected.
- `material_findings_directive()` renders code-computed warnings as a binding block, and is now passed
  into **both** prose paths — specialist narration and cross-domain synthesis. It returns `""` when
  there are no findings, so the common case is byte-identical.

**Why not just strengthen the prompt:** that would leave the classification itself undetermined in the
facts. The rollup makes the correct answer a grounded, provenance-carrying claim that flows to
synthesis and the UI provenance list; the directive then prevents prose from contradicting it. Both
halves are needed — the first supplies the fact, the second stops it being dropped.

**Verification:** `tests/integration/test_limit_hierarchy_rollup.py` (13 hermetic tests): the rollup is
order-independent and ranks CRITICAL above BREACH; LimMon leads with it and names the breached level;
the rollup claim moves no badge; a clean hierarchy produces no breach claim and no warning; and each
prose path is asserted to actually receive the findings, with the no-findings prompt unchanged.
**283 pytest** green with the stack up (was 270), **41 vitest**, **28 Playwright**, `gen --check`
clean. Live re-run of the original question now leads with *"Overall limit status: HARD BREACH … at FX
Derivatives sub-limit [PRODUCT] (103.1% of limit)"*, matching the badge and the manifest; the
soft-breach counterparty (`JPM_004_NYC`) is reported as SOFT and still surfaced; a clean counterparty
(`BARC_003_LON`) reports NONE with no warning and `severity=OK`.

---

## P47 — Persistent per-agent stdio MCP sessions, with the correlation ID moved into MCP `_meta`; lossless tool schemas

**Context:** An assessment of migrating the agent layer onto the OpenAI Agents SDK concluded **do not
migrate** — handoffs are incompatible with per-claim provenance (rule 4), code-side merging (P14/P23)
and the per-specialist isolation semantics of P45; its `output_type` would let the LLM author its own
provenance; parallelism is already solved here and its Sessions are superseded by P12/P16; and the
SDK's own top-level `agents` package collides with this repo's. **That rejection is recorded here** —
this entry is its authoritative record (it was previously also summarized in the root `CLAUDE.md`
Phase 5+ backlog, which no longer carries rejected options). It did, however, surface two defects that
stand on their own merits, which this decision implements.

**Defect 1 — a process spawn per tool call.** `StdioGatewayToolClient._with_session` was invoked from
inside *both* `list_tools` and `invoke`, so every call paid a `python -m gateway_app.stdio_server`
spawn, a full interpreter start with `chennai_platform` + registry imports, and an MCP `initialize`
handshake. `scripts/dev_up.sh` sets `GATEWAY_TRANSPORT=stdio`, so this was the running stack's path: a
single specialist turn cost six spawns. P45 deferred the fix on the grounds that "a long-lived session
must live inside one task and cancel scope, which conflicts with per-specialist `asyncio.wait_for`
cancellation" — correct about the hazard, but the conflict is avoidable (see below).

**Defect 2 — tool schemas flattened on the way to the model.** `_simplify_schema` rebuilt each
property from an allowlist of `type` + `description`, discarding every validation constraint. The
model therefore never saw that `credit_risk.list_counterparties.limit` is bounded 1–200, so it could
ask for 5000 and burn a turn on a `VALIDATION_ERROR` it had no way to foresee.

**Decision:**

- **One persistent MCP session per agent identity**, keyed on `GATEWAY_AGENT` — which is fixed per
  server process by design, making it the natural pool key. Discovery is cached per session; the
  registry is static and already treated as a build-time constant by `scripts/gen_artifacts.py`.
- **The cancel-scope conflict is resolved with a session-owner task, not shared context managers.**
  anyio requires the task that enters a cancel scope to exit it, and request handlers and a shutdown
  hook are always different tasks. So one owner task enters `stdio_client`/`ClientSession`, publishes
  the live session on a future, and parks on a stop event; callers only ever *borrow* the session, and
  `asyncio.wait_for` cancellation lands on the borrower, never on the scope owner. Waiters shield the
  shared future so one caller's timeout cannot cancel it out from under another.
- **The correlation ID moves from the spawn environment into the MCP request's `_meta`.** This is not
  optional: `GATEWAY_CORRELATION_ID` was read from the *server process* env, so a reused process would
  stamp every later audit record and response envelope with the **first** turn's ID, silently breaking
  the end-to-end trace that `platform/CLAUDE.md` makes an acceptance requirement. `_meta.correlationId`
  is the stdio analogue of HTTP's `X-Correlation-ID` header, so this **improves** transport parity
  rather than forking it; the env var remains as the fallback for a single-turn process.
- **Sessions are loop-scoped and self-healing.** The pool resets when the running event loop changes
  (a module-level client under a per-test loop is the common case), and a transport failure drops the
  entry so the next call respawns instead of the client staying broken for the process lifetime.
- **The API owns the lifetime.** `create_app()` gains a `lifespan` that warms `_ensure_ready()` and
  `preload_all()` (previously imported and never called) and awaits `gateway.aclose()` on shutdown.
  `GatewayToolClient` gains a no-op `aclose()` so both transports shut down identically.
- **`_simplify_schema` copies and normalises instead of rebuilding.** It preserves constraints, enums,
  `items` and nested `properties`, drops only `title`/`default`, and merges a nullable `anyOf`
  branch's sibling keys up — which is where `minimum`/`maximum` actually live. Verified purely
  additive: across all 22 tools the only difference from the previous output is the recovered bounds
  on `limit`/`offset` for `credit_risk.list_counterparties` and `stress.list_scenarios`, with zero
  type or description changes.

**Scope honesty.** Defect 2's practical payoff is small: no registered tool uses enums, arrays or
nested objects today, so the recursion added is future-proofing against a bug class that was invisible
precisely because nothing exercised it. The measurable win is entirely Defect 1's.

**Not changed:** `ToolInvocation`, both client method signatures, and the whole error mapping
(`UPSTREAM_UNAVAILABLE` on transport failure, the `"validation error"` text-sniff → `VALIDATION_ERROR`,
non-`data` body → `MALFORMED_UPSTREAM`) — so `agents/_runtime/loop.py` is untouched. Intra-specialist
tool calls stay serial (P45: `results.py` builds trend claims by index, so ordering is load-bearing).

**Verification:** **285 pytest** green with the stack up (283 baseline + 2 new), also under
`-W error::RuntimeWarning` with `PYTHONASYNCIODEBUG=1`; **41 vitest**; `tsc -b --noEmit` clean;
**28 Playwright**; `gen --check` clean; live smoke **6/6** on `gpt-5.4-nano`.

Measured on the running stack:
- 7 tool calls for one agent → **1** server process (was 7); a second agent adds exactly one more.
- The full Playwright suite: **23 tool calls served by 4 sessions across 16 distinct correlation IDs**
  — under the old env-based scheme those 23 calls would have carried only 4 IDs.
- 6 sequential tool calls: **3158 ms → 55 ms** (~0.52 s of spawn overhead removed per call).
- Zero orphaned `gateway_app.stdio_server` processes after the suite and after `aclose()`.

Two regression tests in `tests/contract/test_mcp_stdio.py` pin the behaviour:
`test_stdio_session_is_reused_across_calls` and
`test_stdio_correlation_id_is_per_call_not_per_session`. The latter was self-falsified — with the
per-call `_meta` removed, the observed envelope IDs are unrelated server-generated UUIDs and the test
fails as intended.

## P48 — A client-side demo sign-in gate; root rule 10 narrowed, not repealed
**Date:** 2026-08-03
**Context:** The product owner asked for a login screen as the landing page, with username and
password both `test`. Root rule 10 said flatly "**No app authentication** in the local POC",
`interfaces/CLAUDE.md` said "No auth, no user sessions", `memory/CLAUDE.md` said "no auth", and
`docs/CLAUDE.md` listed authentication as production-only context (D5). Authn also sits in the Phase 5+
backlog. So the request could not be implemented without amending binding rules — the thing rule 10
exists to prevent, however, is a *pretend security control* and the per-user machinery that follows it,
not a landing page.

**Decision:** Narrow rule 10 rather than repeal it. It now spells out what is still forbidden — no
identity provider, no server-side session, no token or cookie, no per-user data partition, an
unauthenticated API — and admits exactly one thing: a **cosmetic, client-side demo sign-in gate** on
the chat UI.

- `interfaces/analyst-ui/src/session.ts` holds `SESSION_KEY`, `isAuthenticated()`, `signIn()`,
  `signOut()`. Credentials are compared in the browser against two module constants. Nothing is sent
  to the API; no endpoint is gated; no data is partitioned.
- The flag lives in **`sessionStorage`**, not `localStorage`: a reload stays signed in, a new tab shows
  the gate again. This was a deliberate product choice — with `localStorage` the landing page becomes
  invisible after the first visit, which defeats its only purpose.
- `src/Root.tsx` is the gate and renders either `LoginScreen` or `App`.
- **Theme ownership moves from `App` to `Root`.** `data-theme` was applied by an effect inside `App`
  (`App.tsx:99-106`); behind a gate `App` is not mounted, so the landing page would have carried no
  `data-theme` at all — wrong colours for a light-theme user, and no way to run the light-theme axe
  scan. The `<html data-theme>` write, the `chennai.theme` key and the `ThemeToggle` render site are
  otherwise untouched, so the existing theme-persistence spec keeps passing.
- **The screen itself is bare, by product decision.** It was built first showing the demo credentials
  and an explanatory "this runs in your browser, guards nothing, and is not authentication" note, on
  the reasoning that a silent login implies security it lacks. The product owner removed both. That
  is a legitimate call: this is a local POC over wholly fictional data, the gate collects nothing
  sensitive, and the page never *claims* to protect anything — the honesty burden is met by
  `README.md`, `interfaces/CLAUDE.md` requirement 12, and this entry, which are the places a reader
  or operator actually looks. What remains on screen is the brand mark, the two fields, the submit
  button, and the fictional-demo disclaimer (binding via UI requirement 10). A vitest and a Playwright
  assertion each pin that the credentials and the note stay off the page and that no field is
  pre-filled, so neither can drift back in unnoticed.
- `signOut()` deliberately does **not** clear conversations or theme. There is no per-user partition,
  so pretending sign-out is a data boundary would be the exact misrepresentation this decision avoids.

**Consequences:** All 28 pre-existing Playwright specs navigate to `/` and immediately touch the chat,
so every one of them would have failed. Rather than edit 28 tests, `e2e/fixtures.ts` overrides
Playwright's built-in **`page`** fixture with an `addInitScript` seeding the session flag — chosen over
an auto-fixture or `storageState` because it applies before any `goto`, survives `page.reload()`
(three specs rely on that), and needs no per-test opt-in. Six specs change by exactly one import line.
`e2e/login.spec.ts` imports the **base** `test` so the real gate is exercised, including per-tab
session semantics via `context.newPage()` and axe in both themes. The gate provides **zero** security
and must never be cited as a control; real authn/authz remains Phase 5+.

## P49 — Conversation delete: in-row confirm in the sidebar, plus a server-side memory purge
**Date:** 2026-08-03
**Context:** The sidebar supported select / rename / new but not delete. Conversations live only in
browser `localStorage`, while each one also accumulates a per-conversation graph in the chat-memory
libSQL store keyed by `conversation_id` (P12/P16). A UI-only delete would therefore have left every
deleted conversation's turns, linked entities and extracted facts in `chat_memory.db` forever, since
ids are random UUIDs and are never reused.

**Decision:** Delete on both sides.
- `ConversationMemory.delete_conversation(conversation_id) -> int` — counts, then deletes **edges
  before nodes**. There are no foreign keys, so this ordering is what guarantees an interrupted delete
  cannot leave edges pointing at removed nodes. Idempotent: an unknown id returns 0, never raises.
  The existing `idx_nodes_conv` / `idx_edges_conv` indexes already cover both statements, so no schema
  change was needed.
- `DELETE /api/v1/conversations/{conversation_id}` returning the new `ConversationDeleteResponse`.
  A store failure logs the exception **type** and returns `deleted=false` at **200**, following
  "a memory failure must never block" — the UI has already deleted locally, so a 500 would be noise it
  cannot act on. Only a malformed id is `VALIDATION_ERROR`; because a `str` path param never trips
  FastAPI's `RequestValidationError`, that envelope is produced explicitly via a shared
  `_error_response()` helper that `_agent_models_error_response` now also delegates to.
- The delete runs **inline, not via `asyncio.to_thread`**. `add_turn` and `context` are already
  blocking sync calls inside `async def`, so inline is consistent and adds no new risk, whereas
  threading one call site alone would introduce a new concurrency shape against a single shared,
  thread-backed sync libSQL client. Moving *all* memory calls off the loop is the real fix and is
  recorded in the root §9 backlog.
- UI: `deleteConversation()` in `api.ts` is **fire-and-forget and cannot throw** — it deliberately does
  not use `raiseTransportError`, because an unhandled rejection would print to the console and break
  the "zero console errors" assertion in five specs. `Sidebar` gets a two-step **in-row confirm**
  (never `window.confirm`, which is unpolished and awkward for the axe and Playwright suites), with
  **focus placed on Cancel** — a destructive action is never the focus default, and the focus move is
  itself the announcement. Escape cancels.
- `App.deleteConversation` is disabled while `busy` and early-returns: an in-flight stream's
  `updateActive` closure captures `active.id`, so deleting that conversation mid-answer would silently
  discard the response. It also re-points `activeId` **only when the deleted conversation was the
  active one**, otherwise deleting a background conversation would jump the user elsewhere. Deleting
  the last conversation mints a fresh one, so the list is never empty.

**Consequences:** Two pre-existing defects were fixed in passing and are recorded here rather than
left to be rediscovered. (1) `_lifespan` closed the MCP gateway but **never** called
`_STATE["memory"].close()`, despite `memory/CLAUDE.md` claiming the API "closes it on shutdown" — the
sync client's background thread was leaked on every shutdown. (2) `memory/` had **no test file at
all**; its documented Verification section described untested behaviour. `tests/integration/
test_chat_memory.py` is that component's first test and covers persistence, isolation, and delete.
**Known limitation, not fixed:** `localStorage` is shared across tabs and the persist effect rewrites
the whole array, so a second open tab can locally resurrect a deleted conversation — the server graph
stays purged. This already applied to rename and new-chat, so it is pre-existing behaviour.

## P50 — `gpt-5.4-mini` replaced by `gpt-5.6-luna`, with a per-model call-kwargs table in `llm.py`
**Date:** 2026-08-03
**Context:** The product owner asked to replace `gpt-5.4-mini` with `gpt-5.6-luna` in the model pane.
Probing the configured endpoint first — through `get_async_llm_client()`, not a hand-rolled request —
turned a one-line allowlist edit into a real change. `gpt-5.6-luna` exists there, but
`/v1/chat/completions` **refuses function tools** for it:

> Function tools with reasoning_effort are not supported for gpt-5.6-luna in /v1/chat/completions.
> To use function tools, use /v1/responses or set reasoning_effort to 'none'.

Three things make this sharper than it looks. The error fires **even when `reasoning_effort` is not
sent at all**, because Luna's default effort is non-none — so the existing call sites, which send no
such parameter, hit it. `reasoning_effort="low"` fails too; only `"none"` works. And every deterministic
test in the repo uses a doubled LLM, so a bare allowlist swap would have gone green everywhere and then
failed **every specialist** the first time a user actually selected Luna.

**Decision:** Swap the allowlist to `{gpt-5.4-nano, gpt-5.6-luna}` (nano stays the default), relabel
the pane entry "GPT 5.6 Luna", and add `MODEL_CALL_KWARGS` + `model_call_kwargs(model)` to
`platform/chennai_platform/shared/llm.py`, spread at all eight `chat.completions.create()` sites.
`reasoning_effort="none"` is applied to Luna **unconditionally**, not only on tool-bearing calls —
verified safe both ways, and uniform behaviour beats a conditional that differs per call site
(`orchestrator.py:479` passes tools only sometimes, so a tools-conditional rule would make one
function behave two ways). `openai` 2.48.0 types `"none"` as a first-class `ReasoningEffort` literal,
so no `extra_body` escape hatch is involved.

*Why `llm.py` and not `config.py`:* these are provider **call semantics for the one LLM client**, not
environment configuration. `platform/CLAUDE.md` already makes `llm.py` the single LLM entry point;
`Config.__repr__` deliberately hides the model and `tests/contract/test_platform.py` asserts it never
appears there, so a model→kwargs map in `config.py` would invite model names into config dumps
(`OPENAI_MODEL` is in `SECRET_ENV_KEYS`); and the dependency direction is already `llm.py → config.py`.
This is the same sanctioned category as the hard-coded `ALLOWED_MODELS` of P29 — an allowlist-scoped
capability fact, **not** a model default, which still comes only from `OPENAI_MODEL`.

**Migrating the whole LLM layer to `/v1/responses` was considered and rejected** — this entry is the
authoritative record of that rejection. In short: chat completions is the provider-portable wire
shape and Responses is materially OpenAI-specific, so adopting it trades a replaceable seam for a
locked-in one against rule 1; its distinguishing features do not apply (server-side search is barred by
rule 3, and `previous_response_id` state is already owned by P12/P16 and would move that state to the
provider against rule 2); and the cost is not the eight call sites but the ~13 `ScriptedLLM` doubles
and both agent loops, re-opening the entire deterministic acceptance record for one model's reasoning
mode. I confirmed `/v1/responses` *does* serve Luna with tools and reasoning, so the option is real —
it is simply not worth the blast radius here, and should be its own phase if ever taken.

**Consequences:** `model_call_kwargs` returns `{}` for any model outside its table, so nano and any
configured `OPENAI_MODEL` behave byte-identically to before — `test_synthesis_prompt_unchanged_when_no_findings_exist`
needed no change, which is the check that this stayed additive. All 13 LLM test doubles already accept
`**kwargs`, so the extra parameter broke none of them. `_extract_facts` in the API also gets the spread
but uses the configured default and **ignores `agent_models` by design** — it is not an agent — so
"Luna everywhere" is not literally true for that one call; recorded here rather than left to be
discovered. Verification is three-tier and described in P51. **This is provider behaviour and can
change without notice:** `make model-check` asserts both the positive and the negative case, and is
the canary if it does.

## P51 — One extra live-smoke turn, plus a separate opt-in `make model-check`
**Date:** 2026-08-03
**Context:** `tests/CLAUDE.md` bounds the live-LLM smoke at roughly 3–6 calls and requires a
decisions entry for any addition. Verifying P50 needs live calls: a doubled LLM cannot prove that the
provider accepts Luna's parameters, which is precisely the thing that was broken.

**Decision:** Split it by concern rather than widening one script.
- **`make gate` grows by exactly one turn** (6 → 7): an S1 question with `agent_models` pinning
  `nse-stress` and `orchestrator` to Luna. The decisive assertion is `credit_risk.get_nse` in
  `tools_used` — that field can only be populated if Luna returned a real `tool_call`, which is
  exactly what fails without `reasoning_effort="none"`. So the acceptance assertion and the quirk are
  the same assertion, rather than a hopeful "it returned 200".
- **`make model-check` is new and deliberately *not* part of `make gate`.** A per-model capability
  probe is a different concern from product-behaviour smoke, and folding it in would quietly widen a
  budget the test charter pins. It walks every model in `ALLOWED_MODELS`, asserts the provider's
  **echoed `resp.model`** confirms which model actually served the request, and asserts the
  **negative** case for Luna (the same tool call without `reasoning_effort="none"` must raise).
  Note the echo is matched by prefix, not equality: nano echoes the dated alias
  `gpt-5.4-nano-2026-03-17` while Luna echoes `gpt-5.6-luna` exactly.
- Deterministic coverage stays in `tests/integration/test_model_selection_luna.py`, which captures the
  `model` and `reasoning_effort` kwargs at each call site with no network at all.

**Consequences:** The live budget grows by one turn, justified above. `make model-check` costs a
handful of tiny calls and is run at acceptance and whenever the allowlist changes. Its negative
assertion is what keeps `model_call_kwargs` load-bearing rather than decorative — if a provider change
made the quirk unnecessary, that test fails and tells us to revisit, instead of leaving dead
compensation in the call path.

## P52 — An evaluation suite for routing, tool selection and grounding
**Date:** 2026-08-07
**Context:** 313 deterministic tests could not answer the four questions that matter most for an
agentic system — is the orchestrator calling the right sub-agents, are they calling the right tools,
is the data coming from the right source system, and is the answer free of fabricated numbers. The
reason is structural: every deterministic test injects a scripted LLM double, and a double cannot
mis-route, cannot pick the wrong tool, and cannot hallucinate. It proves the plumbing carries
whatever the model decided, not that the model decided well.

Four things the docs asserted already existed did not: the numeric-claim whitelist
(`tests/CLAUDE.md`), the automated self-falsification check (same), governance refusal probes
(`tests/CLAUDE.md`, `docs/CLAUDE.md`), and "orchestrator end-to-end tests (S7–S9 …)"
(`agents/CLAUDE.md`). S7/S8/S9 had manifest entries emitted by the seed generator since Phase 2 and
no consumer.

**Decision:** Two tiers over one scenario table (`tests/evaluation/scenarios.py`), scoped to the
cross-domain scenarios. Refusal probes remain unbuilt and are recorded below, not quietly claimed.

- **One production seam.** `run_orchestrator` gains `guard_factory: Optional[GuardFactory] = None`
  and passes `guard=guard_factory(name)` into each specialist. Every specialist's `answer()` already
  accepted an injectable `guard` (shared rule 1); only a fan-out turn built them internally, so the
  recorded results died with the specialist. Default `None` is byte-identical to previous behaviour.
  Routing capture needed **no** production change — `progress` already emits `agent_started`/
  `agent_finished`. Deliberately *not* a `ChatResponse` field: the contract change would ripple into
  the UI, the contract suite and the generated artifacts to serve a test.
- **Three scopes, split by dependency.** `make eval-fast` (no seeds, no stack, no model) is what the
  Stop hook runs; `EVAL_FAIL_ON_SKIP=1` turns any skip there into a failure, because pytest exits 0
  when everything skips and a hook that goes green having run nothing converts "unverified" into
  "verified". `make eval` adds S7–S9 against real tool output. `make eval-live` is the only tier
  where a real model chooses.
- **Mechanical grading, no LLM judge** — consistent with the codebase's existing stance that
  severity and classification are code-computed, never model judgement.
- **Live budget: 3 turns, kept out of `make gate`,** following the P51 precedent. `live_smoke.py`
  keeps its 7 turns unchanged.

**The whitelist heuristic, and what it does not police.** Numeric tokens are extracted after masking
ISO dates, reporting periods, identifiers (`CHEN-741`, `GS_001_NYC`, `LMS-…`) and years; bare
integers ≤ 12 and the policy constants 85/100 are excluded. Matching happens in the token's own
display space, so `$2.37B` grounds against `2373000000.0` by the same arithmetic
`shared/formatting.py` used to write it. Three exemptions were added only after a real live run
flagged legitimate figures: **magnitudes are compared, not signs** (signed P&L reaches the reader as
`$-1.14B`); **digits inside data-supplied labels are grounded by the string they came from**
("2008 Crisis Replay", "Rate Shock +300bps", a ticket summary reading "~15 min"); and **a list's
length is grounded** ("44 linked issues"). Each widens the check, so every tier also asserts the
whitelist still rejects invented figures — without that, a rich corpus grounds anything and the check
passes for free.

**What each tier grades, and why they differ.** The deterministic tier grades *claims* against the
raw payloads recorded through the guard seam. The live tier grades the *narrative* against the
claims. An earlier live version re-read each used tool from the gateway to reconstruct payloads; the
first live run disproved that — the model legitimately fetched several reporting periods, the re-read
guessed one, and good figures were flagged. Grading prose against claims is also better aimed: it is
the invariant that actually governs the model, whose synthesis prompt says every number must appear
verbatim in the facts below.

**Consequences.** 313 → 361 tests. The seam was falsified by removing it (6 eval tests fail) and the
no-op-guard control by substituting a real guard (the grounding assertion then passes, so the
`pytest.raises` has teeth). `make gate` still passes 7/7, which is the evidence the seam changed no
behaviour. Two findings came out of the first live run and are recorded rather than smoothed over:
the S7 fixture originally named the entity by **display name**, which the resolver does not resolve —
per D10 seeds resolve by *alias* ("Goldman Sachs" → `GS_001_NYC`), and `live_smoke.py` words its S1
turn the same way; and `nse-stress` recovers from a failed resolution by calling
`credit_risk.list_counterparties` while `limmon` has no equivalent tool and cannot. That asymmetry
exposed a real defect, fixed in P53.

**Not built (recorded, not claimed):** governance refusal probes; a browser tier (the 41 Playwright
specs already cover rendering and provenance display); migrating the ~13 duplicated `ScriptedLLM`
doubles onto the suite's shared one; lint/typecheck in the hook — root CLAUDE.md §6 asks for
formatting and type checking after every component change, but ruff, mypy, black and flake8 are all
absent from `.venv` and there is no `lint`/`typecheck` target, so that instruction is currently
unenforceable and making it enforceable is its own piece of work.

**Lint half closed by P56** (2026-08-10): ruff is installed and enforced by a `PostToolUse` hook, with
`make lint`/`format`/`typecheck-ui` targets. Python type checking is still absent — see P56's own
"Not built".

## P53 — A failed entity resolution is a reported limitation, not a silent OK
**Date:** 2026-08-07
**Context:** Found by the P52 evaluation suite on its first live run — the first defect it caught,
and one no existing test could have. Asked "What is *X*'s NSE utilization, and what is its limit
status?" where *X* does not resolve, `limmon` returned `AgentStatus.OK` with **zero claims and zero
limitations**, while `nse-stress` answered normally by falling back to
`credit_risk.list_counterparties` (a tool `limmon`'s scope does not include). The orchestrator then
produced a confident answer whose "Limit status" section was derived entirely from MadRisk's
utilization threshold, `data_quality` was not PARTIAL, and nothing anywhere told the reader the
limits system had never been consulted. Root rule 3 requires the limitation be stated.

**Cause:** narrow and structural. `_execute_tool_call` handles the synthetic `resolve_counterparty`
before the gateway path and **returned early without recording an invocation**. With `invocations`
empty and nothing grounded, `build_standard_result` could not distinguish "tried to answer a data
question and could not identify the entity" from "was never asked a data question", so it fell into
the greeting-shaped `return AgentStatus.OK, [], [], []`.

**Decision:** Record a failed resolution as what it is — a failed tool invocation
(`ENTITY_NOT_FOUND` / `ENTITY_AMBIGUOUS`, carrying the name that failed) — and give that case its
own limitation wording in `build_standard_result`, naming both the unresolved name and the system
left with no data. Rejected the alternative of granting `limmon` a counterparty-listing tool: that
widens a tool scope to paper over a reporting defect, would have to be repeated for every specialist,
and would still leave a genuinely unresolvable name silently OK.

**Consequences.** A single-specialist turn now returns `FAILED`, which the API already renders as an
honest `NO_GROUNDED_DATA` limitation rather than a fake answer; a cross-domain turn rolls up to
`PARTIAL`, so `data_quality` says PARTIAL and the UI shows its LIMITED badge. The limitation stays
friendly and actionable per agents rule 9 ("give me the counterparty ID or an exact alias"), asserted
by a test rather than left to prose.

Two properties make the change safe, both asserted: **recovery is untouched** — the new branch runs
only when `results` is empty, so `nse-stress` failing resolution and then succeeding via
`list_counterparties` still returns OK with claims; and **greetings are untouched** — an off-topic
turn attempts no resolution, so `invocations` stays empty and the OK path is unchanged.

`tests/evaluation/test_unresolved_entity.py` (6 tests, dependency-free, in the `eval-fast` scope)
was falsified by reverting the fix: exactly the three behavioural tests fail, while the premise
guard, the recovery test and the off-topic test still pass — which is the shape a correct regression
test should have. Verified live end-to-end after restarting the stack: the pure-LimMon turn now
carries `error_state=NO_GROUNDED_DATA` with the limitation, and the cross-domain turn now reports
`data_quality=PARTIAL` with LimMon's limitation attached, where both previously reported success.

---

## P54 — The root `CLAUDE.md` is a map, not an archive: records and constants move to their owners

**Date:** 2026-08-10

**Context:** The root `CLAUDE.md` is loaded at the start of every session, so its length is a
per-session cost. It had grown to 244 lines, and roughly half of that was content already stated
authoritatively somewhere else: the D1–D12 table (recorded in full in this log), a "canonical
constants" paragraph whose every value also lives in `data/`, `agents/`, `platform/` or `README.md`,
a 16-step end-to-end acceptance checklist that `tests/CLAUDE.md` already owns the strategy for, two
long "considered and rejected" essays (the OpenAI Agents SDK, the `/v1/responses` migration) that are
recorded as ADRs here, and a pointer list to the six read-only upstream source documents.

**Decision:** The root file keeps only what a session needs *before* it knows which component it is
touching — what the project is, the component index, the twelve hard rules, the LLM/secrets policy,
the working protocol, and the acceptance principle. Everything else is cited by ID or by component:

- **§2 "Source architecture documents" removed.** The read-only constraint survives as one line in
  "Before changing this file"; P26's scope note no longer cites the deleted section by number.
- **The 16-step acceptance checklist moved verbatim to `tests/CLAUDE.md`**, directly above its
  `## Verification` section. The root keeps the two binding rules (real model calls, and what the
  report must distinguish) and points there.
- **The D1–D12 table and the canonical-constants paragraph collapse to pointers** — to this log, and
  to the component that owns each constant family.
- **The Phase 5+ backlog collapses to one paragraph** of what is tentatively planned; the rejected
  options are cited here instead. Their two ADR entries (**P47** for the Agents SDK, **P50** for
  `/v1/responses`) were made self-contained first — P47 gained the `output_type`-authored-provenance
  and superseded-Sessions points the root had carried — so the essays were cited, not lost.
- **Sections renumbered 10 → 9.** Rule numbers are unchanged, so every `root rule N` citation in
  `mcp/`, `agents/`, `interfaces/`, `README.md` and the Python docstrings stays valid. The four live
  `root §N` citations (`platform/CLAUDE.md`, `tests/CLAUDE.md` ×2, `docs/CLAUDE.md` ×2) were rewritten
  to *name* the section rather than number it, so the next renumbering cannot stale them. The
  handoff and status documents keep their numeric citations: they are point-in-time records.

Grammar broken by an earlier in-flight edit was repaired in passing (the §1 opener, rule 3's truncated
clause, rule 10's missing sentence break), preserving that edit's intent of describing ChennAI as a
platform rather than a proof of concept. The rest of the repo still says "POC"; changing that is a
separate decision, deliberately not taken here.

**Consequences:** 244 lines → 172 (−30%), with nothing dropped from the repo — every deleted
statement was verified to survive in `docs/architecture/decisions.md`, `tests/CLAUDE.md`,
`data/CLAUDE.md`, `agents/CLAUDE.md`, `platform/CLAUDE.md` or `README.md` first. The cost is one more
hop for a reader who wants a constant or the acceptance steps; the rule that a component's
`CLAUDE.md` is read before that component is changed already makes that hop mandatory.

---

## P55 — ChennAI is described as a platform, not a proof of concept

**Date:** 2026-08-10

**Context:** P54 rewrote the root `CLAUDE.md` to describe ChennAI as an enterprise credit-risk
platform, but scoped itself to that one file, leaving the repo self-describing two ways at once:
the canonical index said "platform" while `README.md`, five component `CLAUDE.md` files, eight
Python/TypeScript docstrings and comments, the `Makefile` header, the `chennai_platform` package
description, and one user-visible About-overlay string still said "POC". ~40 occurrences in 20
tracked files.

**Decision:** Every **current-facing** statement calls it ChennAI or the platform. The replacement is
never a bare deletion: each sentence keeps the reason it was giving, because several of these
mentions sit inside safety disclaimers rather than marketing prose.

- **User-visible.** The About-overlay footer now opens "ChennAI runs on invented data — …" instead of
  "ChennAI is a proof of concept — …", keeping "…all figures are invented demo material, not real
  bank data or advice" verbatim (the maturity clause was dropped rather than renamed, so the
  fictional-data disclaimer carries the sentence alone). The Data Grounding honesty note now reads
  "scoping is a guardrail against accidental misuse — not a security control. ChennAI has no
  authentication and the caller's identity is self-declared." The landing-page and chat footers were
  already worded "Fictional demo" and are untouched, as is UI requirement 10 that makes them binding.
- **Docs and code.** `docs/CLAUDE.md`'s governance section is now "the platform's position", with
  "not POC scope" → "not in scope"; `data/CLAUDE.md`'s sizing rationale is "a demo dataset, not a load
  test"; `knowledge/`, `interfaces/`, `platform/CLAUDE.md`, the package docstrings, `pyproject.toml`,
  `registry.py`'s scope-matrix comment and `tests/conftest.py` name ChennAI. One Pydantic **field
  description** changed (`marina.FxRate.base_currency`: "Always USD in this POC" → "in ChennAI"), so
  it ships in the OpenAPI surface; contract and generation checks were rerun. The `Makefile` header
  also lost its stale "(Phases 1–3)".
- **History is not rewritten.** The two record documents lose "POC" from their **title lines only**;
  the bodies of D3, D5, P1, P2, P26 and P48 and the phase acceptance records keep the original word,
  because an ADR log records what was decided at the time. A grep for "POC" therefore still returns
  those ~17 hits **by design** — that is the expected end state, not leftover work.

**Consequences:** One consistent self-description across everything a reader or a session sees first,
with no disclaimer weakened — the three places where the old word sat inside a safety statement (the
About footer, the grounding honesty note, the gateway scope comment) were each rewritten so the
statement still says exactly what it said. Verified with `make ui-test` (including
`AboutChennAI.test.tsx`, which asserts the "invented demo material" wording that had to survive),
`make test`, `make gen-check` and `make eval-fast`.

---

## P56 — Lint is enforced by tooling; `ruff format` deliberately is not

**Date:** 2026-08-10

**Context:** Root `CLAUDE.md` §6 has always required formatting and type checking after every
component change, and it has never been possible to comply. P52 recorded the gap in its own "Not
built" note: ruff, mypy, black and flake8 were all absent from `.venv`, there was no `lint` or
`typecheck` target, and so the instruction was unenforceable prose. Every other §6 obligation —
contract tests, `make gen`, the eval Stop hook — had a target behind it; this one did not.

**Decision:** Ruff is installed and enforced, formatting is not.

- **`ruff>=0.6` as a `dev` extra** in `platform/pyproject.toml`; `make setup` now installs
  `-e './platform[dev]'`. Nothing in the extra is imported at runtime.
- **Configuration lives in a root `ruff.toml`, not in `platform/pyproject.toml`.** Ruff resolves
  configuration by walking up from each file, and `platform/` is not an ancestor of `agents/`,
  `services/`, `mcp/`, `knowledge/`, `memory/`, `interfaces/`, `data/`, `scripts/` or `tests/`. A
  config placed there would have governed one tenth of the tree and left the rest on built-in
  defaults, silently.
- **`select` is pinned**, not inherited: `E4, E7, E9, E402, F, I, B, ASYNC` at `line-length = 100`,
  `target-version = "py311"`. The installed ruff (0.16.2) enables a far broader default set than the
  classic `E4/E7/E9/F`, and a gate whose contents shift when the tool is upgraded is not a gate.
  `E402` is selected specifically so the `# noqa: E402` markers on the test modules' `sys.path`
  preludes mean something; unselected, `RUF100` reads them as dead comments and offers to delete them.
- **`UP` is not selected.** It contributes 221 findings, almost all `Optional[X]` → `X | None`
  cosmetics. It can be adopted later on its own evidence, not smuggled in with the gate.
- **New targets:** `lint`, `lint-fix`, `format`, `format-check`, `typecheck-ui`.
- **A `PostToolUse` hook (`scripts/format_hook.sh`)** runs `ruff check --fix` on the single edited
  `.py` file and exits 2 with the remainder, so unfixable findings go back to the model rather than
  to the user. It no-ops on non-Python files, files outside the repo, a malformed payload, and a
  `.venv` with no ruff in it — all five falsified before wiring it in.

**Why `ruff format` is not run on save:** measured, not assumed. At `line-length = 100` it rewrites
**99 of 167 Python files, ~8,728 changed lines** (113 files and ~11,237 lines at the default 88). A
format-on-edit hook would therefore ship a whole-file reflow the first time any file is touched,
burying the actual change in review — and, worse, it would trip the P52 Stop hook, which fires on
`git status --porcelain -- agents mcp platform/contracts` and cannot distinguish a whitespace rewrite
from a logic change. `make format` exists for when that normalisation is wanted deliberately.

**Consequences:** 102 findings went to zero. 65 were ruff's safe autofixes (import ordering,
f-strings, and 14 genuinely unused imports); the remaining 37 were fixed by hand, and several were
not cosmetic:

- **`knowledge/atlatica/retrieval/store.py::_cosine` now returns `0.0` on a dimension mismatch**
  instead of scoring the overlap. A partial dot product is a meaningless similarity that could still
  clear `_SEMANTIC_MIN_SCORE` and surface an unrelated concept as a match; retrieval now degrades to
  the deterministic lexical baseline, which is what P26 promises.
- **`zip(…, strict=…)` was decided per call site, not globally.** `strict=True` where equal length is
  an invariant worth failing on — the orchestrator's two positional `zip(agents, …)` (whose ordering
  P45 already documents as load-bearing), the seed `zip(snapshots, targets)`, and the ingestion
  `zip(embed_ids, vectors)`, where a short vector list would otherwise pair embeddings with the wrong
  nodes and where raising lands in the existing `except` that drops to lexical-only. `strict=False`
  on the two `zip(xs, xs[1:])` pairwise audit-chain checks, whose lengths differ by one by design and
  which `strict=True` would have broken.
- **`raise … from` added at five sites** in `mcp/shared-gateway/` and `services/marina/`, so a
  gateway error no longer discards the upstream cause.
- **`tests/evaluation/test_failure_modes.py` F4 asserts `pydantic.ValidationError`**, not bare
  `Exception` — the same "`pytest.raises` has teeth" standard P52 applied to itself.
- **Two `httpx.post` calls inside `async` parity tests became `httpx.AsyncClient`.** Both had been
  skipping for want of a running stack, so this is the one change here that was unverified until the
  stack was started for it; both files then ran green (59 passed).
- `ALLOWED_MODELS` was exported in `platform/chennai_platform/shared/__init__.py` but missing from
  `__all__`, so the re-export was accidental rather than declared. It is now declared.

**Verification:** `make lint` clean. `make test` **367 passed, 1 skipped, 0 failed** with the stack
up — the 9 failures seen without it are stack-dependent and identical before and after this change.
`make gen-check` up to date, `make eval-fast` 40 passed, `make ui-test` 76 passed. No live-model call
was made and none is claimed.

**Also added, same change:** two review subagents under `.claude/agents/` —
`architecture-rule-auditor` (root §3 rules 1, 2, 6, 9) and `grounding-and-provenance-reviewer`
(rules 3, 4, 8, 11, written around the P46 and P53 defect signatures) — and a `/adr` skill under
`.claude/skills/adr/` that carries this entry format as a template. `.claude/settings.json` is the
shared, committed file (P52); `settings.local.json` stays personal and git-ignored.

**Not built (recorded, not claimed):**

- **No Python type checker.** §6 asks for formatting *and* type checking; this closes the lint half
  only. `typecheck-ui` covers the TypeScript side via `tsc --noEmit`. Adding mypy to a 148-file
  untyped-in-places tree is its own piece of work, and pretending otherwise would repeat exactly the
  error this entry is fixing.
- **`ruff format` is not enforced anywhere**, only offered. The tree is not format-clean and `make
  format-check` will say so.
- **The `UP` rule family**, and the broader `RUF`/`S`/`PERF` families, remain unselected.
- **The `.env` PreToolUse guard was assessed and not built this pass.** Root §4 forbids printing,
  echoing or committing `.env` values; `.gitignore` covers only the commit path, and nothing
  currently stops a `cat .env` landing a key in a transcript. It is a small, self-contained hook and
  remains the highest-value automation not yet in place.

