# services/limmon/ — LimMon Simulator (Limits & Breaches)

## Purpose & boundary
Simulates the **Limit Management System (LimMon)**: entity → sub-entity → product limit hierarchy, utilization per limit, breach status & severity, expiry dates, approving authority. Port **8103**, SQLite-backed, read-only, LLM/MCP-unaware.

## Links
- Parent: [services/](../CLAUDE.md) (shared conventions) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Contracts: [platform/contracts](../../platform/contracts/CLAUDE.md) · Seeds: [data/seeds](../../data/seeds/CLAUDE.md) · IDs: [data/canonical](../../data/canonical/CLAUDE.md)
- Consumed by: [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md) (`limits.*` tools).

## Governing source documents
- [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) — System 3 (LimMon is production governance context per decision D5; here it's just naming)

## What must be built later (ordered)
1. SQLite schema: limits table with hierarchy level (ENTITY/SUB_ENTITY/PRODUCT), parent linkage, limit amount, utilized amount, hard/soft flag, breach status + severity (NONE/WARNING/BREACH/CRITICAL), expiry, approving authority; keyed by entity IDs + `as_of_date`.
2. Seed loader (100+ limit records across the hierarchy per the seeds scale spec; realistic utilization distribution with 1–2 hard breaches and ≥1 soft breach — S2 characteristics).
3. Endpoints:
   - `GET /api/v1/limits?counterparty_id&as_of_date` → full hierarchy with utilization + breach fields.
   - `GET /api/v1/breaches?as_of_date&severity?` → paginated breaches across counterparties.
4. OpenAPI, health/ready, contract tests, smoke script.

## Non-goals
No NSE/stress figures (madrisk-credit/stress-analyzer), no capital data (marina). **Absolutely no limit creation, modification, or approval endpoints** — read-only is a safety boundary, not just scope.

## Interfaces
Endpoints above + OpenAPI. The service reports stored hard/soft classification and breach severity; presentation rules (severity language) are agent logic.

## Data ownership & storage
Owns `lms.sqlite`. IDs consumed: `counterparty_id`, `legal_entity_id`, `product_id`, `report_date`. `source_system="lms"` (display: "LimMon").

## Grounding / provenance / observability
Envelope mandatory; hierarchy responses must include enough linkage for agents to display the entity » sub-entity » product chain; correlation-ID logging.

## Acceptance criteria
- Querying the S2 manifest record returns a product sub-limit in HARD breach (utilized > limit per the manifest values) while its entity-level limit is unbreached; expiry and approving authority present; hierarchy rollups consistent.
- Hard vs soft distinction visible in the payload; breaches endpoint filters by severity and returns the manifest's soft-breach record too.
- Contract tests + smoke pass.

## Future test expectations
Contract tests, smoke script, LimMon-agent integration tests in [tests/integration](../../tests/integration/CLAUDE.md). Deterministic; no LLM.

## Phase 3 — temporary/pending limits + change-audit history
- **Build:** add temporary limits and pending-approval states to the hierarchy, and a **limit-change audit history** (who/when/what, prior→new) exposed read-only. Contract fields + endpoint(s) + gateway tool updates as needed.
- **Tests:** contract tests for the new states/audit endpoint; audit-trail integrity invariant (each change references a valid prior state); temporary limits respected in breach classification.
- **Acceptance:** temporary/pending states and audit history retrievable via HTTP with valid envelopes; S2 hard/soft breach behaviour unchanged; manifest records the new facts.

## Assumptions & Phase 5+
Assumption: three-level hierarchy + audit history suffice. Phase 5+: full four-eyes approval workflow.

## Before changing this component
Contracts first; then gateway `limits.*` wrappers, LimMon agent expectations ([agents/limmon](../../agents/limmon/CLAUDE.md)), docs/contracts, and tests.

## Execution & verification
Start on 8103, health/ready, curl the S2 manifest hierarchy and assert breach fields against the manifest, run contract tests. Complete when all pass via HTTP only.
