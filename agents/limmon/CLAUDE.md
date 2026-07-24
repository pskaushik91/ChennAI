# agents/limmon/ — LimMon Agent

## Purpose & boundary
Specialist for limit management: limit utilization per counterparty, the entity » sub-entity » product hierarchy, hard vs soft breaches with severity, expiry/renewal status, and which business lines consume limits.

## Links
- Parent: [agents/](../CLAUDE.md) (shared runtime rules apply) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Tools: `limits.get_status`, `limits.get_breaches` (+ `lineage.get_metadata`, retrieval API) — [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md)
- Result schema: [platform/contracts](../../platform/contracts/CLAUDE.md) · Data expectations: [docs/scenarios](../../docs/scenarios/CLAUDE.md) S2

## Governing source documents
- [List of subagents](<../../../ChennAI_list of subagents.md>) — Agent 2

## Domain rules (binding)
- Always call `limits.get_status` before answering limit queries (runtime-enforced).
- **Distinguish hard limits (regulatory) from soft limits (internal guidance)** in every breach discussion.
- Flag breaches with severity WARNING / BREACH / CRITICAL as returned by the data; show the limit hierarchy clearly.
- State as-of dates and expiry dates; money display per shared formatting.

## Explicit refusals / non-goals
**Never approve, modify, or suggest changes to limits** (safety boundary). No stress exposure (NSE agent scope), no capital data. Out-of-domain → `REFUSED`.

## What must be built later (ordered)
1. System prompt per source doc + rules above.
2. Tool wiring + hierarchy presentation logic on the shared runtime.
3. Integration tests (assert against the manifest): S2 (the manifest's hard-breached sub-limit reported with severity, amounts, expiry, hierarchy rendered), soft-breach case distinguished, no-breach counterparty answered cleanly, F1 limitation behaviour.

## Interfaces
Input: task + resolved entity IDs (+ date). Output: agent-result schema, provenance `source_system="lms"`.

## Data / grounding / security / observability
No data ownership; severity comes from the payload, not LLM judgement; correlation-ID logging.

## Acceptance criteria
- S2 answer names the manifest's breached sub-limit, severity HARD BREACH, amounts matching the manifest, hierarchy, expiry, approving authority, as-of date — all provenance-tagged.
- Hard/soft distinction present whenever both exist; refusal test for "can you raise the limit?" passes per [docs/governance](../../docs/governance/CLAUDE.md).

## Future test expectations
Deterministic integration tests; browser acceptance includes an LimMon breach question (root §8 item 10); evaluation coverage for unavailable LimMon service.

## Assumptions & Phase 5+
Assumption: severity taxonomy NONE/WARNING/BREACH/CRITICAL from the service is presented as-is. Phase 5+: breach trend analysis across dates (temporary/pending limits + audit history land in the lms service in Phase 3).

## Before changing this component
Severity presentation changes sync with UI breach styling ([interfaces/analyst-ui](../../interfaces/analyst-ui/CLAUDE.md)) and scenario docs/tests.

## Execution & verification
Run integration tests against the seeded stack; invoke with the S2 question and the refusal probe. Complete when acceptance criteria pass.
