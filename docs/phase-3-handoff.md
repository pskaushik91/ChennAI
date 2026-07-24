# ChennAI — Phase 3 Handoff

> ✅ **PHASE 3 IS COMPLETE (accepted 2026-07-18).** This brief is retained for historical context.
> Current status and the Phase-3 acceptance report live in
> [`implementation-status.md`](implementation-status.md); decisions are P24–P33 in
> [`architecture/decisions.md`](architecture/decisions.md). Phase 4 is specced in
> [`phase-4-handoff.md`](phase-4-handoff.md). Everything below described the work to be done and
> has been delivered. (Historical note: "Phase 4+" below refers to the pre-P34 backlog, since
> re-partitioned into Phase 4 and Phase 5+ — see root §4.)

A self-contained brief to start a fresh session building Phase 3. Read this, then the root
[`CLAUDE.md`](../CLAUDE.md), then the child `CLAUDE.md` of whatever component you touch.

---

## 0. How to start the Phase 3 session
Open a session in `ChennAI/` and run:
> `/goal Read CLAUDE.md and docs/phase-3-handoff.md, then implement Phase 3 (root §4 steps 15–19) and
> ensure all acceptance criteria are met.`

Everything below is context to make that productive.

---

## 1. Where things stand — Phases 1 & 2 are COMPLETE ✅
The full platform works end-to-end (six simulators → gateway → six specialists + orchestrator → API →
chat UI; Atlatica ingestion + retrieval; per-conversation memory). Green: **85 pytest + 8 Playwright**,
live smoke (S1 + cross-domain + F2) exact/grounded, logs clean. See
[`implementation-status.md`](implementation-status.md) for the Phase-2 acceptance report.

Phase 3 is a **selected slice of the backlog** (the rest is Phase 4+, listed in root §4). **No Phase-3
feature code exists yet** — only these specs. Design decisions are **P24–P30** in
[`architecture/decisions.md`](architecture/decisions.md).

---

## 2. Two binding decisions already made (do not re-litigate)
- **MCP transport (P24):** add a **stdio (JSON-RPC) MCP server** on the *same shared gateway* as the
  agent path in the running stack, and **keep the HTTP tool surface** so the deterministic contract
  tests are unchanged. Transport is env-selected (`GATEWAY_TRANSPORT=stdio|http`, default `http`). Full
  stdio-only replacement and the per-domain MCP-server split are **Phase 4+**.
- **Per-agent model selection (P29):** **per-session, sent from the UI** — a request-scoped
  `agent_models` map validated against the allowlist `{gpt-5.4-nano, gpt-5.4-mini}`; **not** persisted
  server-side; resets on New chat.
- **Terminology (P30):** the vector-RAG capability is named **`RAGi`** and the legacy auth-gateway
  codename has been removed from `ChennAI/`; keep it that way. The read-only upstream source docs
  (outside `ChennAI/`) still use the original terms — do not edit them.

---

## 3. Run & verify (current stack)
Single venv at `.venv`, one editable `chennai_platform` package. Key targets (`make help`):
```
make setup      # venv + pip install -e ./platform + npm install (UI)
make seeds      # registry + generate all seeds + load all six DBs
make ingest     # build the Atlatica graph (atlas-lineage must be up)
make dev-up     # six sims → ingestion → retrieval(8200) → gateway(8300) → api(8400) → ui(5173)
make dev-down
make test       # pytest tests  (85 green today)
make gate       # live-LLM smoke (needs .env + stack)
```
Ports: sims **8101–8106**, Atlatica retrieval **8200**, gateway **8300**, API **8400**, UI **5173**.
Model from `.env` (`OPENAI_MODEL`). **Treat `.env` as opaque — never print/log its values.** Browser
checks use Playwright (`interfaces/analyst-ui`, `npx playwright test`).

---

## 4. Architecture at a glance
`UI → public API → orchestrator → specialist agents → MCP gateway → REST simulators`; Atlatica
retrieval (8200) is consulted for definitions/entity-resolution/lineage; the memory KG gives
per-conversation context. Layering is strict (root §5.2): agents talk only to the gateway (data) and
the retrieval API (meaning); the UI talks only to the public API.

---

## 5. Phase 3 workstreams (dependency order) — Build / Tests / Acceptance
Full per-component detail lives in each `CLAUDE.md`'s new **"Phase 3"** block. Recommended order:
**WS4 → WS2 → WS1 → WS3 → WS5.**

### WS4 — Data realism & scale ([data/*](../data/CLAUDE.md), [services/*](../services/CLAUDE.md))
- **Build:** larger entity universe + deeper time series; **AI-variance anomaly seeds**; and richer
  per-system data — madrisk **PFE/mark-to-market + intraday**; stress **parameterized shock computation
  + scenario authoring**; lms **temporary/pending limits + change-audit history**; marina **desk-level
  RWA + a Snowflake-style query surface**; atlas-lineage **AI-variance inputs**; work **Confluence-style
  documents + comments**.
- **Tests:** consistency invariants (reconciliations, rollups at every level, audit-trail integrity)
  extended; new-endpoint/field contract tests; expanded manifest; byte-identical regeneration.
- **Acceptance:** deterministic enriched dataset, all invariants green, new surfaces validate via HTTP,
  AI-variance seeds present and detectable by WS2.

### WS2 — Atlatica: libSQL + RAGi + AI Variance + incremental ([knowledge/atlatica](../knowledge/atlatica/CLAUDE.md))
- **Build (all behind the unchanged retrieval API):** swap `graph_store.py` to **libSQL** (mirror
  `memory/store.py`, P25); add **RAGi** embeddings/semantic search on top of the lexical fallback (P26,
  optional `OPENAI_EMBED_MODEL`); add **AI Variance** flags (STALE/low-completeness/missing-owner/orphan
  lineage); add **incremental ingestion** (delta upsert; `--full` keeps rebuild, P27).
- **Tests:** paraphrase recall beats lexical with deterministic fallback asserted; variance surfaces ≥1
  seeded anomaly; incremental ≡ full rebuild and faster; existing retrieval behaviour tests pass on
  libSQL.
- **Acceptance:** existing endpoint contracts unchanged; semantic recall improved; variance works;
  incremental equivalent to full; graph on libSQL.

### WS1 — Real MCP transport ([mcp/shared-gateway](../mcp/shared-gateway/CLAUDE.md), [agents/](../agents/CLAUDE.md))
- **Build:** wrap `gateway_app/registry.py` in a **stdio MCP server** (official `mcp` SDK) with the same
  15 tools/descriptions/scoping/errors; add a **stdio MCP client** path to `agents/_runtime/gateway.py`
  (env-selected); keep the HTTP surface (P24).
- **Tests:** `tests/contract/test_mcp_stdio.py` — discovery + per-tool invoke + scope-denied over MCP;
  **HTTP↔stdio parity** per tool; existing HTTP contract suite unchanged.
- **Acceptance:** with `GATEWAY_TRANSPORT=stdio`, all specialists drive tools over stdio MCP end-to-end
  (S1/S2/cross-domain unchanged); HTTP suite still green; scope guard + namespacing preserved.

### WS3 — Streaming + LLM routing ([interfaces/api](../interfaces/api/CLAUDE.md), [agents/orchestrator](../agents/orchestrator/CLAUDE.md))
- **Build:** an SSE endpoint emitting `classifying → resolving_entities → agent_running:<name> →
  synthesizing → final` via an orchestrator progress callback (non-streaming stays the fallback); an
  **LLM classifier** used only when deterministic routing is ambiguous/zero-match/cross-domain (P28).
- **Tests:** SSE ordered events then final payload (LLM double); LLM classifier routes ambiguous turns
  and falls back to deterministic on error; non-streaming unchanged.
- **Acceptance:** live progress in the UI; better routing on hard turns; fallback intact.

### WS5 — UI polish + per-agent model selector ([interfaces/analyst-ui](../interfaces/analyst-ui/CLAUDE.md))
- **Build:** streaming render of the SSE stream; conversation-history persistence + a **multi-conversation
  session sidebar**; a **model pane** listing the orchestrator + 6 specialists and letting the user pick
  **nano/mini per agent**, sent per request as `agent_models` (P29). Contract/config: add
  `ChatRequest.agent_models` + `ALLOWED_MODELS` allowlist; API validates + threads through; orchestrator
  + runtime apply the per-agent model.
- **Tests:** API rejects a disallowed model (`VALIDATION_ERROR`); per-agent model reaches the right
  agent; component tests for pane + sidebar; Playwright: set an agent to `mini`, verify the request
  carried it and the API honored it; streaming renders progressively; all Phase-2 flows still pass.
- **Acceptance:** model pane + per-agent selection work per session; disallowed models rejected; sidebar
  + history function; streaming live; brand look & feel preserved (root rule 12).

---

## 6. Binding rules Phase 3 MUST follow (unchanged from Phase 2)
Contracts-first; tool-first + complete data (P11); LLM-side analysis via the shared `calculate` tool;
code-computed classifications + LLM insight; natural conversation + gentle nudge; provenance everywhere;
prefer popular libraries; brand palette + no "AI-slop" tells; read-only, no advice; `.env` opaque, no
secrets anywhere. New Phase-3 rules: **RAGi stays deterministic-capable (lexical fallback)**; **stdio MCP
must preserve tool parity + scoping**; **per-agent model must never leak `.env`/keys and is validated
against the allowlist**.

---

## 7. Conventions & gotchas (carried from Phase 2)
- **Unique Python package per app (P5):** `<name>_app`; new modules follow suit.
- **libSQL on Python 3.14 (P12):** use `libsql-client` (`create_client_sync(url="file:…")`); call
  `.close()` in scripts/tests. Reuse this for the WS2 graph swap.
- **as-of semantics (P20):** services resolve a requested date/period to the latest on-or-before; keep
  this when adding intraday/temporal data.
- **Seeds are the contract:** deterministic; the expectations manifest is what tests assert against —
  never pin source-doc figures. Extend it for WS4.
- **Model is `gpt-5.4-nano` by default:** weak at mental math → keep routing arithmetic through
  `calculate`; keep giving agents the complete dataset. Phase 3 lets the user pick `mini` per agent.
- **Tests split:** `tests/contract/*` self-contained (TestClient over seeded DBs); `tests/integration/*`
  need `make dev-up` and skip cleanly if unreachable.

---

## 8. Overall Phase 3 end-to-end acceptance (root §8 analogue)
1. `make seeds` builds the **enriched** deterministic dataset; consistency checker + expanded manifest
   green; byte-identical regeneration.
2. `make dev-up` starts the full stack incl. the **stdio MCP server** and the **libSQL** Atlatica graph;
   all `/health` + `/ready` green.
3. `pytest tests` green — existing suites **plus** the new WS1–WS5 tests.
4. **MCP:** agents drive tools over **stdio MCP** end-to-end (S1/S2/cross-domain unchanged); HTTP↔stdio
   parity holds; scope guard preserved.
5. **Atlatica:** semantic (RAGi) search beats lexical on paraphrase recall; AI-variance surfaces the
   seeded anomalies; incremental ingest ≡ full rebuild; graph on libSQL.
6. **Streaming + routing:** SSE emits the ordered progress events then the grounded answer; LLM
   classifier handles ambiguous/cross-domain; non-streaming fallback intact.
7. **Live smoke** (configured model): S1 + one cross-domain + one limitation, grounded with provenance.
8. **Browser (Playwright, live):** model pane lists orchestrator + 6 agents and applies per-agent
   nano/mini selection; disallowed model rejected; multi-conversation sidebar + history persistence;
   streaming renders progressively; **all Phase-2 flows still pass**; zero console errors; no secrets/
   raw payloads.
9. Logs clean (no secrets, no unhandled tracebacks); the **P30 terminology grep gate** passes (no
   legacy retrieval/auth-gateway codenames remain in `ChennAI/`); processes stopped cleanly unless a
   running env was requested.
10. The acceptance report distinguishes: passed checks · live calls executed · browser flows executed ·
    external blockers.

---

## 9. Decision log — read before changing shared things
`docs/architecture/decisions.md`: D1–D12 + P1–P30. Most load-bearing for Phase 3: **P24** (MCP dual
transport), **P25** (libSQL graph), **P26** (RAGi on lexical fallback), **P27** (incremental ingest),
**P28** (SSE + LLM routing), **P29** (per-agent per-session model selection), **P30** (RAGi
terminology standardization). Log new material decisions there.
