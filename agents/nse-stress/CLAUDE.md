# agents/nse-stress/ — NSE / Stress Agent

## Purpose & boundary
Specialist for Net Stress Exposure and stress testing: NSE utilization per counterparty, exposure vs approved limits, scenario-based stress impacts, counterparty stress comparisons, and NSE warning/breach flagging. The primary workhorse agent.

## Links
- Parent: [agents/](../CLAUDE.md) (shared runtime rules apply) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Tools (gateway scope): `credit_risk.get_nse`, `credit_risk.get_exposure_products`, `stress.list_scenarios`, `stress.get_scenario` (+ `lineage.get_metadata`, retrieval API) — see [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md)
- Result schema: [platform/contracts](../../platform/contracts/CLAUDE.md) · Data expectations: [docs/scenarios](../../docs/scenarios/CLAUDE.md) S1, S3

## Governing source documents
- [List of subagents](<../../../ChennAI_list of subagents.md>) — Agent 1 (authoritative scope, prompt behaviour, example output)

## Domain rules (binding)
- Always obtain live NSE via `credit_risk.get_nse` before answering any NSE question (runtime-enforced).
- **Thresholds: utilization > 85% → WARNING; > 100% → BREACH** — flag explicitly, with the numbers.
- Monetary values displayed in $B with 2 decimal places; **always state the as-of date** of every figure.
- **No estimates or extrapolation** beyond returned data; no forward-looking predictions.
- Scenario questions use `stress.get_scenario`; current-vs-stressed comparisons call both tools and present base, stressed, and uplift with reconciliation.

## Explicit refusals / non-goals
Limit hierarchy & hard/soft breach management (LimMon agent), capital/RWA/HVAR (marina agents), tickets (JIRA agent), advice or limit-change suggestions. Out-of-domain → `REFUSED` result.

## What must be built later (ordered)
1. System prompt implementing the source-doc behaviour + rules above.
2. Tool-scope wiring and result assembly on the shared runtime.
3. Integration tests (assert against the seed expectations manifest): S1 (warning-band utilization → WARNING, not breach, as-of shown), S3 (stressed vs base reconciles), movement question using prior-date history, unavailable-service limitation (F1), no-estimate behaviour when data missing.

## Interfaces
Input: task + resolved `counterparty_id`(s) (+ optional scenario/date). Output: agent-result schema with per-claim provenance (`source_system` madrisk-credit / stress-analyzer).

## Data / grounding / security / observability
No data ownership. Warning/breach flags must be computed from returned numbers (not LLM judgement); shared threshold helper recommended. Correlation-ID logging per shared rules.

## Acceptance criteria
- S1: returns the manifest's NSE, limit, and utilization values with a WARNING flag (utilization in the 85–100% band) and the as-of date, provenance intact.
- S3: stressed vs base values match the manifest and reconcile arithmetically, scenario vintage cited.
- Missing data or downed tool → explicit limitation, status `PARTIAL`/`FAILED`, no invented figures.

## Future test expectations
Deterministic integration tests with LLM double; included in live-LLM smoke (S1 question end-to-end); evaluation F1/F3 coverage.

## Assumptions & Phase 5+
Assumption: threshold flags computed in code and inserted into the result for the LLM to narrate. Phase 5+: deeper multi-counterparty comparison tooling (basic bulk overview already delivered in Phase 2).

## Before changing this component
Threshold or display-rule changes must sync with [docs/scenarios](../../docs/scenarios/CLAUDE.md), UI badge logic ([interfaces/analyst-ui](../../interfaces/analyst-ui/CLAUDE.md)), and tests.

## Execution & verification
Run its integration tests against the seeded stack; manually invoke with the S1 question and inspect the structured result. Complete when acceptance criteria pass.
