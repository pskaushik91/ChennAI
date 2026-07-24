# services/stress-analyzer/ — Stress Analyzer Simulator (Scenarios & Stressed Results)

## Purpose & boundary
Simulates the **Stress Analyzer**: scenario catalogue and assumptions, counterparty- and portfolio-level stressed results, and P&L impacts. Port **8102**, SQLite-backed, read-only, LLM/MCP-unaware.

## Links
- Parent: [services/](../CLAUDE.md) (shared conventions) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Contracts: [platform/contracts](../../platform/contracts/CLAUDE.md) · Seeds: [data/seeds](../../data/seeds/CLAUDE.md) · IDs: [data/canonical](../../data/canonical/CLAUDE.md)
- Consumed by: [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md) (`stress.*` tools).

## Governing source documents
- [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) — System 2. Note decision D4: scenario definitions/runs live here; aggregated GSST/HVAR reporting lives in [marina](../marina/CLAUDE.md). Decision D9: source-doc uplift figure is a typo; figures are illustrative only — the binding rule is the reconciliation invariant (stressed value, base reference, and uplift must be arithmetically consistent).

## What must be built later (ordered)
1. SQLite schema: scenarios (id, name, assumptions, vintage), stressed results per counterparty/portfolio (base ref, stressed value, P&L), keyed by `scenario_id` + entity + `as_of_date`.
2. Seed loader (8–12 scenarios with results per the seeds scale spec; every stressed value reconciles to madrisk-credit base exposure — S3 characteristics).
3. Endpoints:
   - `GET /api/v1/scenarios` → paginated catalogue (id, name, vintage, assumptions summary).
   - `GET /api/v1/scenarios/{scenario_id}` → full definition/assumptions.
   - `GET /api/v1/results?scenario_id&counterparty_id|portfolio_id&as_of_date` → stressed exposure, base reference, uplift, P&L.
4. OpenAPI, health/ready, contract tests, smoke script.

## Non-goals
No live NSE (madrisk-credit), no HVAR/capital aggregates (marina), no limits (lms), no scenario creation/writes, no market predictions.

## Interfaces
Endpoints above + OpenAPI. Results include the base value they reconcile against so agents can show traceable movements.

## Data ownership & storage
Owns `stress_analyzer.sqlite`. IDs consumed: `scenario_id`, `counterparty_id`, `portfolio_id`, `report_date`. `source_system="stress-analyzer"`.

## Grounding / provenance / observability
Envelope + scenario vintage on every result; unknown scenario/entity → `NOT_FOUND`; correlation-ID logging.

## Acceptance criteria
- The S3 manifest records return stressed results whose base reference matches madrisk-credit's value and whose uplift arithmetic is internally consistent (integration-checked reconciliation invariant).
- Portfolio-level results return the manifest's P&L values (S3/S4 alignment).
- Contract tests + smoke pass.

## Future test expectations
Contract tests, smoke script, reconciliation assertions in [tests/integration](../../tests/integration/CLAUDE.md). Deterministic; no LLM.

## Phase 3 — parameterized shock computation + scenario authoring
- **Build:** derive stressed results from base exposure + shock parameters (not only pre-computed rows), keeping the S3 reconciliation invariant; add scenario-authoring metadata (parameters, calibration inputs) surfaced read-only.
- **Tests:** stressed = f(base, params) reconciles (uplift arithmetic exact); authored scenarios expose their parameters; contract tests for the new fields.
- **Acceptance:** parameterized results reconcile to madrisk base; scenario parameters retrievable via HTTP; existing S3 records unchanged.

## Assumptions & Phase 5+
Assumption: parameter-driven results computed at seed time. Phase 5+: live user-authored scenario runs.

## Before changing this component
Contracts first; then gateway `stress.*` wrappers, docs/contracts, and reconciliation tests against madrisk-credit and marina seeds.

## Execution & verification
Start on 8102, health/ready, curl catalogue + the S3 manifest result and assert reconciliation, run contract tests. Complete when all pass via HTTP only.
