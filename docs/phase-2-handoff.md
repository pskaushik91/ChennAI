# ChennAI — Phase 2 Handoff

> ✅ **PHASE 2 IS COMPLETE (2026-07-17).** This brief is retained for historical context. Current
> status and the final acceptance report live in [`implementation-status.md`](implementation-status.md);
> new decisions are P19–P23 in [`architecture/decisions.md`](architecture/decisions.md). Everything
> below described the work to be done and has been delivered.

A self-contained brief to start a fresh session building Phase 2. Read this, then the root
[`CLAUDE.md`](../CLAUDE.md), then the child `CLAUDE.md` of whatever component you touch.

---

## 0. How to start the Phase 2 session
Open a session in `ChennAI/` and say:
> "Read CLAUDE.md and docs/phase-2-handoff.md, then implement Phase 2 (root §4 steps 7–14) and
> ensure all acceptance criteria are met."

Everything below is context to make that productive.

---

## 1. Where things stand — Phase 1 is COMPLETE ✅
The tracer bullet (one service → gateway → agent → API → chat UI, live LLM) works end-to-end,
plus Phase-1.5 enhancements. Green: **31 pytest + 7 Playwright**, live analytical answers exact vs
ground truth, logs clean.

**Built:**
- `platform/` — `chennai_platform` package: `contracts` (envelope, errors, rest, madrisk, mcp_tools,
  agent_result, chat, manifest), `shared` (config + single OpenAI client, correlation, formatting,
  typed errors), `observability` (redacting logger), `security` (redaction).
- `data/canonical` — full registry (30 fictional counterparties incl. ambiguous alias, products,
  portfolios, scenarios, calendar, source systems) + loader/resolver.
- `data/seeds` — deterministic generator for **madrisk-credit only** + S1 expectations manifest.
- `services/madrisk-credit` (8101) — NSE / exposure / counterparties / **utilization overview** +
  seed loader. Package name **`madrisk_app`**.
- `mcp/shared-gateway` (8300) — HTTP tool server; **`credit_risk.*`** tools only (get_nse,
  get_exposure_products, list_counterparties, get_utilization_overview). Package **`gateway_app`**.
- `agents/_runtime` (shared loop, tool-first guard, gateway client, registry resolver, **generic
  `calculate` tool**) + `agents/nse-stress` (specialist).
- `interfaces/api` (8400) — `POST /api/v1/chat` routing **directly to nse-stress** (Phase-1); memory
  orchestration. Package **`api_app`**.
- `interfaces/analyst-ui` (5173) — React/TS chat, brand-refreshed, provenance/badges, localStorage
  transcript + `conversation_id`.
- `memory/` — per-conversation **libSQL knowledge graph** (nodes/edges + recursive CTE).
- `tests/` — `contract/` (self-contained TestClient) + `integration/` (need the running stack).

**NOT built (this is Phase 2):** the other 5 simulators, Atlatica (ingestion + retrieval), the 5
remaining specialists, the orchestrator, full seed data + manifest (S1–S9/F1–F5), and the full
contract/integration/evaluation suites.

---

## 2. Run & verify
Single venv at `.venv`, one editable package. Key targets (`make help`):
```
make setup      # venv + pip install -e ./platform + npm install (UI)
make seeds      # build registry + generate seeds + load madrisk DB
make dev-up     # start madrisk(8101), gateway(8300), api(8400), ui(5173)
make dev-down
make test       # pytest tests
make gate       # live-LLM Phase-1 smoke (needs .env + stack)
```
Ports (root §9): simulators **8101–8106**, Atlatica retrieval **8200**, gateway **8300**,
API **8400**, UI **5173**. Model comes from `.env` (`OPENAI_MODEL=gpt-5.4-nano`) — **treat `.env`
as opaque; never print/log its values.** Browser checks use Playwright (`interfaces/analyst-ui`,
`npx playwright test`).

---

## 3. Architecture at a glance
Request flow: **UI → public API → (Phase 2: orchestrator →) specialist agents → MCP gateway →
REST simulators**; Atlatica retrieval is consulted for definitions/entity-resolution/lineage;
memory KG gives per-conversation context. Layering is strict (root §5.2): agents talk only to the
gateway (data) and the Atlatica retrieval API (meaning); the UI talks only to the public API.

---

## 4. Binding project-wide rules Phase 2 MUST follow
These were added after Phase 1 and apply to **every** new agent/service (root §5 rules 3–12,
`agents/CLAUDE.md` shared rules 1–10, decisions **P11–P13**):
1. **Contracts first.** Define shapes in `platform/contracts` before any consumer.
2. **Tool-first + complete data (P11).** A data answer starts with a tool call returning the
   **complete** relevant dataset — never a truncated/pre-ranked subset. Don't expose truncation/
   ordering knobs to the LLM.
3. **LLM-side analysis, exact via the calculator (P11).** No code-side per-query compute engine.
   The LLM ranks/aggregates/filters using the shared generic `calculate` tool (already in
   `agents/_runtime/loop.py`; it exposes the grounded `rows`). Reuse it — don't hand-roll math.
4. **Code-computed classifications + LLM insight (P11).** Domain flags (e.g. WARNING/BREACH bands)
   and UI `severity` are computed in code from values, never parsed from prose; pin band
   definitions in the analysis prompt. The LLM layers helpful commentary on top.
5. **Natural conversation + gentle nudge.** Greetings/off-topic get a warm reply that steers back
   to answerable data — never a blunt refusal, never a fabricated figure.
6. **Provenance everywhere; per-claim source/tool/as-of/data-quality; correlation IDs.**
7. **Prefer popular libraries** over hand-rolled code (e.g. `simpleeval`, `remark-gfm`).
8. **UI look & feel (P13):** amber `#ecad0a` / blue `#209dd7` / purple `#753991` + grays; Hanken
   Grotesk + IBM Plex Mono; **no** gradients, purple backgrounds, gradient buttons, or single-side
   accent-border cards.
9. **Read-only, no advice; no secrets anywhere; `.env` opaque.**

---

## 5. Conventions & gotchas already learned (don't rediscover these)
- **Unique Python package per app (P5):** services/interfaces use `<name>_app` (e.g. `madrisk_app`,
  `gateway_app`, `api_app`) — NOT a shared `app`, which collides in the single-venv test run. New
  simulators must follow: `stress_app`, `limmon_app`, `marina_app`, `atlas_app`, `work_app`.
- **Run pattern:** `uvicorn <pkg>.main:app --app-dir <service-dir> --port <p>`; set
  `PYTHONPATH=<repo root>` so `agents`, `data`, `memory` import. `dev_up.sh` shows the pattern.
- **libSQL on Python 3.14 (P12):** `libsql-experimental`/`libsql` (Rust) **don't build**; use
  **`libsql-client`** (`create_client_sync(url="file:…")`). Its sync client keeps a background
  thread — call `.close()` in scripts/tests (the long-lived API reuses one instance).
- **Model is gpt-5.4-nano:** weak at mental math → always route arithmetic through `calculate`;
  always give it the complete dataset (that combo is what made analytical answers exact).
- **Entity resolution is a Phase-2 migration point:** `agents/_runtime/resolver.py` currently reads
  the canonical registry directly as a **stand-in for the Atlatica retrieval API** (documented
  decision). When you build `knowledge/atlatica/retrieval`, agents should resolve entities and fetch
  definitions/lineage through it (layering rule 2), and the resolver becomes a thin client of it.
- **Tests split:** `tests/contract/*` are self-contained (TestClient over a service's own seeded DB
  — no running stack). `tests/integration/*` need `make dev-up` and skip cleanly if unreachable.
- **Seeds are the contract:** deterministic; the **expectations manifest** (`data/seeds/_out/
  manifest.json`, schema in `contracts/manifest.py`) is what tests assert against — never pin
  source-doc figures. Phase 2 must extend the generator to all systems and fill S1–S9/F1–F5.
- **Gateway tool namespacing:** `^(credit_risk|stress|limits|marina|work|lineage)\.[a-z_]+$`,
  enforced at import. Add tools as `ToolSpec`s in `gateway_app/registry.py`; scoping matrix is
  `AGENT_SCOPES` there.
- **Agent pattern to copy:** an `AgentSpec` (system prompt + gateway tool names + `result_builder`
  that builds provenance claims **in code** and computes flags) fed to `run_agent`. Narration +
  calculator are already handled by the runtime — specialists stay thin.

---

## 6. Phase 2 work (root §4 steps 7–14), in dependency order
7. **Remaining contracts + canonical breadth** — per-service response models (stress, lms, marina,
   atlas-lineage, work-management), knowledge-retrieval schemas (concept lookup, entity resolution,
   lineage), expanded manifest. *(Contracts-first — do before the consumers.)*
8. **Remaining 5 simulators + full seed data** — `stress-analyzer` (8102), `lms` (8103),
   `marina` (8104), `atlas-lineage` (8105), `work-management` (8106); each copy-adapts the
   madrisk pattern (unique `_app` package, settings/db/seed_loader/main, envelope, health/ready).
   Extend `data/seeds` to all systems with reconciliation invariants and the full S1–S9/F1–F5
   manifest (see `data/seeds/CLAUDE.md` scale spec + `docs/scenarios/CLAUDE.md`).
9. **Atlatica** — `knowledge/atlatica/ingestion` (reads only the atlas-lineage REST API → its own
   private SQLite/libSQL KG) and `knowledge/atlatica/retrieval` (8200), the only agent-facing
   adapter to the KG. Then migrate agent entity-resolution to it (see §5).
10. **Remaining specialists** — `lms`, `jira`, `capital-rwa` (incl. RWA movement, D12), `gsst-hvar`,
    `release-notes`. Register their gateway tools (`limits.*`, `work.*`, `marina.*`, `stress.*`,
    `lineage.get_metadata`) and wire scopes. Reuse the nse-stress pattern + shared runtime.
11. **Orchestrator** — replaces the Phase-1 direct API→nse-stress route (same chat contract):
    classify → resolve entities (Atlatica) → run safe parallel specialist lookups → synthesize only
    grounded results with combined provenance. Decide where memory orchestration lives (API vs
    orchestrator) — currently in the API.
12. **Full public API** — orchestrator route; keep contract + error/sanitization behaviour.
13. **Polished chat UI** — already brand-refreshed; extend for multi-source provenance, cross-domain
    answers, and the full demo script.
14. **Integration, evaluation, observability, live-model + browser verification** — full suites;
    run the end-of-Phase-2 acceptance (root §8 items 1–16).

---

## 7. Testing & acceptance
- After each component: format/typecheck + smallest relevant tests; contract tests when a shared
  schema changes; start affected services and hit `/health` + `/ready`; exercise via the public
  interface (never read SQLite directly).
- Phase-2 acceptance is root §8 (create+load full seeds, `make dev-up` all services, verify every
  simulator/Atlatica/gateway/specialist/orchestrator, run all suites, live smoke on the configured
  model, browser flows for S1/S2/cross-domain/failure, New-chat reset, no secrets/console errors,
  clean logs, stop processes cleanly).

---

## 8. Decision log — read these before changing shared things
`docs/architecture/decisions.md`: D1–D12 (source-doc reconciliations) and P1–P13 (this build).
Most load-bearing for Phase 2: **P1** (single venv), **P2** (gateway is an HTTP tool server),
**P5** (unique `_app` packages), **P11** (complete-data + calculator), **P12** (libSQL memory +
`libsql-client` on 3.14), **P13** (UI palette). Log new material decisions there.
