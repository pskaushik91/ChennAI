# services/madrisk-credit/ — MadRisk Credit Simulator (NSE & Exposure)

## Purpose & boundary
Simulates **MadRisk Credit**, the authoritative counterparty credit-exposure platform: NSE, credit limits, utilization, exposure-by-product, collateral, with date-based history. Port **8101**, SQLite-backed, read-only REST, LLM/MCP-unaware.

## Links
- Parent: [services/](../CLAUDE.md) (shared conventions apply in full) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Contracts: [platform/contracts](../../platform/contracts/CLAUDE.md) · Seeds: [data/seeds](../../data/seeds/CLAUDE.md) · IDs: [data/canonical](../../data/canonical/CLAUDE.md)
- Consumed by: [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md) (`credit_risk.*` tools).

## Governing source documents
- [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) — System 1 (data catalogue, `GET /riskdata/nse` example)

## What must be built later (ordered)
1. SQLite schema: counterparty exposures (NSE, limit, utilization_pct, collateral, per-product breakdown) keyed by `counterparty_id` + `as_of_date`.
2. Seed loader consuming [data/seeds](../../data/seeds/CLAUDE.md) artifacts (25–40 counterparties, 60–90 days of daily history, realistic utilization distribution including warning-band records per the seeds scale spec — satisfies S1 characteristics and movement questions).
3. Endpoints (final paths at implementation; keep source-doc terminology in field names):
   - `GET /api/v1/nse?counterparty_id&as_of_date` → NSE, limit, utilization_pct, collateral, envelope.
   - `GET /api/v1/exposure/products?counterparty_id&as_of_date` → per-product breakdown.
   - `GET /api/v1/counterparties` → paginated list of known counterparty IDs.
4. OpenAPI ownership, health/ready, contract tests, smoke script.

## Non-goals
No stress scenarios (stress-analyzer), no limit hierarchy/breach management (lms), no capital/RWA (marina), no derived business commentary, no writes.

## Interfaces
Owns the endpoints above + its OpenAPI. Utilization is served as stored (seeded consistently: utilization = NSE/limit); it does not interpret warning/breach — thresholds are agent logic.

## Data ownership & storage
Owns `madrisk_credit.sqlite` (git-ignored). Canonical IDs consumed: `counterparty_id`, `product_id`, `report_date`. `source_system="madrisk-credit"` (display: "MadRisk Credit").

## Grounding / provenance / observability
Envelope mandatory on every response; unknown counterparty/date → `NOT_FOUND` (never fabricated zeros); structured logs with correlation ID.

## Acceptance criteria
- Querying the S1 manifest record (counterparty + date from the expectations manifest) returns the manifest's NSE/limit/utilization values with a valid envelope; utilization = NSE/limit holds on every record sampled.
- Prior-date queries return the seeded history (supports movement questions).
- Contract tests + smoke script pass; `/ready` fails informatively when DB is missing.

## Future test expectations
Contract tests (schema/errors/envelope/pagination), API smoke test, inclusion in cross-system integration checks. Deterministic; no LLM.

## Phase 3 — PFE / mark-to-market + intraday
- **Build:** add PFE and mark-to-market metrics per counterparty/as-of, plus intraday snapshots (multiple timestamps per day). New/extended endpoints + contract fields; gateway tool(s) updated if a new surface is exposed.
- **Tests:** contract tests for the new fields/endpoints (envelope + schema); reconciliation invariants (PFE/MtM consistent with NSE where related); intraday ordering.
- **Acceptance:** new metrics retrievable via HTTP with valid envelopes; manifest records the new facts; existing S1 behaviour unchanged.

## Assumptions & Phase 5+
Assumption: daily + intraday snapshots suffice. Phase 5+: tick-level feeds.

## Before changing this component
Update contract models first; then gateway `credit_risk.*` wrappers + tool tests; then docs/contracts; rerun contract + integration suites.

## Execution & verification
Start on 8101, verify health/ready, curl the S1 manifest record and assert against the manifest, run contract tests. Complete when all pass without touching SQLite directly.
