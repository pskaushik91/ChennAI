# ChennAI — Phase 4 Handoff

> **STATUS: ✅ ACCEPTED & CLOSED (2026-07-20).** All four workstreams were built and the §8 gate
> passed; see the acceptance report in [`implementation-status.md`](implementation-status.md). This
> document is retained as the historical build brief. Post-Phase-4 addenda: **P39** (Atlatica
> retrieval enrichment) and **P40** (LimMon rebrand + chat UX) in
> [`architecture/decisions.md`](architecture/decisions.md).

A self-contained brief to start a fresh session building Phase 4. Read this, then the root
[`CLAUDE.md`](../CLAUDE.md), then the child `CLAUDE.md` of whatever component you touch.

**Phase-4 theme: data richness, context & accessibility.** Make the data layer richer and more
contextual — multi-currency + FX, an enriched lineage/knowledge universe in Atlatica, and the
matching expansion of the agents' tool surface — plus the UI accessibility audit. The platform
topology (ports, both gateway transports, layering) is **unchanged** in Phase 4.

---

## 0. How to start the Phase 4 session
Open a session in `ChennAI/` and run:
> `/goal Read CLAUDE.md and docs/phase-4-handoff.md, then implement Phase 4 (root §4 steps 20–23)
> and ensure all acceptance criteria are met.`

Everything below is context to make that productive.

---

## 1. Where things stand — Phases 1, 2 & 3 are COMPLETE ✅

The full platform works end-to-end: six simulators (8101–8106) → shared MCP gateway (HTTP 8300 +
stdio, agents run over **stdio MCP**) → six specialists + orchestrator → public API (8400) → chat
UI (5173); Atlatica ingestion (incremental, libSQL) + retrieval (8200) with RAGi semantic search
and AI Variance; per-conversation libSQL memory KG; SSE streaming; per-agent model selection
(nano/mini); multi-conversation sidebar.

Green at Phase-3 acceptance (2026-07-18): **160 pytest + 7 vitest + 12 Playwright**, live smoke
(S1 + cross-domain + F2 clarification) grounded and exact, logs clean. See
[`implementation-status.md`](implementation-status.md) for the full acceptance report.

Phase 4 is a **selected slice of the backlog** chosen in decision **P34** (the rest is the
Phase-5+ backlog, root §4). **No Phase-4 feature code exists yet** — only these specs. The current
manifest covers scenarios S1–S14, F1–F5, V1; Phase 4 adds **S15, S16, S17, V2**.

---

## 2. Binding decisions already made (do not re-litigate)

- **Scope (P34):** exactly the four workstreams in §5. Per-domain MCP servers, stdio-only
  replacement, D1 aliases, BYOA registry, RWA-movement agent, quality-gate infra, governance, and
  cloud/container infra are **Phase 5+** — do not build them.
- **USD stays the reporting/threshold currency (P34/WS1).** Native-currency + FX fields are
  **additive**; no existing contract field is renamed or removed; warn > 85% / breach > 100%
  keep evaluating USD figures, so every Phase-1–3 scenario severity is unchanged.
- **Both gateway transports stay; parity moves to the new tool count (P34/WS3).** New tools are
  added to the ONE shared gateway registry and served over HTTP **and** stdio (parity is by
  construction via the shared execution core). This partially reverses P31 (which froze the
  registry at 15 pending the per-domain split); the split itself remains Phase 5+.
- **Retrieval endpoint contracts are unchanged (P34/WS2).** Enrichment lands as new node/edge
  types, deeper chains, richer aliases, and wider variance coverage behind the same
  search/resolve/detail/lineage/variance API shapes.
- **Topology frozen:** ports 8101–8106, 8200, 8300, 8400, 5173; `GATEWAY_TRANSPORT=stdio` stays
  the agent path in `make dev-up`, HTTP 8300 stays up for tests (P24). No auth (root rule 10), no
  new infrastructure (rule 9).
- **Determinism is non-negotiable:** seeds (incl. FX series and the enriched lineage universe)
  regenerate byte-identically; the expectations manifest is what tests assert against (D11).
- **In-phase decisions start at P35** in [`architecture/decisions.md`](architecture/decisions.md)
  (P1–P34 are taken). Record every material choice (currency set, FX artifact format, final tool
  names, new node-type taxonomy, contrast adjustments…).

---

## 3. Run & verify (current stack)

Single venv at `.venv`, one editable `chennai_platform` package. Key targets (`make help`):
```
make setup      # venv + pip install -e ./platform + npm install (UI)
make seeds      # registry + generate all seeds + load all six DBs
make ingest     # build the Atlatica graph (atlas-lineage must be up)
make dev-up     # six sims → ingestion → retrieval(8200) → gateway(8300) → api(8400) → ui(5173)
make dev-down
make test       # pytest tests  (160 green today) — UI: npx vitest run (7 green)
make gate       # live-LLM smoke (needs .env + stack)
```
Ports: sims **8101–8106**, Atlatica retrieval **8200**, gateway HTTP **8300**, API **8400**, UI
**5173** — all unchanged by Phase 4. Model from `.env` (`OPENAI_MODEL`, currently `gpt-5.4-nano`;
per-agent `gpt-5.4-mini` selectable in the UI). **Treat `.env` as opaque — never print/log its
values.** Browser checks use Playwright (`interfaces/analyst-ui`, `npx playwright test`).

---

## 4. Architecture at a glance — and where Phase 4 touches it

`UI → public API → orchestrator → specialists → MCP gateway (stdio for agents, HTTP for tests) →
REST simulators`; Atlatica retrieval (8200) supplies definitions/entity-resolution/lineage; the
memory KG gives per-conversation context. Layering is strict (root §5.2).

| Layer | Phase-4 change |
|---|---|
| `data/canonical`, `data/seeds` | WS1 currencies + booking currencies + FX series; WS2 enriched lineage universe; manifest S15–S17 + V2 |
| `platform/contracts` | WS1 additive money/FX shapes; WS3 new tool input schemas |
| `services/madrisk-credit`, `lms`, `marina` | WS1 additive currency/FX fields; marina FX-rates surface |
| `services/atlas-lineage` | WS2 enriched universe via seeds (new node/edge *types* as data — no breaking schema change) |
| `knowledge/atlatica` | WS2 ingestion/retrieval/RAGi/variance over the new types, contracts unchanged |
| `mcp/shared-gateway` | WS3 new namespaced tools on both transports; parity at the new count |
| `agents/*` | WS3 extended scopes + prompts; runtime/loop unchanged |
| `interfaces/analyst-ui` | WS4 accessibility fixes; renders FX provenance via existing generic provenance block |
| `interfaces/api`, `memory/` | no change |

---

## 5. Phase 4 workstreams (dependency order: WS1 → WS2 → WS3 → WS4)

Contracts-first ordering applies inside each workstream too: a component must not be built before
the contracts it consumes exist (root §4).

### WS1 — Multi-currency + FX
([data/canonical](../data/canonical/CLAUDE.md), [data/seeds](../data/seeds/CLAUDE.md),
[platform/contracts](../platform/contracts/CLAUDE.md), [services/*](../services/CLAUDE.md))

**Build (steps in order):**
1. **Canonical model** (`data/canonical`): add a currency reference set — USD (base) plus 4–6
   clearly fictional-but-plausible quote currencies (e.g. EUR, GBP, JPY, INR, SGD; final set is a
   P35+ decision). Each currency: ISO-style code, display name, minor units. Assign every
   counterparty a deterministic `booking_currency` derived from its home region in the registry;
   keep a clear majority in USD so Phase-1–3 scenario figures remain the primary path.
2. **Contracts** (`platform/contracts`): additive fields on every money-bearing response model —
   `currency` (booking currency), the native amount alongside the existing `*_usd` field,
   `fx_rate_used`, `fx_as_of` (null/omitted for USD-booked records); a new `FxRate` record +
   FX-rates response model; manifest models extended for S15/S16. **No renames, no removals.**
3. **Seeds** (`data/seeds`): a deterministic daily FX mid-rate series per quote currency vs USD
   across the 90-day window plus the 4–6 quarterly anchors (smooth deterministic walk seeded from
   the currency code — same style as existing generators). Every money row stores native, rate,
   and USD **at seed time** so `usd == round(native × rate_as_of, 2)` holds exactly (no float
   drift at read time). Engineer the S16 crossing: one counterparty whose USD utilization moves
   from < 100% to > 100% between two dates purely from the FX move. Extend the consistency
   checker + expectations manifest (S15: a non-USD counterparty with native + USD + rate; S16:
   the FX-driven breach with both dates and rates). Keep `generated_at` anchored (P32) so
   regeneration stays **byte-identical**.
4. **Services**: madrisk-credit, lms, and marina loaders/responses carry the additive fields;
   marina adds the FX reporting surface — `GET /api/v1/fx/rates` (list + filter by quote currency
   and `as_of`, latest-on-or-before semantics per P20, standard envelope + correlation ID).
5. **Response-layer formatting** (`platform/shared` formatting helpers + agent narration): when a
   record is non-USD, present native + USD + rate + FX as-of (e.g. "€1.21B (≈ $1.31B @ 1.0842,
   FX as-of 2026-07-01)"); the `calculate` tool remains the path for any conversion arithmetic
   (P11 — no LLM mental math).

**Tests:**
- Contract: new fields validate on all three services' responses; FX endpoint shape/envelope;
  as-of resolution (latest-on-or-before); unknown currency / out-of-range date → typed error
  envelope; **additive-only proof** — the entire existing contract suite passes unmodified.
- Seed invariants: exact `usd == round(native × rate, 2)` for every money row across all
  services; S16 crossing property (below breach at date A, above at date B, driven by rate);
  booking-currency distribution matches the canonical assignment; regeneration byte-identical
  (run twice, hash-compare — extend the existing determinism test).
- Manifest-driven: S15 and S16 asserted end-to-end through service HTTP APIs (never SQLite).
- Evaluation (LLM double): a cross-currency question produces a grounded answer whose native,
  USD, and rate figures match the manifest; severity for S16 computed in code from USD values.

**Acceptance (WS1):**
- Every money-bearing API response carries currency + native + USD + FX provenance; USD-booked
  records are explicitly USD.
- `make seeds` deterministic (byte-identical ×2) including FX; consistency checker green.
- S15/S16 in the manifest and asserted green; S1/S2 severities **unchanged** vs Phase 3.
- FX endpoint live and contract-tested; full prior pytest baseline still green.

### WS2 — Contextual data enrichment + Atlatica/lineage upgrades
([data/seeds](../data/seeds/CLAUDE.md), [services/atlas-lineage](../services/atlas-lineage/CLAUDE.md),
[knowledge/atlatica](../knowledge/atlatica/CLAUDE.md))

**Build (steps in order):**
1. **Enriched lineage universe** (`data/seeds` → atlas-lineage artifact; additive data only, no
   breaking schema change — new `type` values, not new tables): new node types **desk**,
   **document**, **currency**, **fx_feed**; new edges — desk → business line and desk → the
   systems it books through; document → the concepts/systems it describes (drawn from the S14
   work-management documents so the two systems stay consistent); **FX Rates Feed → FX
   Conversion → (existing) Netting → MadRisk Credit → NSE metric** so at least one lineage chain
   is ≥ 4 hops and the WS1 FX data has real lineage; intraday-snapshot and limit-audit concepts
   attached to their metrics.
2. **Aliases & context:** richer alias sets for entity resolution (desk short codes, document
   titles, currency codes/names) — extend the D10-style alias pattern; ownership metadata on new
   nodes.
3. **Ingestion** (`knowledge/atlatica/ingestion`): map the new node/edge types; both the
   incremental (default) and `--full` paths handle them; **delta ≡ full re-proven** on the
   enriched graph (content-dump equality, P27).
4. **Retrieval** (`knowledge/atlatica/retrieval`): concept search / entity resolve / concept
   detail / lineage traversal return the new types through the **unchanged** endpoint contracts;
   recursive-CTE traversal verified to the new ≥ 4-hop depth; RAGi embeddings cover new concept
   text (lexical fallback intact, P26).
5. **AI Variance:** extend the rules to the new types (e.g. document with no owner →
   MISSING_OWNER; stale `fx_feed` refresh date → STALE; orphan desk edge → ORPHAN_LINEAGE) and
   seed **V2** anomalies over the new node types (V1 stays intact); manifest records them.
6. **Scenario S17** (manifest): a lineage-grounded contextual question — e.g. "where does the FX
   rate used in NSE reporting come from, and which desk/documents cover it" — with the expected
   chain, owning desk, and related document recorded so tests and the live gate can assert it.

**Tests:**
- Ingestion round-trip: node/edge counts per new type match the artifact; idempotency; delta ≡
  full on the enriched graph; libSQL store unchanged behaviourally.
- Retrieval: existing endpoint tests pass **unmodified** (contracts unchanged); new-type search,
  resolve (alias → canonical, incl. desk codes + document titles), concept detail with new
  relations; lineage traversal returns the full ≥ 4-hop FX chain in order.
- Variance: V1 (all four Phase-3 anomalies) still surfaced; V2 anomalies surfaced with correct
  flags; no false positives on clean new nodes.
- RAGi: paraphrase recall over new concepts beats lexical (deterministic stub embedder); lexical
  fallback asserted on embedder error.
- Manifest-driven: S17 chain asserted through the retrieval API (never the graph store directly).

**Acceptance (WS2):**
- Graph carries the enriched universe (all new types present with expected counts); retrieval
  answers S17 deterministically with the full chain; endpoint contracts byte-compatible.
- Incremental ≡ full holds on the enriched graph; variance covers old + new types (V1 + V2).
- Existing Atlatica + retrieval suites green unmodified.

### WS3 — Agent tool-surface expansion
([platform/contracts](../platform/contracts/CLAUDE.md),
[mcp/shared-gateway](../mcp/shared-gateway/CLAUDE.md), [agents/*](../agents/CLAUDE.md))

**Build (steps in order):**
1. **Contracts:** input models for each new tool (validated at the gateway on both transports).
2. **Gateway registry** (`gateway_app/registry.py` + shared `invoke.py` core): promote the
   enriched surfaces to namespaced tools — proposed names (final names are a P35+ decision;
   keep the `domain.verb_noun` convention):
   `credit_risk.get_intraday` (S10 snapshots) · `limits.get_limit_audit` (S12 chains +
   temporary/pending states) · `marina.get_desk_rwa` (S13 desk rollups) · `marina.run_query`
   (bounded, read-only, whitelisted Snowflake-style query) · `marina.get_fx_rates` (WS1) ·
   `work.list_documents` + `work.get_document` (S14 documents + comments). Registry grows ~15 →
   ~22; both transports serve the same registry by construction. Tool descriptions follow the
   grounding standard (purpose, complete-data semantics, as-of behaviour, error modes).
3. **Complete-data rule (P11) per tool:** list/rollup tools return the **complete** relevant set
   (all desks, all audit entries for a limit, all documents) — never truncated or pre-ranked;
   `marina.run_query` is read-only with a validated, bounded surface (no free-form SQL
   passthrough; whitelist of selectable fields/filters — record the exact mechanism as P35+).
4. **Scoping matrix:** nse-stress += `credit_risk.get_intraday`, `marina.get_fx_rates`; lms +=
   `limits.get_limit_audit`, `marina.get_fx_rates`; capital-rwa += `marina.get_desk_rwa`,
   `marina.run_query`, `marina.get_fx_rates`; gsst-hvar += `marina.get_desk_rwa`,
   `marina.get_fx_rates`; jira += `work.list_documents`, `work.get_document`; release-notes +=
   `work.list_documents`, `work.get_document`. Orchestrator keeps `*` — its capability manifest
   (P33) picks the new tools up automatically.
5. **Agent prompts:** each specialist's prompt names its new tools and when to reach for them
   (intraday vs daily, audit history vs current limit, desk vs total, document lookups);
   severity/classification stays code-computed; `calculate` stays the arithmetic path.
6. **UI:** no changes required — provenance renders `tools_used` generically.

**Tests:**
- Discovery on **both** transports lists the identical expanded registry (count + names +
  descriptions).
- Per-new-tool contract tests over HTTP: shape, envelope, as-of semantics, typed errors,
  complete-data property (e.g. `marina.get_desk_rwa` returns ALL 14 desks; rollups reconcile to
  the S13 manifest totals; `work.get_document` includes all its comments).
- **HTTP↔stdio parity for every tool including the new ones** (byte-identical payloads, same
  correlation ID — extend the existing parity matrix test).
- Scoping: an agent without a new tool's scope is denied over both transports; each extended
  agent can invoke its new tools.
- `marina.run_query` bounds: disallowed field/filter/verb rejected with a typed validation error.
- Evaluation (LLM double): one grounded Q&A per new tool family — intraday move, limit-audit
  history, desk-level RWA, document lookup — with the new tool in `tools_used` and figures exact
  vs manifest; a tool-unavailable turn still reports an honest limitation (no fabrication).

**Acceptance (WS3):**
- Expanded registry live on both transports with full parity at the new count; scope matrix
  enforced; P31 partial reversal recorded in `decisions.md`.
- Every new tool exercised end-to-end by its owning specialist(s) with grounded, provenance-
  carrying answers; complete-data rule verified per tool.
- All Phase-3 gateway/agent suites green (15 original tools untouched in name and shape).

### WS4 — UI accessibility
([interfaces/analyst-ui](../interfaces/analyst-ui/CLAUDE.md))

**Build (steps in order):**
1. Add `@axe-core/playwright` (dev-dependency) and an `a11y.spec.ts` auditing these states:
   initial page · grounded answer with provenance + severity badges · streaming in progress ·
   model pane open · sidebar with multiple conversations (switch/rename) · clarification/
   limitation message.
2. Fix findings, expected areas: semantic landmarks/roles (`header`/`main`/`nav`; message list as
   a labeled log region); **aria-live="polite"** on the message log so streamed stages/answers
   are announced; accessible names/labels on every control (composer, send, New chat, model
   selects, sidebar items, rename); focus management (composer focused on New chat; focus moves
   into the model pane on open, returns on close, Esc closes; visible focus rings styled within
   the brand palette); WCAG-AA contrast — adjust gray/amber tints if needed while staying inside
   root rule 12 (no gradients, no purple backgrounds, no gradient buttons, no single-side accent
   borders); `prefers-reduced-motion` respected for streaming/transition animations.
3. Keyboard-only flow: Tab/Shift-Tab/Enter/arrows/Esc must suffice to — send an S1 question, read
   the answer, open the model pane and set one agent to `gpt-5.4-mini`, create + switch + rename
   a conversation, and start a New chat.

**Tests:**
- `a11y.spec.ts`: axe scan per audited state → **zero serious or critical violations** (fail the
  suite otherwise).
- Keyboard-only Playwright spec driving the full flow above with no mouse events; focus
  assertions at each step (incl. focus return from the model pane).
- All 12 existing Playwright flows still pass (markup changes must not break selectors or the
  brand look); vitest component tests still pass.

**Acceptance (WS4):**
- Zero serious/critical axe violations across all audited states; moderate/minor findings triaged
  (fixed or explicitly recorded with rationale in `decisions.md`).
- Full keyboard operability of the flow above; visible focus indicators; streaming announced via
  aria-live; reduced motion respected.
- Brand look & feel preserved (root rule 12) — verified in the browser, and zero console errors.

---

## 6. Binding rules Phase 4 MUST follow (unchanged)

Contracts-first; tool-first + complete data (P11); LLM-side analysis via the shared `calculate`
tool; code-computed classifications + LLM insight on top; natural conversation + gentle nudge
(orchestrator owns the conversation, P33); provenance everywhere (now including FX provenance on
converted figures); Atlatica is context, not data (root §5.5 — live figures never come from the
graph); strict layering (root §5.2); schema validation on every REST/MCP response; read-only, no
advice; prefer popular, well-supported libraries; brand palette + no "AI-slop" tells; `.env`
opaque, no secrets anywhere; never claim live acceptance with a mock (root §6).

---

## 7. Conventions & gotchas (carried from Phases 1–3)

- **Unique Python package per app (P5):** `<name>_app`; new modules follow suit.
- **libSQL on Python 3.14 (P12/P25):** `libsql-client` (`create_client_sync(url="file:…")`);
  call `.close()` in scripts/tests.
- **as-of semantics (P20):** latest-on-or-before resolution — apply to FX rates too.
- **Seeds are the contract:** deterministic, manifest-asserted; never pin source-doc figures
  (D9/D11); `generated_at` derives from the anchor date (P32) — keep byte-identical regeneration.
- **stdio MCP client:** runs its session on a worker-thread event loop when called from async
  FastAPI; the MCP SDK pre-validates tool arguments against the declared input schema — new WS3
  tools get the same `VALIDATION_ERROR` mapping (see Phase-3 notes in `implementation-status.md`).
- **Model realities:** `gpt-5.4-nano` is weak at mental math — route all arithmetic (incl. FX
  conversion checks) through `calculate`; give agents complete datasets.
- **Tests split:** `tests/contract/*` self-contained (TestClient over seeded DBs);
  `tests/integration/*` need `make dev-up` and skip cleanly if the stack is unreachable.
- **Terminology (P30):** RAGi is the semantic-retrieval name; never reintroduce legacy vector-RAG
  or auth-gateway codenames inside `ChennAI/` (grep gate).

---

## 8. Overall Phase 4 end-to-end acceptance (root §8 analogue)

### 8a. Overall e2e test additions (beyond the per-WS tests in §5)
- **`tests/integration/test_phase4_e2e.py`** (needs `make dev-up`; skips cleanly if down):
  S15 cross-currency record fetched through the gateway tool carries native + USD + rate and
  reconciles exactly; S16 severity flips across its two dates via USD figures; S17 lineage chain
  returned in full through the retrieval API; one new-tool round-trip per domain over **both**
  transports with byte-identical payloads; a no-LLM grounding spot-check that desk RWA rollups
  sum to the marina totals.
- **`interfaces/analyst-ui/e2e/phase4.spec.ts`** (live stack + live LLM): a cross-currency
  question renders native + USD + FX provenance in the provenance block; a lineage-grounded S17
  question renders the chain/context traceably; plus the WS4 `a11y.spec.ts` axe states and the
  keyboard-only flow.
- **`make gate` (live smoke) extended to five turns:** S1 regression (grounded WARNING +
  provenance, unchanged) · S15 cross-currency (native + USD + rate + FX as-of, exact vs manifest)
  · S16 FX-driven breach (severity BREACH from code, FX explanation in prose) · S17
  lineage-grounded context (chain + owning desk + document, traceable to atlatica + source
  systems) · one honest-limitation turn (no fabricated figure). The report must name the model
  actually used.

### 8b. Overall acceptance criteria — ALL must pass before declaring Phase 4 complete
1. `make seeds` builds the enriched dataset (FX + lineage universe); consistency checker + the
   expanded manifest (S1–S17, F1–F5, V1–V2) green; regeneration **byte-identical** (hash-verified
   twice + the determinism test).
2. `make dev-up` starts the full stack on the **unchanged topology** (sims 8101–8106 → ingestion
   → retrieval 8200 → gateway 8300 → API 8400 with agents on stdio MCP → UI 5173); all `/health`
   + `/ready` green.
3. `pytest tests` green — the full Phase-3 baseline (160) **plus** all new WS1–WS3 tests, none
   skipped except documented external blockers; `npx vitest run` green.
4. **WS1 accepted:** additive currency/FX fields everywhere, FX endpoint live, S15/S16 green,
   S1/S2 severities unchanged.
5. **WS2 accepted:** enriched graph ingested (delta ≡ full), S17 deterministic through unchanged
   retrieval contracts, variance V1 + V2 surfaced, RAGi recall holds.
6. **WS3 accepted:** expanded registry with HTTP↔stdio parity at the new count, scoping enforced,
   every new tool exercised end-to-end grounded.
7. **WS4 accepted:** zero serious/critical axe violations, full keyboard operability, brand look
   preserved.
8. **Live smoke** (`make gate`, configured model, real calls — mocks are not acceptance): all
   five turns of §8a grounded with correct provenance; the report names the model used.
9. **Browser (Playwright, live stack):** all 12 Phase-3 flows still pass, plus `phase4.spec.ts`,
   `a11y.spec.ts`, and the keyboard-only flow; **zero console errors**; no secret-shaped tokens
   or raw payloads on any page.
10. Logs clean across `.run/*.log`: no unhandled tracebacks, no `OPENAI_API_KEY` or other
    secret-shaped tokens; the **P30 terminology grep gate** still returns zero inside `ChennAI/`.
11. `docs/implementation-status.md` updated with a Phase-4 acceptance report that distinguishes:
    checks that passed · live-model calls actually executed · browser flows actually executed ·
    known external blockers; new decisions (P35+) recorded in `decisions.md`; touched component
    `CLAUDE.md` files updated to reflect what was actually built.
12. Local test processes stopped cleanly unless the user asked for a running environment.
    **Do not report Phase 4 complete if any required check has not run or has failed.**

---

## 9. Decision log — read before changing shared things

`docs/architecture/decisions.md`: D1–D12 + P1–P34. Most load-bearing for Phase 4: **P34** (this
scope; USD reporting currency; parity at the new tool count; Phase-5+ deferrals), **P31** (being
partially reversed — read it), **P11** (complete data + `calculate`), **P20** (as-of semantics),
**P24** (dual transport), **P25–P27** (libSQL graph, RAGi, incremental ingest), **P32**
(deterministic manifest), **P33** (orchestrator owns the conversation). Log new material
decisions as **P35+**.

---

## 10. Phase 5+ backlog (deferred — do NOT build in Phase 4)

Per-domain MCP servers + full stdio-only replacement + D1 compatibility aliases + per-domain
credentials/audit; BYOA agent registry + a dedicated RWA-movement agent (D12); quality-gate infra
(CI, coverage floor, load smoke, visual regression, OpenAPI schema-drift snapshots); the D5
governance layer (MadAuth JWT, Quill, MRM/NAC — would amend root rule 10); infra (Docker, Kafka,
Redis, Kubernetes, cloud); a dedicated graph DB (Neo4j) if scale outgrows libSQL; OpenTelemetry;
versioned contract packaging; chaos-style fault runs + live-LLM adversarial probes; service
feature depth (four-eyes limit workflow, live user-authored stress runs, worklogs/edit history,
tick-level feeds, position-level attribution, multi-release publishing, counterparty-level RWA
drill-down, learned retrieval ranking, streaming ingestion); rate limiting / authn; cross-session
user history; docs site.
