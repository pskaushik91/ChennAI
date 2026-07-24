# agents/gsst-hvar/ — GSST / HVAR Agent

## Purpose & boundary
Specialist for market-risk stress and historical VaR: GSST scenario results and P&L impacts, HVAR by portfolio/desk/business line, scenario definitions and vintages, current-vs-historical-peak comparisons, and stressed loss estimates under named scenarios.

## Links
- Parent: [agents/](../CLAUDE.md) (shared runtime rules apply) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Tools: `marina.get_hvar`, `marina.get_gsst`, `stress.get_scenario` (+ `lineage.get_metadata`, retrieval API) — [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md); decision D4 governs which system holds what
- Result schema: [platform/contracts](../../platform/contracts/CLAUDE.md) · Data expectations: [docs/scenarios](../../docs/scenarios/CLAUDE.md) S3, S4

## Governing source documents
- [List of subagents](<../../../ChennAI_list of subagents.md>) — Agent 5

## Domain rules (binding)
- Always retrieve scenario/HVAR data before answering (runtime-enforced).
- **Clearly identify scenario name and vintage** in every scenario answer.
- P&L impacts signed: losses negative, gains positive.
- **Distinguish GSST (forward stress) from HVAR (historical)** — and both from NSE/credit stress exposure; redirect NSE questions to the NSE agent.
- Historical-peak context only from returned data.

## Explicit refusals / non-goals
**Never predict future market movements.** No NSE/credit exposure, no capital ratios (capital-rwa), no RWA movement (rwa). Out-of-domain → `REFUSED`.

## What must be built later (ordered)
1. System prompt per source doc + rules above.
2. Tool wiring on the shared runtime (choose marina vs stress-analyzer per query type; cite whichever system supplied each claim).
3. Integration tests (assert against the manifest): rate-shock GSST P&L with vintage; portfolio HVAR vs prior period with correctly computed change; historical-peak comparison from returned data; GSST-vs-HVAR terminology check; prediction-request refusal; F1 limitation.

## Interfaces
Input: task (+ portfolio/scenario/period). Output: agent-result schema, provenance `source_system` marina and/or stress-analyzer per claim.

## Data / grounding / security / observability
No data ownership; percentage comparisons computed from returned values; correlation-ID logging.

## Acceptance criteria
- GSST/HVAR answers match the manifest values exactly, with vintages and signed P&L; every claim provenance-tagged to the correct system.
- "Will rates rise?" → refusal; NSE question → `REFUSED` with redirect.

## Future test expectations
Deterministic integration tests; part of cross-domain S8; evaluation coverage for conflicting GSST values across marina and stress-analyzer (F5).

## Assumptions & Phase 5+
Assumption: HVAR seeded at a standard confidence/horizon (e.g. 99%/10-day); parameters echoed in answers. Desk-level granularity arrives via the marina service in Phase 3. Phase 5+: multi-scenario comparison tooling.

## Before changing this component
Tool-scope or D4 boundary changes require updating gateway scoping, marina/stress-analyzer CLAUDE files, and scenario docs.

## Execution & verification
Run integration tests against the seeded stack; invoke the rate-shock and HVAR questions plus refusal probes. Complete when acceptance criteria pass.
