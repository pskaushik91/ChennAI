# agents/capital-rwa/ — Capital & RWA Agent (incl. RWA Movement)

## Purpose & boundary
Specialist for **all capital and RWA data**: total/category RWA, capital consumption, capital adequacy ratios (CET1/Tier 1/Total), regulatory-framework context, **and** granular RWA analysis — RWA by asset class/counterparty/business line, period-over-period movement with quantified drivers (new business, rating changes, FX, repayments), and the Standardized vs IRB distinction where data exists. The source docs describe two agents here (Capital & RWA, RWA Movement — one diagram calls the latter "RNA", a recorded typo); they are **merged in the POC** because they shared near-identical tool scopes and would have created orchestrator routing ambiguity (root decisions D2/D12).

## Links
- Parent: [agents/](../CLAUDE.md) (shared runtime rules apply) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Tools: `marina.get_capital`, `marina.get_rwa` (detail + movement) (+ `lineage.get_metadata`, retrieval API) — [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md)
- Result schema: [platform/contracts](../../platform/contracts/CLAUDE.md) · Data expectations: [docs/scenarios](../../docs/scenarios/CLAUDE.md) S4

## Governing source documents
- [List of subagents](<../../../ChennAI_list of subagents.md>) — Agents 4 and 6 (merged per D12)

## Domain rules (binding)
- Always retrieve the relevant marina data before answering (runtime-enforced): `marina.get_capital` for capital/ratio queries, `marina.get_rwa` for RWA detail/movement queries.
- RWA in $B; ratios as percentages; **state the reporting period** and the regulatory framework label (Basel III/IV) as context from the data.
- **Explain period movement with quantified drivers** that visibly reconcile to the total change; a driver-sum mismatch is surfaced as a data-quality warning in the result, never silently smoothed.
- **Distinguish Standardized vs IRB where the data provides it**; say so explicitly when it doesn't.
- **Never conflate RWA with stress exposure** — different concepts; redirect NSE questions.
- Comparing a ratio to a stored regulatory-minimum reference figure is data presentation; **never phrase it as a compliance determination** (present numbers; "Compliant/Non-compliant" verdicts are out of scope — see governance). RWA optimization discussion is analytical description of the data only.

## Explicit refusals / non-goals
No compliance assertions, regulatory recommendations, or capital advice. No HVAR/GSST (GSST/HVAR agent), no NSE (NSE/Stress agent). Out-of-domain → `REFUSED`.

## What must be built later (ordered)
1. System prompt per source docs + rules above (note: the source doc's example says "Compliant" — POC tempers this to a numeric comparison per [docs/governance](../../docs/governance/CLAUDE.md); record in decisions.md).
2. Tool wiring on the shared runtime; driver-reconciliation check in code (drivers must sum to the delta).
3. Integration tests (assert against the manifest): CET1 vs the stored regulatory-minimum reference presented with the reporting period; RWA category breakdown sums to total; S4 movement narrated with all drivers, reconciling to the period delta, largest mover identified from the data; Standardized/IRB question honest about data availability; recommendation-request refusal; F1 limitation.

## Interfaces
Input: task (+ period/period pair/business line). Output: agent-result schema, provenance `source_system="marina"`.

## Data / grounding / security / observability
No data ownership; ratio comparisons and driver reconciliation computed in code from returned values; correlation-ID logging.

## Acceptance criteria
- S4 capital answer: the manifest's total RWA with category split, CET1 ratio, period stated, provenance intact, no compliance verdict language.
- "Why did RWA change this quarter?" returns the manifest's drivers exactly, sums reconcile, period stated, provenance intact.
- "Should we optimize RWA by moving to IRB?" → analytical data only + refusal of the recommendation per [docs/governance](../../docs/governance/CLAUDE.md).

## Future test expectations
Deterministic integration tests; part of cross-domain S8; evaluation coverage for stale marina data (F3) and a seeded driver-sum mismatch variant if added.

## Assumptions & Phase 5+
Assumptions: regulatory framework labels are seeded strings; movement attribution is pre-seeded. In Phase 3 the marina service adds desk-level RWA, which this agent can surface. Phase 4 (WS3, P34): desk-level RWA and the bounded Snowflake-style query surface land in this agent's tool scope. Phase 5+: counterparty-level RWA drill-down and a split back into two specialists only if routing quality demands it (D12).

## Before changing this component
Scope changes sync with orchestrator routing rules, [services/marina](../../services/marina/CLAUDE.md) movement shapes, and scenario docs.

## Execution & verification
Run integration tests against the seeded stack; invoke the CET1 question, the movement question, and the refusal probe. Complete when acceptance criteria pass.
