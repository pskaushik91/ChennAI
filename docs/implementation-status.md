# ChennAI — Implementation Status

Living record of build progress, assumptions, checks run, and external blockers.
See `docs/architecture/decisions.md` for the decision log, and
`docs/phase-4-handoff.md` to begin Phase 4.

## ✅ PHASE 1 — COMPLETE (2026-07-17)
Tracer bullet gate passed and user-accepted, plus Phase-1.5 enhancements (grounded LLM-side
analysis with an exact calculator, per-conversation libSQL chat-memory KG, and the brand UI
refresh). Model: `gpt-5.4-nano`. Checks: 31 pytest + 7 Playwright green, live analytical queries
exact vs ground truth, logs clean. **Phase 2 not started** — see `docs/phase-2-handoff.md`.

## Phase 1 — tracer bullet (one service, one agent, live LLM)

Goal (root §4): thinnest end-to-end slice through every architectural layer — a plain-English S1
NSE utilization question submitted through the chat page returns a grounded, provenance-carrying
answer end to end, plus green contract tests for the slice.

### Milestones
- [x] Bootstrap: `.gitignore` (covers `.env`, `*.sqlite`), decisions log (D1–D12 + P1–P4), this file, `OPENAI_MODEL` set in `.env`.
- [x] `chennai_platform` package: contracts, shared (config + LLM client), observability, security.
- [x] `data/canonical` registry + loader; `data/seeds` generator + S1 expectations manifest.
- [x] `services/madrisk-credit` (8101): NSE / exposure / counterparties, envelope, seed loader.
- [x] `mcp/shared-gateway` (8300): `credit_risk.*` tools, discovery, scoping, structured errors.
- [x] `agents/_runtime` + `agents/nse-stress`: tool-first loop, thresholds, agent-result schema.
- [x] `interfaces/api` (8400): `POST /api/v1/chat` → nse-stress, chat contract, CORS.
- [x] `interfaces/analyst-ui` (5173): chat page, provenance block, badges.
- [x] Contract tests for the slice + `make` dev-up entry point.
- [x] Phase-1 gate: live-LLM end-to-end smoke through the chat page.

### Assumptions in force
- P1: single shared `.venv` + one `chennai_platform` package.
- P2: gateway is an HTTP JSON tool server (not stdio MCP).
- P7: `OPENAI_MODEL=gpt-5.4-nano` for the live gate (supersedes P3 gpt-4o-mini).
- P4: Phase-1 seeds cover madrisk-credit only.
- P5: unique `*_app` package names per service.
- P6: `credit_risk.list_counterparties` tool added.
- P8: grounding enforced on data claims; conversation is natural (greetings/capability get
  helpful replies, not refusals); unknown entities get a friendly nudge — no fabricated figures.
- P9: chat persistence via browser `localStorage`; multi-turn memory via request history
  (libSQL not used — forbidden by root §5.9).

### Checks run (all green)
- `pytest tests` — 24 passed: platform leak/contract tests (8), madrisk-credit contract tests
  (7), gateway integration (4), NSE agent tool-first double incl. refusal-without-tools (2),
  API chat-contract (3).
- Service smoke: `/health`, `/ready`, S1 `/api/v1/nse` record via HTTP (never SQLite directly).
- Determinism: seed generator run twice, byte-identical artifacts.
- **Live gate (`scripts/live_smoke.py`)**: real OpenAI call, model `gpt-4o-mini`, drove the
  NSE/Stress tool-first loop end to end → grounded answer (GS_001_NYC 87.0% WARNING) with
  provenance (source_systems=[madrisk-credit], tools_used=[credit_risk.get_nse], as_of 2026-07-01).
- **Browser flow (Playwright, `interfaces/analyst-ui/e2e/chat.spec.ts`)**: 2 passed against the
  live stack — S1 grounded answer + WARNING badge + provenance rendered; New chat resets; zero
  console errors; no secret-shaped tokens or raw payloads on the page.
- Log scan: no secret-shaped tokens, no `OPENAI_API_KEY`, no unhandled tracebacks in `.run/*.log`.

### Phase-1 gate: PASSED (2026-07-17) — live LLM drives the tool-first loop; grounded,
provenance-carrying answer returned through the chat page; contract tests green.

### External blockers
- None recorded. (Live-LLM steps require the real `.env` key and network reachability to the
  configured OpenAI endpoint.)

## Phase 1.5 — grounded analysis, memory, brand UI (post-gate enhancements, 2026-07-17)
Driven by product-owner feedback; project-wide rules encoded in CLAUDE.md (root §5 rules 11–12,
agents shared rules 8–10). Decisions P11–P13.
- **Model:** `OPENAI_MODEL=gpt-5.4-nano` (P7).
- **Complete-data + LLM-side analysis (P11):** the overview tool returns ALL counterparties (+ entity
  type; no LLM-facing truncation); the LLM computes rankings/aggregates/filters via ONE generic
  `calculate` tool (simpleeval, grounded `rows` in scope) — exact, no mental math. Verified live:
  avg-all 56.83%, avg-top-5 86.41%, count>80%=5, avg NSE of 13 banks $1.46B, warning-band=3,
  median 48.89% — all exact vs ground truth. Fixed the "wrong top 10" (name-sort truncation) and
  "false BREACH badge" (severity now computed from values, not prose) at root cause.
- **Chat memory (P12):** `memory/` libSQL per-conversation KG (nodes/edges + recursive CTE),
  hybrid extraction, orchestrated by the API. Verified: name/entity recall, "its limit" resolution,
  conversation isolation, New-chat reset.
- **UI (P13):** brand palette (amber/blue/purple + grays), Hanken Grotesk + IBM Plex Mono, no
  gradients/purple-bg/gradient-buttons/single-side-accent-cards.
- **Checks:** `pytest tests` 31 passed; Playwright 7 passed; live analytical queries exact;
  logs clean.

## ✅ PHASE 2 — COMPLETE (2026-07-17)
Full platform built and accepted end-to-end. Model: `gpt-5.4-nano`.
**Checks: 85 pytest + 8 Playwright green; expanded live smoke (S1 + cross-domain + F2) green; logs clean.**

### Milestones (root §4 steps 7–14)
- [x] Phase-2 contracts: per-service response models (stress, lms, marina, lineage, work), Atlatica
  retrieval schemas, all new MCP tool inputs, fault-injection header (P17), expanded manifest.
- [x] Full deterministic seed generator across all six systems + consistency checker; expectations
  manifest S1–S9 + F1–F5 (byte-identical run-to-run).
- [x] Five simulators: `stress-analyzer` (8102), `lms` (8103), `marina` (8104), `atlas-lineage`
  (8105), `work-management` (8106) — shared scaffold (P19), fault hook (P17), as-of semantics (P20).
- [x] Gateway: 15 namespaced tools (`credit_risk|stress|limits|marina|work|lineage`), scoping matrix,
  X-Fault forwarding.
- [x] Atlatica: ingestion (atlas-lineage REST → private graph SQLite, idempotent) + retrieval (8200)
  with concept search, entity resolve, concept detail, recursive-CTE lineage.
- [x] Five specialists (`lms`, `jira`, `capital-rwa`, `gsst-hvar`, `release-notes`) on the shared
  runtime + a shared result-builder; `nse-stress` extended with `stress.*`.
- [x] Orchestrator (P14/P15/P21/P23): deterministic routing, retrieval-backed F2 clarification,
  code-side claim merging, sectioned synthesis, F5 conflict flagging. API swapped to it (memory
  stays in the API, P16); chat contract unchanged.
- [x] UI: existing brand-refreshed chat already renders multi-source provenance + severity/STALE
  badges; Playwright spec extended for S1/S2/cross-domain/F2/table/greeting/New-chat.
- [x] Test suites: contract (madrisk + 5 Phase-2 services), integration (seed-manifest gate,
  Atlatica round-trip, orchestrator routing, gateway round-trip for all 15 tools, API chat),
  evaluation (F1–F5 + tool-first guard).

### Final acceptance (root §8) — executed 2026-07-17
- **Seeds:** built + loaded into all six private SQLite DBs; determinism verified (byte-identical).
- **Stack:** `make dev-up` starts six simulators → Atlatica ingestion → retrieval (8200) → gateway
  (8300) → API (8400) → UI (5173); all `/health` + `/ready` green.
- **Deterministic suites:** `pytest tests` → **85 passed**.
- **Live smoke (`scripts/live_smoke.py`, model `gpt-5.4-nano`):** S1 grounded WARNING with provenance
  (madrisk-credit / credit_risk.get_nse / as-of 2026-07-01); cross-domain (Deutsche NSE + limits)
  traceable to `['lms','madrisk-credit']` with severity BREACH; ambiguous "Meridian" → clarification
  with both candidates and **no** grounded claims (no fabricated figure).
- **Browser (Playwright, 8 tests, live stack):** initial page clean; S1 WARNING + provenance; S2 hard
  breach → BREACH badge + FX detail; cross-domain traceable to both sources; F2 clarification; greeting
  natural; grounded overview table; New-chat resets (durable across reload). Zero console errors, no
  secret-shaped tokens or raw payloads on the page.
- **Logs:** no secret-shaped tokens, no `OPENAI_API_KEY`, no unhandled tracebacks in `.run/*.log`.
- **Grounding spot-checks (via gateway, no LLM):** S2 FX HARD BREACH; S3 stress reconciles to base
  (uplift 47.9983%); S4 category RWA sums to total & movement drivers sum to delta; S5 NSE lineage
  chain (SLAM→Risk Engine→Netting→MadRisk Credit); S6 blocker CHEN-741 with reason.

### External blockers
- None. (Live-LLM + browser steps require the real `.env` key and network to the configured endpoint;
  both were reachable and exercised on fictional POC data only.)

### Decisions logged this phase
P19 (shared service scaffold), P20 (as-of semantics), P21 (retrieval-backed resolution),
P22 (contract field renames), P23 (orchestrator merge/synthesis) — see `docs/architecture/decisions.md`.

## ✅ PHASE 3 — COMPLETE (accepted 2026-07-18)
All five workstreams (WS1–WS5, root §4 steps 15–19) implemented and accepted per
`docs/phase-3-handoff.md` §8. Decisions P24–P32 in `docs/architecture/decisions.md`.

### What was built
- **WS4 — Data realism & scale:** universe grown to 36 counterparties / 90 daily dates / 6 quarters /
  14 desks (P32); madrisk **PFE + MtM + intraday snapshots** (S10); stress **shock parameters +
  authoring metadata** with parameterized reconciliation (S11); lms **TEMPORARY / PENDING_APPROVAL
  states + limit-change audit chains** (S12); marina **desk-level RWA + Snowflake-style `/query`
  surface** (S13); work **Confluence-style documents + comments** (S14); atlas **AI-variance anomaly
  seeds** (V1: STALE, LOW_COMPLETENESS, MISSING_OWNER, ORPHAN_LINEAGE). Manifest grew to S1–S14 +
  F1–F5 + V1; `generated_at` derived from the anchor date so regeneration is **byte-identical**
  (tested). New surfaces are HTTP-only in Phase 3; the gateway keeps exactly 15 tools (P31).
- **WS2 — Atlatica:** graph store swapped to **libSQL** (`libsql-client`, P25) behind an unchanged
  connection facade; **RAGi** semantic search (embedding similarity merged over the deterministic
  lexical baseline, which remains the fallback; optional `OPENAI_EMBED_MODEL`, P26); **AI Variance**
  (`/api/v1/variance` + `variance_flags` on concept detail); **incremental ingestion** (delta upsert
  default, `--full` rebuild, delta ≡ full proven by content-dump equality, P27).
- **WS1 — MCP:** a real **stdio (JSON-RPC) MCP server** (`gateway_app/stdio_server.py`, official
  `mcp` SDK) sharing the HTTP surface's execution core (`gateway_app/invoke.py`) so both transports
  are identical by construction; agent runtime gained a stdio client, env-selected via
  `GATEWAY_TRANSPORT=stdio|http` (default http; `make dev-up` runs the stack with **stdio** as the
  agent path while HTTP (8300) stays up for tests, P24). Scope guard + namespacing preserved
  (agent identity via `GATEWAY_AGENT` env).
- **WS3 — Streaming + routing:** `POST /api/v1/chat/stream` (SSE) emitting `classifying →
  resolving_entities → agent_running:<name> → synthesizing → final` from an orchestrator progress
  callback; non-streaming `/api/v1/chat` unchanged as the honest fallback. **LLM classifier** used
  ONLY on ambiguous/zero-match/cross-domain keyword routes, falling back to deterministic on any
  model error (P28).
- **WS5 — UI + models:** `ChatRequest.agent_models` + `ALLOWED_MODELS = {gpt-5.4-nano, gpt-5.4-mini}`
  enforced at the API (`VALIDATION_ERROR` on any other model or unknown agent; request-scoped, never
  persisted, P29); orchestrator + specialists run on their selected models. UI: streaming render of
  the SSE stages, multi-conversation sidebar (switch / rename / new) with per-conversation localStorage
  history, and a **model pane** (orchestrator + 6 specialists, nano/mini per agent; resets on New chat).
  Brand look preserved (root rule 12).

### Phase-3 acceptance (handoff §8) — executed 2026-07-18
- **Seeds:** `make seeds` builds the enriched dataset; consistency checker + expanded manifest green;
  regeneration byte-identical (hash-verified twice + a dedicated test).
- **Stack:** `make dev-up` starts six sims → ingestion (incremental, libSQL) → retrieval (8200) →
  HTTP gateway (8300) → API (8400, agents on **stdio MCP**) → UI (5173); all `/health` + `/ready` green.
- **Deterministic suites:** `pytest tests` → **160 passed** (85 Phase-2 + 75 Phase-3: WS4 contract +
  manifest invariants, Atlatica libSQL/RAGi/variance/incremental, MCP stdio discovery + per-tool
  invoke + scope-denied + HTTP↔stdio parity for all 15 tools, SSE ordering + LLM-routing fallback,
  model-selection validation). UI component tests (vitest): **7 passed** (model pane + sidebar).
- **MCP:** with `GATEWAY_TRANSPORT=stdio` every specialist drives tools over stdio MCP end-to-end;
  per-tool payload parity vs HTTP byte-identical (same correlation ID); scope guard verified over stdio.
- **Atlatica:** paraphrase recall beats lexical (deterministic stub embedder; lexical fallback
  asserted when the embedder errors); variance surfaces all four seeded anomalies; incremental ≡ full.
- **Live smoke (`make gate`, model `gpt-5.4-nano`, agents over stdio MCP):** S1 grounded WARNING
  (87.0% > 85%) with provenance (madrisk-credit / credit_risk.get_nse / 2026-07-01 / COMPLETE);
  cross-domain (Deutsche NSE + limits) traceable to `['lms','madrisk-credit']`, severity BREACH;
  ambiguous "Meridian" → clarification with candidates and zero grounded claims.
- **Browser (Playwright, 12 tests, live stack + live LLM):** all 8 Phase-2 flows still pass
  (initial page clean, S1 WARNING + provenance, S2 BREACH badge, cross-domain traceability, F2
  clarification, natural greeting, grounded table, New-chat reset) **plus** 4 Phase-3 flows: model
  pane lists all 7 agents and a per-agent `gpt-5.4-mini` override is carried in `agent_models` and
  honored by the API; streaming renders live progress stages before the grounded answer;
  multi-conversation sidebar isolates + persists history across reload; sidebar rename. Zero console
  errors; no secret-shaped tokens or raw payloads.
- **Logs:** no unhandled tracebacks; secret scan (redaction no-op + no `OPENAI_API_KEY`) clean across
  `.run/*.log`.
- **P30 terminology grep gate:** zero hits for the legacy vector-RAG / auth-gateway codenames across
  `ChennAI/` (upstream source docs outside `ChennAI/` intentionally unchanged).

### Live calls actually executed
`scripts/live_smoke.py` (3 chat turns) + 12 Playwright flows (each driving the live model through
UI → API → orchestrator → specialists → stdio MCP → simulators). Model used: **gpt-5.4-nano**
(from `.env`; per-agent `gpt-5.4-mini` override exercised in the model-pane browser flow).

### External blockers
- None. Live endpoint + browser automation were reachable and exercised on fictional POC data only.

### Notes / fixes of record
- The sync agent runtime can be driven from async FastAPI endpoints; the stdio MCP client therefore
  runs its session on a dedicated worker-thread event loop when a loop is already running.
- The MCP SDK pre-validates tool arguments against the declared input schema; the stdio client maps
  that rejection to `VALIDATION_ERROR` for parity with gateway-side input validation.

### Decisions logged this phase
P31 (WS4 surfaces HTTP-only; 15-tool parity kept), P32 (S10–S14 + V1 scenario IDs; deterministic
manifest timestamp; universe sizing); post-acceptance refinement of record: P33 (orchestrator owns
the conversation — single-voice conversational turns, manifest-grounded capability answers,
one-narrative cross-domain synthesis) — see `docs/architecture/decisions.md`.

## ✅ PHASE 4 — ACCEPTED & CLOSED (2026-07-20)
All four workstreams (root §4 steps 20–23) implemented and accepted per `docs/phase-4-handoff.md` §8.
**Phase 4 is formally closed** — the §8 gate passed (below) and the deliverables are user-accepted; all
further work (P39 retrieval enrichment, P40 LimMon rebrand + chat UX) is recorded as post-Phase-4 addenda.
Decisions **P35–P38** in `docs/architecture/decisions.md`. Theme: **data richness, context &
accessibility**; platform topology (ports 8101–8106/8200/8300/8400/5173, both gateway transports,
layering) **unchanged**.

### What was built
- **WS1 — Multi-currency + FX (P35):** currency reference set (USD base + EUR/GBP/JPY/SGD) +
  deterministic per-counterparty booking currency (USD majority 19/36); a deterministic daily FX
  mid-rate series (`data/seeds/gen_fx.py`, USD-per-quote, 90-day window + quarter anchors) served
  at marina **`GET /api/v1/fx/rates`** (latest-on-or-before). Additive contract: `MoneyEnvelope`
  (`currency`/`fx_rate_used`/`fx_as_of`) + per-record native twins + `FxRate`/`FxRatesResponse` —
  no rename/removal. Non-USD money stored native so `usd == round(native×rate, 2)` **exactly**; USD
  rows byte-identical to Phase 3. New scenarios **S15** (cross-currency) + **S16** (FX-driven
  breach: `BNP_008_PAR` crosses 100% USD utilization WARNING→BREACH purely from the EUR move).
- **WS2 — Lineage enrichment + Atlatica (P36):** enriched universe via two **additive** atlas
  endpoints (`/api/v1/graph/nodes|edges`) → new graph kinds `Desk`/`Document`/`Currency`/`FxFeed`/
  `BusinessLine`/`Concept` + an FX branch giving NSE a **≥4-hop** lineage into the FX Rates Feed.
  Ingestion maps them on both full + delta paths (**delta ≡ full** re-proven); retrieval/RAGi cover
  the new kinds behind **unchanged** contracts; AI Variance extended to all kinds with **V2** seeds
  (ownerless document, orphan desk, STALE legacy fx_feed) — **V1** intact, no false positives on
  clean nodes. New scenario **S17** (lineage-grounded context: chain + owning desk `DSK-FX-FLOW` +
  document `DOC-002`), answered in chat via a retrieval-backed orchestrator path.
- **WS3 — Agent tool-surface expansion (P37, partial reversal of P31):** registry **15 → 22** —
  `credit_risk.get_intraday`, `limits.get_limit_audit`, `marina.get_desk_rwa`, `marina.run_query`
  (bounded/whitelisted), `marina.get_fx_rates`, `work.list_documents`, `work.get_document` — served
  on **both** transports with parity by construction. Tool-level scope grants (nse-stress/lms get
  `marina.get_fx_rates` without the full domain); specialist prompts + claim-builders extended;
  complete-data (P11) per new tool. FX-aware money display via `format_fx_money`; reusable
  `fx_rate_claims`/`document_claims`/`money_claim_text` in the shared runtime.
- **WS4 — UI accessibility (P38):** `@axe-core/playwright` audit across six states → **zero
  serious/critical**; `--faint` gray bumped for WCAG-AA contrast; aria-live message log, model pane
  as `role=dialog` with focus trap + Esc + focus return, composer focus on load/New-chat, visible
  `:focus-visible` rings, `prefers-reduced-motion` support. Full keyboard-only flow. Brand look
  preserved (root rule 12).

### Phase-4 acceptance (handoff §8) — executed 2026-07-20
- **Seeds:** `make seeds` builds the enriched dataset (FX + lineage universe); consistency checker +
  expanded manifest (**S1–S17, F1–F5, V1–V2**) green; regeneration **byte-identical** (hash ×2 + the
  determinism test).
- **Stack:** `make dev-up` on the unchanged topology; all `/health` + `/ready` green; agents on
  **stdio MCP**, HTTP gateway (8300) up for tests.
- **Deterministic suites:** `pytest tests` → **223 passed** (160 Phase-3 baseline + Phase-4 WS1–WS3
  contract/seed-invariant/atlatica/gateway-parity/scope/double + the §8a `test_phase4_e2e.py`
  suite). UI component tests (vitest): **13 passed**.
- **Live smoke (`scripts/live_smoke.py`, model `gpt-5.4-nano`, real calls):** five turns green — S1
  grounded WARNING + provenance; **S15** cross-currency (native EUR + USD + rate in grounded
  provenance); **S16** FX-driven **BREACH** (code-derived from USD); **S17** lineage context
  traceable to `atlatica` (chain + desk + document); ambiguous alias clarified with no fabricated
  figure.
- **Browser (Playwright, 23 tests, live stack + live LLM):** all 12 Phase-3 flows still pass, **plus**
  `phase4.spec.ts` (cross-currency native+USD+FX provenance; S17 chain+desk+document), `a11y.spec.ts`
  (six states, zero serious/critical), and the keyboard-only flow. Zero console errors; no
  secret-shaped tokens or raw payloads.
- **Logs:** no unhandled tracebacks; no `OPENAI_API_KEY`/secret-shaped tokens in `.run/*.log` (the
  only audit "error" lines are the expected `marina.run_query` VALIDATION_ERROR bounds checks).
- **P30 terminology grep gate:** zero legacy vector-RAG / auth-gateway codenames inside `ChennAI/`
  (Phase-4 code uses `RAGi`, `atlatica`, and the current gateway names only).

### Live calls actually executed
`scripts/live_smoke.py` (5 chat turns) + 23 Playwright flows (each driving the live model through
UI → API → orchestrator → specialists → stdio MCP → simulators, and the retrieval-backed S17 path).
Model used: **gpt-5.4-nano** (from `.env`; per-agent `gpt-5.4-mini` override exercised in the model
pane + keyboard flows).

### External blockers
- None. Live endpoint + browser automation reachable; exercised on fictional POC data only.

### Notes of record
- S16's FX-driven breach means the **anchor-date utilization overview now legitimately contains a
  BREACH** (BNP_008_PAR ~102%); the affected unit test was updated to assert BREACH (severity is
  code-derived from values, not prose — the test's point is preserved).
- The S17 chat answer is served by a **retrieval-backed orchestrator lineage path** (layering rule 2:
  retrieval is the agent-facing knowledge adapter); it grounds the chain + desk + document with
  `source_system="atlatica"` and never states a live figure.

### Decisions logged this phase
P35 (WS1 currency/FX model + additive money contract), P36 (WS2 enriched universe via additive graph
nodes/edges), P37 (WS3 tool expansion + tool-level scope grants, partial reversal of P31), P38 (WS4
accessibility) — see `docs/architecture/decisions.md`.

## Post-Phase-4 — Atlatica retrieval enrichment in the orchestrator (2026-07-20, decision P39)

**Why:** the Atlatica Retrieval service (8200) — the agent-facing knowledge-graph adapter — was only
consulted in three narrow deterministic branches (entity resolution, the S17 lineage-context reply,
an FX lookup); ordinary figure answers never surfaced its definitions / lineage / data-quality /
AI-variance context, and never credited Atlatica in provenance.

**What changed** (see P39 for the full record):
- `RetrievalClient` completed with `concept_detail` + `variance` (were unwrapped).
- New `agents/orchestrator/knowledge_tools.py`: four LLM-callable, orchestrator-only knowledge tools
  (`atlatica_search_concepts` / `_get_concept` / `_get_lineage` / `_data_quality_anomalies`) + a
  None-safe dispatch, mirroring the `_RESOLVE_TOOL`/`_CALCULATOR_TOOL` pattern.
- Orchestrator synthesis is now a bounded tool-loop (`_run_enrichment_loop`) offered **only when a
  RetrievalClient is present** — so with retrieval absent behaviour is byte-for-byte the prior single
  completion (all deterministic suites unchanged). Cross-domain `_synthesize` enriches the claim-text
  narrative; single-domain answers keep the specialist's richer narrative and are enriched in place
  (`_enrich_single`) — a change to the previously LLM-free single-domain fast path, with the
  specialist's own narrative as the deterministic fallback.
- Grounding: the model must call the Atlatica tool before stating any definition/lineage (no
  training-knowledge definitions); the anomaly tool fires only when the user asks about data quality
  and must faithfully list the flags returned. Each consulted tool appends a `source_system="atlatica"`
  context Claim (value=None) so Atlatica shows in provenance.
- UI System Architecture panel corrected (`/variance` moved off Atlas → Retrieval; real catalogue
  endpoints listed; the "only /metadata" wording replaced with the façade + Retrieval-enrichment
  description).

**Checks run:** full deterministic suite **237 passed** (223 prior + 14 new: `test_retrieval_client.py`
×4, `test_orchestrator_atlatica_enrichment.py` ×10); UI `SystemArchitecture` vitest ×6 green; UI
`tsc --noEmit` clean. **Live (gpt-5.4-nano via `.env`, through UI→API stack):** figure+definition turn
grounds the NSE definition verbatim from Atlatica with `atlatica.search`+`atlatica.concept` in
provenance; a data-quality turn fires `atlatica.variance` and lists the 9 seeded graph anomalies
faithfully; plain figure turn adds grounded context without the anomaly tool; greeting still returns
one reply with no provenance; cross-domain unaffected. (The API on :8400 was restarted to load the
change and left running.)

## Post-Phase-4 — "LimMon" rebrand + chat UX (2026-07-20, decision P40)

Post-acceptance product-owner requests, delivered after Phase 4 was closed.

**Why:** (1) rebrand the limit system (legacy label "LMS" plus a second legacy acronym) → **"LimMon"**; (2) a finished answer auto-scrolled to
its *bottom*, so long replies had to be scrolled back up to read from the start; (3) no way to cancel an
in-flight response.

**What changed** (full record in P40):
- **Rebrand at "code + display" depth (user-selected among three options):** renamed all display
  strings, directories (`services/lms`→`services/limmon`, `agents/lms`→`agents/limmon`), the
  `lms_app`→`limmon_app` package, `contracts/lms.py`→`limmon.py`, `gen_lms.py`/`generate_lms`→
  `gen_limmon.py`/`generate_limmon`, env vars `LMS_*`→`LIMMON_*`, the agent identity key
  `"lms"`→`"limmon"` (routing/scopes/model-agents/UI), and the graph-baked display strings (atlas
  owner, work tickets). **Kept the data tokens** `source_system="lms"`, the `LMS-…` ID prefix,
  `lms_utilized_usd`, and the `lms.json`/`lms.sqlite` filenames — so no ID/source_system churn and
  **byte-identical** seed regeneration. The `limits.*` tool namespace, ports, REST paths, and the
  read-only parent architecture docs are unchanged. Users see "LimMon" everywhere; the technical
  provenance panel still shows the raw source code `lms` (a kept token asserted by e2e).
- **Read-from-top scroll (`interfaces/analyst-ui/src/App.tsx`):** on completion the new answer's **top**
  is aligned into view (`scrollIntoView({block:"start"})`) instead of the transcript jumping to the
  bottom; streaming/progress and conversation switches still follow the bottom; persistence + reduced-
  motion preserved.
- **Stop control (`api.ts`, `App.tsx`, `styles.css`):** `AbortController` threaded through the fetch/SSE
  client (re-throws `AbortError` rather than restarting non-streaming); a **Stop** button next to Send
  while busy aborts cleanly (drops the pending placeholder, keeps the user's message, no error bubble);
  `.stop` uses a solid `#c0392b` red (WCAG-AA ≥4.5:1; theme `--red` failed axe at 3.9:1).

**Checks run (all green):** `pytest tests` → **237 passed** (unchanged count — agent-identity/label
assertions updated, data-token assertions untouched); UI `vitest` → **28 passed**; UI `tsc --noEmit`
clean. Seed regeneration **byte-identical** (data tokens intact: `source_system:"lms"`, `LMS-…` IDs,
`lms_utilized_usd`). **Browser (Playwright, live stack):** existing chat + phase3 suites green;
`a11y.spec.ts` **zero serious/critical** (caught + fixed the Stop button contrast); a targeted spec
verified the new answer lands at its top and that Stop cancels cleanly (pending dropped, input
re-enabled, follow-up works) — temp spec removed after the run. **Live (gpt-5.4-nano via `.env`):** a
LimMon limit-breach turn returns a grounded **BREACH** with `source_system:lms` provenance. Logs clean
(no tracebacks; no secret-shaped tokens). Final grep gate: no user-facing or symbol-name legacy
limit-system label remains — only the intentionally-kept data tokens/handles.

**Flagged for the owner at the time — now RESOLVED (2026-07-25, decision P44):** the rename was applied
by token, so a second legacy acronym naming a production *governance framework* (listed in **D5** beside
MadAuth JWT, Quill, and MRM/NAC) was rewritten to "LimMon" too. That made four lines assert limit
monitoring was an unimplemented governance concept, contradicting the running LimMon service. Resolved by
**narrowing D5 to auth/governance only and removing the legacy acronym entirely** (per owner instruction
it must not appear in the repo), while stating LimMon's implemented status explicitly in all four places.
See **P44**.

**Environment:** the local stack (`make dev-up`) was left **running** (UI http://localhost:5173, API
:8400) so the UX changes can be exercised; `make dev-down` stops it.

### External blockers
- None. Live endpoint + browser automation reachable; exercised on fictional POC data only.

## Post-Phase-4 — multi-date reporting snapshots for trend questions (2026-07-25, decisions P41/P42)

**Why:** the product owner asked for data "as of three different dates" so users can ask how figures
moved over time. An audit showed the platform was only partly time-aware — madrisk exposures had 90
daily dates and marina had 6 quarters, but **LimMon limits, stress results and madrisk intraday were
each a single anchor-date snapshot**, so limit-utilization and stress trends were unanswerable. Where
daily history did exist it was i.i.d. noise around a fixed level, so "the trend" would have been jitter
narrated as signal.

**What changed**
- **Calendar:** `SNAPSHOT_DATES` (`2026-04-30`, `2026-05-31`, `2026-06-30` + anchor `2026-07-01`)
  defined once in `platform/chennai_platform/shared/calendar.py`, imported by `data/canonical/build.py`,
  published as `calendar.snapshot_dates` and manifest `snapshot_dates`. `Registry.validate()` now checks
  snapshots are ascending, all present in the daily calendar, and end at the anchor.
- **Seeds:** stress results and LimMon limits are generated at every snapshot date (312 → 1,248 and
  182 → 728 rows); intraday extended to every snapshot date (144 → 576). Per-counterparty **behaviour
  archetypes** (`STABLE`/`CLIMB`/`DETERIORATE`/`IMPROVE`/`VOLATILE`/`SPIKE_RECOVER`/`STEP`) replace the
  shared drift model — the book now reads 12 rising, 10 falling, 14 flat. Per-day RNG sub-streams make
  the generator robust to date-set changes. Cross-system reconciliation now asserted at **every**
  snapshot date, not just the anchor.
- **Scenarios S18/S19/S20:** NSE utilization trend (78.0 → 81.0 → 85.0 → 87.0, crossing into WARNING),
  limit-breach emergence (NONE → WARNING → BREACH → BREACH), stressed-exposure trend (base moves, uplift
  constant ~48%). Generation fails if their invariants break.
- **LimMon service:** `limits` re-keyed to `PRIMARY KEY (limit_id, as_of_date)`; the loader reads each
  row's own date instead of stamping the anchor. No query change — `db.effective_date()` already did P20.
- **Marina (P42):** period-scoped envelopes report the resolved period's **end date** instead of always
  the anchor; `resolve_period` now selects latest-on-or-before per P20 (it previously fell back to
  *latest*, so a historical request silently got newer data).
- **Agents:** every specialist's system prompt now names the available reporting dates
  (`snapshot_dates_sentence()`), since the "no new tools" decision means the model must know which dates
  it may ask for. The orchestrator's two hard-coded `"2026-07-01"` fallbacks now use the shared constant.
- **Two runtime defects found by the new tests and fixed** — these blocked trend answers regardless of
  the data: `ToolFirstGuard` keyed successes by tool name, so calling one tool once per date kept only
  the last date; `build_standard_result` likewise built claims from the last call only. Both now handle
  repeated calls (one claim round per call, `[as of <date>]` stamped into text when a tool spans dates).
  `_severity_from_claims` took the max across all dates, so an April breach kept a red badge forever —
  now scoped to the latest date present.

**Checks run**
- `pytest tests` → **256 passed** (baseline 237; +9 multi-date contract, +3 trend integration,
  +6 trend runtime, +1 manifest snapshot_dates). 0 skipped.
- UI `vitest` → **28 passed**.
- Seed regeneration **byte-identical** across two runs (P32 preserved).
- **Playwright → 12 passed, 16 failed** — every failure is the same sanitized banner ("The service hit
  an internal error…"), and the API log shows 18 × `RuntimeError: Missing required LLM configuration
  variable(s): OPENAI_API_KEY, OPENAI_MODEL`. The 12 that pass are the ones that never need a model
  answer (initial page, overlays, theme, architecture pane). **Not a regression from this change** —
  the failure occurs at config load, before any request handling.
- **Live smoke (`make gate`) → could not run**, same cause. A sixth turn (**S18 trend**, asserting the
  answer's provenance spans ≥ 2 reporting dates) has been added to `scripts/live_smoke.py` and is ready
  to execute once credentials are available.

### Live verification (executed 2026-07-25, model `gpt-5.4-nano`)

The provider 500s described earlier were **transient** and cleared on retry; both allowed models
(`gpt-5.4-nano`, `gpt-5.4-mini`) returned 200 on re-test. Full live acceptance then ran:

- **`make gate` — 6/6 turns passed**, including the new **S18** turn asserting the answer's
  provenance spans >= 2 reporting dates (it spanned all four). Model named in the report: `gpt-5.4-nano`.
- **Playwright — 28/28 passed** (1.3m), including the a11y specs (zero serious/critical) and the
  keyboard-only flow.
- **Live trend answers verified by hand:** the S18 question returns a per-date table
  (78.01 / 81.01 / 85.01 / 86.99%), `calculate`-derived deltas (+8.98 / +5.98 / +1.98 pp), direction,
  and the OK->WARNING transition; the S19 question correctly concludes the breach was
  "building" (OK -> WARNING -> BREACH) rather than new. Severity reflects the current date only.
- **Logs clean:** no tracebacks, no unhandled errors, no secret-shaped tokens (a `sk-` grep hit was
  the substring in "madri**sk-**credit").

**Two narration-layer defects were found only by these live runs** (the deterministic doubles passed
throughout) and are recorded as **P43**: `_narrate` never received the alias->entity resolution, so the
agent claimed "Goldman Sachs" was absent from data it had just fetched; and `_extract_rows` missed both
the list-of-responses shape and flat single-record responses, leaving the calculator's `rows` empty.
Both fixed and covered by tests. Final counts: **259 pytest + 28 vitest + 28 Playwright**, all green.

### External blockers
- **None.** Earlier in this session the OpenAI API returned HTTP 500 for every authenticated request
  — including `GET /v1/models` and `gpt-4o-mini` — while unauthenticated calls returned a correct 401.
  It resolved on retry with no code change; recorded because it cost a full verification cycle.
- **Environment note:** `.env` was initially absent from this checkout (it lives in the sibling
  original project `/Users/pskaushik/projects/rAIsk/ChennAI/`). The owner added one containing
  `OPENAI_API_KEY`; `OPENAI_MODEL=gpt-5.4-nano` was appended to match the original. The key was
  displayed in the working session, so **rotating it is recommended**.
- **Fixed during this work (was a live risk):** this checkout had **no `.gitignore`**, so the newly
  added `.env` was untracked-but-committable — `git add -A` would have committed a real API key. A
  `.gitignore` (based on the original project's) now covers `.env`, `.venv/`, `__pycache__/`,
  `*.sqlite`, `data/seeds/_out/`, `node_modules/`, `.run/` and Playwright artifacts. Note the
  previously committed `__pycache__/*.pyc` files remain tracked (gitignore does not untrack); they
  can be removed with `git rm -r --cached` at the owner's discretion.

## Post-Phase-4 — documentation accuracy pass (2026-07-25, decision P44)

Documentation-only. **No code, tests, seeds, IDs, `source_system` tokens, tool names, or display
strings changed.** Triggered by a full doc-vs-code audit of the repo.

**Why:** (1) fourteen places in the `CLAUDE.md` tree and in live docstrings had drifted behind the
code — stale prose, not stale behaviour; (2) P40's token-wise rename had swept a production
*governance-framework* acronym in with the limit system, so **D5 and root §9 asserted that limit
monitoring was an unimplemented governance concept** while LimMon runs on 8103 with three gateway
tools and its own agent.

**What changed**
- **Semantic correction (P44):** D5 narrowed to **auth/governance only** (MadAuth JWT, Quill,
  MRM/NAC); the legacy acronym **removed repo-wide** per owner instruction rather than restored; and
  **LimMon's implemented status stated explicitly** in D5, root §9's D5 row, and both affected lines
  of `docs/governance/CLAUDE.md` (which now also instructs `enterprise-concepts-map.md` not to list
  limit monitoring as out of scope). P40 and this file keep their dates/counts; the "flagged for the
  owner" item is closed as resolved.
- **Stale `lms/` directory links** fixed in `agents/CLAUDE.md`, `agents/orchestrator/CLAUDE.md`, and
  `services/CLAUDE.md` (children lists, port line, Phase-3 note). `data/canonical/CLAUDE.md`'s `lms`
  deliberately left — it is the `source_system_id`, a kept data token.
- **Tool counts/scopes brought current (post-P37):** the gateway spec's 13-row table → the full
  **22-row** table with per-tool complete-data notes; the scoping matrix → a table matching
  `AGENT_SCOPES` incl. the tool-level `marina.get_fx_rates` grants; all **six** agent specs' tool
  lists updated, each pointing at `agent.py build_spec().gateway_tool_names` as authoritative. The
  Phase-3 "15 tools" text is retained as historical fact behind an explicit historical note.
- **Live docstrings corrected:** `gateway_app/registry.py` (no longer claims Phase-1 `credit_risk.*`
  only), `api_app/main.py` + `__init__.py` (orchestrator route, not the Phase-1 direct route),
  `orchestrator.py` (two "all 15 tools" claims → count-free), `_runtime/resolver.py` (the deliberate
  P21 coexistence of both resolution paths, not a "Phase-2 stand-in").

**Checks run (all green)**
- `pytest tests` → **259 passed**, 0 skipped, against a live `make dev-up` stack — identical to the
  P43 baseline, confirming the edits are non-functional.
- All five edited Python modules import cleanly; `registry.TOOLS` = 22; `scoped_tools("nse-stress")` = 9.
- Relative-link check across all 50 `CLAUDE.md` files + `docs/**/*.md` → **zero broken internal links**.
- Legacy-acronym grep inside `ChennAI/` → **zero** word-boundary hits (`grep -rnw`; a plain substring
  search still matches unrelated identifiers containing those four letters, e.g. the plural of
  "domain", so the gate is a word-boundary grep).

**Note of record:** the 68 unresolvable links to the six upstream architecture documents are a
**checkout-layout artifact, not link rot** — those files live at `rAIsk/*.md`, one level above the
*original* project, while this checkout is at `rAIsk/gitrepos/ChennAI/`. Root §2/§10 declare them
external and read-only, so they are intentionally left as-is.

### External blockers
- None. API-key rotation is owner-handled and closed.

## Post-Phase-4 — parallel specialist fan-out (P45)

**Date:** 2026-07-26

**Why.** The orchestrator dispatched specialists in a sequential `for` loop whose own comment read
"Sequential — each is independent". Six spec locations claimed parallelism (root `CLAUDE.md` §5
rule 6, `agents/orchestrator/CLAUDE.md` ×4, `agents/CLAUDE.md`, `docs/phase-2-handoff.md`), no ADR
recorded the deviation, and no parallelism test existed despite one being claimed. Alongside it:
no per-specialist timeout, no failure isolation, no concurrency cap.

**What changed**
- **Full asyncio conversion** of the I/O chain: gateway clients (`httpx.AsyncClient`; the stdio
  path's `ThreadPoolExecutor` sync bridge **deleted**), retrieval client, `knowledge_tools.dispatch`,
  the shared runtime loop, all six specialist `answer()`s, every LLM-calling orchestrator helper,
  and the API's `_handle_chat`/endpoints.
- **`get_async_llm_client()`** added beside the sync factory (which stays for Atlatica ingestion).
- **Fan-out** via `asyncio.gather(return_exceptions=True)` — input order preserved, which three
  downstream consumers depend on — bounded by `MAX_CONCURRENT_SPECIALISTS` (4) and
  `asyncio.wait_for(SPECIALIST_TIMEOUT_SECONDS)` (90 s), both env-overridable. The `Semaphore` is
  per-request, never module-level (event-loop affinity).
- **Isolation:** a timed-out/raising specialist becomes `FAILED` with zero claims and one
  limitation; `_merge` returns `PARTIAL` when some domains answered and others didn't. Only the
  exception *type* is user-visible. `CancelledError` is re-raised.
- **`_result_to_chat`** now accepts `PARTIAL` (it branched on `OK`, so `PARTIAL` would have
  silently discarded the grounded answer) and reports `data_quality=PARTIAL`.
- **SSE:** `asyncio.Queue` + `create_task`, and it now **cancels the orchestrator on client
  disconnect** — the old daemon thread could not be cancelled, so Stop left the fan-out running.
- **Progress events:** `agent_running` → `agent_started`/`agent_finished` + a `status` field;
  ordering guarantee weakened to lifecycle invariants. UI folds events into a **set** of in-flight
  specialists (new `src/progress.ts`, extracted so it is unit-testable).
- **`load_agent_module` cached** + `preload_all()` — a prerequisite, since it previously re-ran
  `exec_module` on every call.
- **Tests use `anyio`** (already installed, plugin registered) — no new dependency, `make test`
  unchanged. First `tests/conftest.py` added.

**Checks run (all green)**
- `pytest tests` → **267 passed** (259 pre-existing + 8 new in
  `tests/integration/test_orchestrator_parallel.py`).
- Same suite green under **`-W error::RuntimeWarning`** (the un-awaited-coroutine gate, the highest
  -value guard for this change) and under **`PYTHONASYNCIODEBUG=1`**.
- `npx vitest run` → **41 passed** (+14 for `src/progress.ts`); `npx tsc -b --noEmit` clean.
- **Staged for provability:** the I/O chain was converted to async *while keeping the loop
  sequential*, so all 259 pre-existing tests — including the exact progress-event ordering
  assertion — passed unchanged before any semantics moved.
- **Falsification:** the concurrency test was verified to actually detect serialization —
  `MAX_CONCURRENT_SPECIALISTS=1` fails it with "expected 3 concurrent specialists, saw 1".

**Live verification (2026-07-26, model `gpt-5.4-nano`, `GATEWAY_TRANSPORT=stdio`)**
- `scripts/live_smoke.py` → **6/6 turns passed** (S1, S15, S16, S17, S18, F2).
- **Parallelism proven on the wire:** a cross-domain SSE turn emitted `agent_started(nse-stress)` →
  `agent_started(limmon)` → `agent_finished(limmon)` → `agent_finished(nse-stress)` — both in flight
  before either finished, completion order inverted vs. start order, merged order still routed order.
- **PARTIAL proven against a real dead dependency:** with the `lms` simulator killed, the cross-domain
  turn returned HTTP 200 / `data_quality=PARTIAL`, kept the grounded NSE figures, and named
  `limits.get_status` / LimMon / `UPSTREAM_UNAVAILABLE` in `limitations`. No LimMon figure invented.
- **28 Playwright** specs green; **267 pytest** re-run green after the timeout fix.
- Logs across all nine services: no unhandled exceptions, no secret-shaped tokens.

**One real bug found by the live gate (fixed)**
- A live S18 turn hung ~15.5 min. Root cause was **not** the async conversion: the OpenAI SDK
  defaults to a **600 s per-request timeout**, so a stalled provider call outlasted every budget.
  Fixed by setting `LLM_TIMEOUT_SECONDS` (default **60**) on both client factories.
- Correction to an earlier diagnosis recorded here: the timeout surfacing at 934 s against a 600 s
  deadline was read as a blocked event loop. It is not — `asyncio.wait_for` raises only after the
  inner coroutine finishes cancelling. Re-measured on plain asyncio, uvloop, and under uvicorn:
  **16–22 s**, max event-loop gap 0.24 s. The hang was provider-side and is now bounded.

**Assumptions of record**
- Deferred with reasons in P45: HTTP client pooling (event-loop affinity vs. the process-global
  `_STATE`), persistent stdio MCP sessions (cancel-scope conflict with `wait_for`), intra-specialist
  tool-call parallelism (P41 index-ordering in `results.py`), async memory store.
- `SPECIALIST_TIMEOUT_SECONDS` stays at **90**: the heaviest legitimate turn (S18, ~12 model
  round-trips) measured 16–22 s, so 90 s is ~4× headroom and now sits above the 60 s per-call bound.

### External blockers
- None.

---

## Post-Phase-4 — persistent stdio MCP sessions + lossless tool schemas (P47) — 2026-07-28

Follow-on to an assessment of migrating the agent layer to the OpenAI Agents SDK, which concluded
**do not migrate** (recorded under "Considered and rejected" in the root `CLAUDE.md` §9 and in P47).
Two defects it surfaced were fixed directly instead.

**What changed**
- `agents/_runtime/gateway.py` — `StdioGatewayToolClient` now holds **one persistent MCP session per
  agent identity** instead of spawning a server subprocess inside every `list_tools` and `invoke`.
  A session-owner task holds the anyio context managers so `asyncio.wait_for` cancellation lands on
  the borrower, not the scope owner — which is what made this safe where P45 deferred it. Loop-scoped
  and self-healing; discovery cached per session.
- `mcp/shared-gateway/gateway_app/stdio_server.py` — the correlation ID now arrives **per call** in
  the MCP request's `_meta.correlationId` rather than being read from the process environment.
  Mandatory once a process serves many turns, or every later audit record and envelope would carry
  the first turn's ID. `GATEWAY_CORRELATION_ID` stays as the single-turn fallback.
- `interfaces/api/api_app/main.py` — `create_app()` gains a `lifespan`: warms `_ensure_ready()` and
  `preload_all()` (imported since Phase 4 but never called), and awaits `gateway.aclose()` on
  shutdown. `GatewayToolClient` gains a no-op `aclose()` so both transports close identically.
- `agents/_runtime/loop.py` — `_simplify_schema` copies and normalises rather than rebuilding from a
  two-key allowlist, so validation constraints survive to the model. Verified purely additive across
  all 22 tools; the only recovered fields today are the `limit`/`offset` bounds on
  `credit_risk.list_counterparties` and `stress.list_scenarios`.

`ToolInvocation`, both client signatures and the full error mapping are unchanged, so
`agents/_runtime/loop.py`'s call sites were untouched.

**Gate (2026-07-28, model `gpt-5.4-nano`, `GATEWAY_TRANSPORT=stdio`)**
- **285 pytest** green with the stack up (283 baseline + 2 new regression tests), also green under
  `-W error::RuntimeWarning` with `PYTHONASYNCIODEBUG=1`.
- **41 vitest**, `tsc -b --noEmit` clean, **28 Playwright** specs green, `gen --check` clean.
- `scripts/live_smoke.py` → **6/6 turns** (S1, S15, S16, S17, S18, F2).
- Logs across all services: no unhandled exceptions, no secret-shaped tokens.

**Measured on the running stack**
- 7 tool calls for one agent → **1** server process (was 7); a second agent adds exactly one more.
- Full Playwright suite: **23 tool calls served by 4 sessions across 16 distinct correlation IDs** —
  the ID count is the proof the per-call `_meta` works; the old env scheme would have shown 4.
- 6 sequential tool calls: **3158 ms → 55 ms**, i.e. ~0.52 s of process-spawn overhead per call.
- Zero orphaned `gateway_app.stdio_server` processes after the suite and after `aclose()`.

**Assumptions of record**
- Still deferred from P45: HTTP client pooling, intra-specialist tool-call parallelism (P41
  index-ordering in `results.py`), async memory store. Persistent stdio MCP sessions are now **done**.
- `test_stdio_correlation_id_is_per_call_not_per_session` was self-falsified: with the per-call
  `_meta` removed it fails as intended.

### External blockers
- None.

## Post-Phase-4 — demo sign-in gate, conversation delete, GPT 5.6 Luna (P48–P51) — 2026-08-03

Three product requests. Two of them turned out to need more than the obvious edit.

**What changed**

*F1 — demo sign-in gate (P48).* New `interfaces/analyst-ui/src/session.ts` (`SESSION_KEY`,
`isAuthenticated`, `signIn`, `signOut`), `src/components/LoginScreen.tsx`, and `src/Root.tsx` which
gates `App`. `main.tsx` renders `Root`. Credentials (`test`/`test`) are compared in the browser; the
flag lives in **`sessionStorage`**, so a reload stays signed in and a new tab is gated again. The
screen is deliberately bare: it was built showing the demo credentials and a "not authentication"
note, and the product owner removed both, so what remains is the brand mark, two fields, the submit
button and the fictional-demo disclaimer. The gate's cosmetic nature is recorded in `README.md`,
`interfaces/CLAUDE.md` req 12 and P48; four tests pin that the credentials, the note, and any
pre-filled field stay absent. **Theme ownership moved from `App` to `Root`**: the `data-theme` effect was
inside `App`, which is not mounted behind the gate, so the landing page would have carried no theme at
all and could not be light-theme axe-scanned. Root rule 10 was **narrowed, not repealed** — it now
enumerates what remains forbidden (no IdP, no server session, no token, no per-user partition,
unauthenticated API) and admits only the cosmetic gate.

*F2 — conversation delete (P49).* `ConversationMemory.delete_conversation()` (edges before nodes;
there are no FKs, so that ordering is what prevents edges pointing at removed nodes), new
`ConversationDeleteResponse` contract, `DELETE /api/v1/conversations/{conversation_id}`,
`deleteConversation()` in `api.ts` (fire-and-forget and cannot throw — an unhandled rejection would
break the zero-console-errors assertion in five specs), `App.deleteConversation`, and a two-step
in-row confirm in `Sidebar` with focus on **Cancel**. Delete is disabled while a stream is in flight,
because the in-flight `updateActive` closure captures `active.id` and would silently discard the
answer. `activeId` moves only when the deleted conversation was the active one.

*F3 — `gpt-5.4-mini` → `gpt-5.6-luna` (P50).* Not a one-line swap. Probing the endpoint first showed
`/v1/chat/completions` **refuses function tools** for Luna unless `reasoning_effort="none"` is sent
explicitly — and the error fires even when the parameter is omitted entirely, because Luna's default
effort is non-none (`"low"` fails too). Since every deterministic suite uses a doubled LLM, a bare
allowlist swap would have gone green everywhere and then failed **every specialist** the first time a
user picked Luna. Fixed with `MODEL_CALL_KWARGS` / `model_call_kwargs()` in
`platform/chennai_platform/shared/llm.py`, spread at all **8** `chat.completions.create()` sites.
Migrating the whole layer to `/v1/responses` was considered and rejected (root `CLAUDE.md` §9).

**Two pre-existing defects found and fixed in passing**
- **Light-theme contrast on the shared `.send` button.** Exposed by the new login page: near-white
  `--blue-ink` on `--blue` is **3.48:1**, below AA. Every prior light-theme axe scan ran with the
  composer empty, so Send was `disabled` — and axe skips disabled controls for contrast. New
  `--blue-solid` token (`#0f6f9e` on light, **5.26:1**; unchanged on dark), plus a regression scan in
  `enhancements.spec.ts` that types into the composer first so Send is enabled.
- **`dev_up.sh` always started a duplicate Vite.** It probed the UI on `127.0.0.1` while Vite binds
  the `localhost` name (::1 first on macOS), so every re-run launched a second Vite that died on
  `strictPort: true` and overwrote `.run/analyst-ui.pid` with a dead pid — leaving `dev-down` unable
  to stop the real one. Now probed on `localhost`; `make dev-up` is genuinely idempotent.
- Also fixed per P49: `_lifespan` never called `_STATE["memory"].close()`, despite
  `memory/CLAUDE.md` claiming it did, so the sync libSQL client's thread leaked on every shutdown.

**Checks run (all green unless stated)**
- **313 pytest** with the stack up (285 baseline + 28 new): `test_chat_memory.py` (9 — this
  component's first test file ever), `test_api_conversations.py` (9), `test_model_selection_luna.py`
  (5), 5 added to `test_platform.py`.
- **75 vitest** (41 baseline + 34 new: `session.test.ts`, `LoginScreen.test.tsx`, `Root.test.tsx`,
  `api.test.ts`, and 8 added to `Sidebar.test.tsx`). `tsc -b` clean.
- **41 Playwright** (28 baseline + 13 new: 10 in `login.spec.ts`, plus the delete flow, the
  delete-confirm axe scan, and the enabled-Send contrast scan). `gen-check` clean — `interfaces/api`
  is not a generator source, so no artifact went stale.
- The 28 pre-existing specs kept working via **one** new file, `e2e/fixtures.ts`, which overrides
  Playwright's built-in `page` fixture to seed the session flag: six specs changed by exactly one
  import line each and nothing else.
- Server logs across all ten processes: no unhandled exceptions, no secret-shaped tokens, no
  `OPENAI_API_KEY`.

**Live calls actually executed**
- `make model-check` (new, P51) — both allow-listed models served a plain call **and** a tool call,
  confirmed by the provider's echoed `resp.model`; and the **negative control** passed: Luna's tool
  call without `reasoning_effort="none"` still raises `BadRequestError`, so the shim is load-bearing
  rather than decorative. (Echo is matched by prefix: nano echoes `gpt-5.4-nano-2026-03-17`, Luna
  echoes `gpt-5.6-luna`.)
- `make gate` — **7/7 turns** (S1, S15, S16, S17, S18, F2, and the new Luna turn). On the Luna turn
  `tools_used` came back as `['credit_risk.get_nse', 'limits.get_status']` across
  `['lms', 'madrisk-credit']`: Luna genuinely drove the tool-first loop rather than merely returning
  200.
- **Models actually used:** `gpt-5.4-nano` (the configured default from `.env`) and **`gpt-5.6-luna`**
  for the orchestrator + nse-stress on the final gate turn and throughout the model-pane browser flow.
- Self-falsification executed by hand: removing `**model_call_kwargs(model)` from a single call site
  in `loop.py` makes `test_every_luna_call_sends_reasoning_effort_none` fail, naming the offending
  call. Restored and re-verified green.

**Known flake (pre-existing, not introduced here)**
- The **S18** multi-date trend turn in `make gate` failed once (`covered only ['2026-07-01']`) and
  passed on re-run with two dates. It depends on `gpt-5.4-nano` choosing to query several reporting
  dates, which is model non-determinism in a turn that predates this work. `model_call_kwargs` returns
  `{}` for nano — asserted by `test_models_without_quirks_get_no_extra_kwargs` — so nano's requests
  are byte-identical to before these changes.

**Assumptions of record**
- The gate is cosmetic and must never be cited as a security control. Real authn/authz stays Phase 5+.
- `_extract_facts` uses the configured default model and ignores `agent_models` by design (it is not
  an agent), so "Luna everywhere" is not literally true for that one call.
- Multi-tab resurrection is a known limitation: `localStorage` is shared and the persist effect
  rewrites the whole array, so a second open tab can locally resurrect a deleted conversation. The
  server-side graph stays purged. This already applied to rename and New chat.
- Luna runs with reasoning off. If Luna-with-reasoning is ever required, that means a `/v1/responses`
  path and should be taken as its own phase.

### External blockers
- None.

---

## Post-Phase-4 — Evaluation suite for routing, tool selection and grounding (P52)
**Date:** 2026-08-07 · **Status: COMPLETE**

**Why.** 313 deterministic tests could not answer whether the orchestrator calls the right
sub-agents, whether they call the right tools, whether data comes from the right source system, or
whether the answer invents numbers. Every deterministic test injects a scripted LLM double, and a
double cannot mis-route, mis-select a tool, or hallucinate. Four capabilities the docs asserted
already existed did not exist in code (numeric whitelist, automated self-falsification, refusal
probes, S7–S9 orchestrator tests).

**Built**
- `run_orchestrator(guard_factory=...)` — the single production change, ~4 lines. Every specialist
  already accepted an injectable `guard`; only fan-out turns built them internally. Routing capture
  needed no change at all (`progress` already emits `agent_started`/`agent_finished`).
- `tests/evaluation/`: `scenarios.py` (S7–S9 as data, expectations read from the seed manifest),
  `grading.py` (`NumericWhitelist` + routing/tool/source assertions), `recording.py`
  (`RecordingGuard`, `NoOpGuard`, `EvalTrace`), `doubles.py` (`EvalLLM`, `FabricatingLLM`,
  `FakeGateway` backed by the **real** registry so scope changes cannot pass unnoticed).
- `make eval-fast` / `make eval` / `make eval-live`; `scripts/eval_live.py`; a Claude Code **Stop
  hook** (`.claude/settings.json` → `scripts/eval_hook.sh`) running `make eval-fast gen-check` only
  when `agents/`, `mcp/` or `platform/contracts/` changed.

**Verified**
- **361 pytest passed, 1 skipped** (was 313), `make gen-check` clean, `make gate` unchanged.
- `make eval-fast`: **34 passed, zero skips, no stack**. `EVAL_FAIL_ON_SKIP=1` proven to turn a skip
  into exit 1 — checked against the full suite, which has one intentional skip.
- `make eval-live`: **3/3 turns passed on `gpt-5.4-nano`** — S7/S8/S9 each routed to the expected
  specialists, called the expected tools, reached the expected source systems, carried per-claim
  provenance, and stated no ungrounded figure.
- Hook: exits 0 when clean, **exit 2** with the failing output when `eval-fast` fails.

**Falsification (each check proven to have teeth)**
- Removing `guard=guard_factory(name)` from `_run_one` → **6 eval tests fail**. Restored, green.
- Substituting a real guard where the control injects `NoOpGuard` → the grounding assertion passes,
  so the control's `pytest.raises` would fail. The control also asserts the gateway really saw the
  call, so it cannot pass by the tool simply never running.
- Every whitelist tier asserts the whitelist still rejects invented figures, because the three
  exemptions below widen it and a rich corpus would otherwise ground anything.

**Findings from the first live run (recorded, not smoothed over)**
- Three whitelist false-positive classes were real and are now documented exemptions: **signs**
  (signed P&L reads `$-1.14B`; magnitudes are compared), **digits inside data-supplied labels**
  (`2008 Crisis Replay`, `Rate Shock +300bps`, `~15 min`), and **list counts** (`44 linked issues`).
- The live corpus was originally reconstructed by re-reading each used tool from the gateway. The
  first run disproved it — the model legitimately fetched several reporting periods and the re-read
  guessed one. The live tier now grades the *narrative against the claims*, which is the invariant
  the synthesis prompt actually imposes.
- The S7 fixture originally named the entity by **display name** ("Golden State Securities"), which
  the resolver returns NOT_FOUND for. Per D10 the seeds resolve by *alias* — "Goldman Sachs" →
  `GS_001_NYC` — and `live_smoke.py` words its S1 turn the same way. A fixture bug, not a product bug.
- **A real defect, since fixed — see P53 below.** `nse-stress` recovers from a failed entity
  resolution by calling `credit_risk.list_counterparties`; `limmon` has no equivalent tool and
  cannot. On an unresolvable name limmon returned `OK` with zero claims **and zero limitations**, so
  the turn reported success while contributing nothing. This is the first defect the evaluation
  suite caught, and no existing test could have caught it.

**Not built (recorded, not claimed):** governance refusal probes; a browser eval tier; consolidating
the ~13 duplicated `ScriptedLLM` doubles; lint/typecheck in the hook — root CLAUDE.md §6 requires
formatting and type checking after every component change, but **ruff, mypy, black and flake8 are all
absent from `.venv`** and there is no `lint`/`typecheck` target, so that instruction is presently
unenforceable.

**Lint half closed by P56** (2026-08-10): ruff installed and enforced by a `PostToolUse` hook, with
`make lint`/`format`/`typecheck-ui`. Python type checking remains absent.

### External blockers
- None.

---

## Post-Phase-4 — Failed entity resolution now reports a limitation (P53)
**Date:** 2026-08-07 · **Status: COMPLETE**

**Why.** The first defect the P52 evaluation suite caught. A specialist that could not identify the
entity returned `OK` with zero claims and zero limitations, so a cross-domain answer presented a
"Limit status" section built entirely from MadRisk while LimMon had contributed nothing, with no
PARTIAL quality and no limitation anywhere. Root rule 3 requires the limitation be stated.

**Fixed.** `_execute_tool_call` now records a failed `resolve_counterparty` as a failed
`ToolInvocation` (`ENTITY_NOT_FOUND` / `ENTITY_AMBIGUOUS`, carrying the name), and
`build_standard_result` gives that case its own limitation naming the unresolved name and the system
left with no data. Rationale and the rejected alternative are in **P53**.

**Verified**
- **367 pytest passed, 1 skipped** (was 361), `make gen-check` clean.
- `make eval-fast`: **40 passed, zero skips, no stack** (the new file joins that scope).
- `make gate`: **7/7 unchanged**. `make eval-live`: **3/3 on `gpt-5.4-nano`**.
- **Live, after restarting the stack** (the API runs without `--reload`, so an unrestarted stack
  will still show the old behaviour): the pure-LimMon turn now returns
  `error_state=NO_GROUNDED_DATA` with the limitation as the message; the cross-domain turn now
  returns `data_quality=PARTIAL` with LimMon's limitation attached. Both previously reported success.

**Falsification.** Reverting the fix fails exactly the three behavioural tests in
`tests/evaluation/test_unresolved_entity.py`, while the premise guard ("this name really is
unresolvable"), the recovery test and the off-topic test still pass — the shape a correct regression
test should have.

**Deliberately unchanged.** Recovery (`nse-stress` failing resolution then succeeding via
`list_counterparties`) still returns OK with claims, because the new branch runs only when nothing
was grounded. Greetings and off-topic turns still return a plain OK, because they attempt no
resolution. Both are asserted, not assumed.

### External blockers
- None.

## Post-Phase-4 — Root `CLAUDE.md` trimmed to a map (P54)

Documentation-only. The root canonical index went from 244 to 172 lines: the upstream source-document
pointer list was deleted, the D1–D12 table and the canonical-constants paragraph became pointers to
`docs/architecture/decisions.md` and to the owning component, the 16-step end-to-end acceptance
checklist moved verbatim into `tests/CLAUDE.md`, and the Phase 5+ backlog's two "considered and
rejected" essays were dropped in favour of their ADRs (P47, P50 — both made self-contained first).
Sections renumbered 10 → 9; rule numbers unchanged, and the live `root §N` citations now name the
section instead. Nothing was removed from the repo, only from the root file. Details in **P54**.

### External blockers
- None.

## Post-Phase-4 — "POC" retired from current-facing text (P55)

Documentation, comments, and one schema description. ChennAI is described as a platform everywhere a
reader or a session sees it first — `README.md`, five component `CLAUDE.md` files, the package
docstrings and `pyproject.toml`, the `Makefile` header, the gateway scope comment, `tests/conftest.py`,
and three UI strings (the About footer, the Data Grounding honesty note, the `session.ts` comment).
No disclaimer was weakened: the fictional-data and not-a-security-control statements were rewritten to
keep their full force. Historical entry bodies in this file and in `decisions.md` deliberately keep the
original word; only the two title lines changed. Details in **P55**.

### External blockers
- None.

## Post-Phase-4 — Lint enforcement via ruff + a PostToolUse hook (P56)

Closes the gap P52 recorded against itself: root `CLAUDE.md` §6 required formatting and type checking
after every component change, and no linter, formatter or target existed to do it. `ruff>=0.6` is now
a `dev` extra installed by `make setup`, configured by a **root** `ruff.toml` (ruff resolves config by
walking up from each file, so a config under `platform/` would have governed one tenth of the tree)
with an explicitly pinned rule set — `E4, E7, E9, E402, F, I, B, ASYNC` at line length 100. New
targets: `lint`, `lint-fix`, `format`, `format-check`, `typecheck-ui`. A `PostToolUse` hook
(`scripts/format_hook.sh`) applies ruff's safe fixes to the one edited file and exits 2 with anything
it cannot fix. `ruff format` is deliberately **not** run on save: measured at 99 of 167 files and
~8,728 lines, it would bury real changes and trip the P52 Stop hook's `git status` scoping on pure
whitespace. All 102 findings were cleared — 65 autofixes, 37 by hand, including a dimension guard in
Atlatica's `_cosine`, per-call-site `zip(strict=…)` decisions, five `raise … from` sites in the
gateway, and two async parity tests that had been silently skipping. Two review subagents and an
`/adr` skill were added under `.claude/` in the same change. Verified: `make lint` clean, `make test`
367 passed / 1 skipped / 0 failed with the stack up, `make gen-check` current, `make eval-fast` 40
passed, `make ui-test` 76 passed. No live-model call was made or claimed. Details in **P56**.

### External blockers
- None.

## Phase 5+ backlog (recorded, not scheduled)

Moved here from root `CLAUDE.md` §8 so it stops loading into every session; it is a forward-looking
record, not operative guidance for a change. Tentatively planned, none of it scheduled: per-domain
MCP servers and full stdio-only replacement; a BYOA agent registry and a dedicated RWA-movement
agent; quality-gate infra (CI, coverage floor, load smoke, visual regression, schema-drift
snapshots); the real auth/governance layer; async chat-memory access; infra (Docker, Kafka, Redis,
Kubernetes, cloud) and a dedicated graph DB if scale outgrows libSQL; OpenTelemetry; versioned
contract packaging; chaos-style fault runs and live-LLM adversarial probes; deeper service features;
rate limiting; cross-session user history; a docs site. Options that were assessed and rejected are
recorded in `docs/architecture/decisions.md`.
