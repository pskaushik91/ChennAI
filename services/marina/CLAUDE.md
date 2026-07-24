# services/marina/ — Marina Simulator (HVAR, GSST, RWA & Capital)

## Purpose & boundary
Simulates **Marina Data**, the market-risk & capital platform: HVAR, GSST aggregate results, RWA by category, capital ratios (CET1/Tier 1/Total), RWA movement attribution, and reporting periods. Port **8104**, SQLite-backed, read-only, LLM/MCP-unaware. Per decision D3, the production "Snowflake/S3" description is out of scope — this is a REST simulator over SQLite.

## Links
- Parent: [services/](../CLAUDE.md) (shared conventions) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Contracts: [platform/contracts](../../platform/contracts/CLAUDE.md) · Seeds: [data/seeds](../../data/seeds/CLAUDE.md) · IDs: [data/canonical](../../data/canonical/CLAUDE.md)
- Consumed by: [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md) (`marina.*` tools). Serves three agents: Capital & RWA, GSST/HVAR, RWA.

## Governing source documents
- [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) — System 4; decision D4 (GSST aggregates here, scenario runs in stress-analyzer)

## What must be built later (ordered)
1. SQLite schema: HVAR (portfolio, confidence, horizon, value, prior period), GSST aggregate results (scenario ref, portfolio, stressed P&L, historical-peak context), RWA by category per period, capital ratios per period, RWA movement records (period pair, driver, amount, business line).
2. Seed loader (4–6 quarterly periods of HVAR/GSST/RWA/capital series per the seeds scale spec; S4 characteristics: movement drivers sum exactly to each period delta, category RWA sums to total, HVAR carries prior-period values, GSST results carry historical-peak context).
3. Endpoints:
   - `GET /api/v1/hvar?portfolio_id&confidence&horizon&as_of_date`
   - `GET /api/v1/gsst?scenario_id&portfolio_id&period`
   - `GET /api/v1/rwa?period&category?&business_line_id?`
   - `GET /api/v1/capital-ratios?period`
   - `GET /api/v1/rwa-movement?from_period&to_period` → attributed drivers (must sum to delta)
4. OpenAPI, health/ready, contract tests, smoke script.

## Non-goals
No scenario definitions/runs (stress-analyzer), no counterparty NSE (madrisk-credit), no limits (lms), no compliance determinations (data only — "regulatory minimum" is a stored reference figure, not a judgement), no writes.

## Interfaces
Endpoints above + OpenAPI. Reporting periods use canonical calendar (`2026-Q1`, `2026-Q2`, daily as-of dates).

## Data ownership & storage
Owns `marina.sqlite`. IDs consumed: `portfolio_id`, `business_line_id`, `scenario_id`, period keys. `source_system="marina"` (display: "Marina Data").

## Grounding / provenance / observability
Envelope mandatory; movement responses carry per-driver attribution so agents can explain changes claim-by-claim; correlation-ID logging.

## Acceptance criteria
- All S4 manifest values retrievable exactly as generated; movement drivers sum to the QoQ delta and category RWA sums to total (invariant checks).
- HVAR/GSST/RWA/capital endpoints all validate against contract models; smoke passes.

## Future test expectations
Contract tests incl. the driver-sum invariant; smoke script; three agents' integration tests depend on this service. Deterministic; no LLM.

## Phase 3 — desk-level RWA + Snowflake-style query surface
- **Build:** add desk-level RWA granularity (below business line) and a flexible "Snowflake-style" query surface (filter/group RWA/HVAR/GSST by desk/business-line/period) — read-only, still schema-validated. Movement/category-sum invariants preserved at the aggregate level.
- **Tests:** desk-level rows roll up to business-line and to total (sum invariants at every level); the query surface returns schema-valid, enveloped results; S4 movement/driver-sum + category-sum invariants unchanged.
- **Acceptance:** desk-level detail retrievable and reconciles up the hierarchy; the query surface validates against contracts; existing S4 facts unchanged.

## Assumptions & Phase 5+
Assumption: desk is the finest grain. Phase 4 (WS1, P34): FX-rates reporting surface. Phase 5+: position-level attribution, external warehouse offload.

## Before changing this component
Contracts first; then gateway `marina.*` wrappers, the three consuming agents' CLAUDE files, docs/contracts, and tests.

## Execution & verification
Start on 8104, health/ready, curl each endpoint for the S4 manifest records, assert the sum invariants, run contract tests. Complete when all pass via HTTP only.
