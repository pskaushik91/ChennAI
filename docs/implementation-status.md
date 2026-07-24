# ChennAI POC — Implementation Status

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

**Why:** (1) rebrand the limit system "LMS/OMAI" → **"LimMon"**; (2) a finished answer auto-scrolled to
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
(no tracebacks; no secret-shaped tokens). Final grep gate: no user-facing or symbol-name `LMS`/`OMAI`
remains — only the intentionally-kept data tokens/handles.

**Flagged for the owner:** the governance term **"OMAI"** in decision **D5** (MadAuth JWT / Quill / OMAI
/ MRM/NAC) and the governance docs — a production *governance-framework* name, not the limit system —
was also renamed to "LimMon" per the literal instruction; those ~4 mentions can be reverted independently
if that was unintended.

**Environment:** the local stack (`make dev-up`) was left **running** (UI http://localhost:5173, API
:8400) so the UX changes can be exercised; `make dev-down` stops it.

### External blockers
- None. Live endpoint + browser automation reachable; exercised on fictional POC data only.
