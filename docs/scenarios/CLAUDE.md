# docs/scenarios/ — Demo & Evaluation Scenario Catalogue (Property-Based)

## Purpose & boundary
Defines the named demo and failure scenarios the POC must support end-to-end — as **required characteristics and invariants, not fixed figures**. The seed generators produce a realistic dataset at MNC-bank-like scale and emit an **expectations manifest** mapping each scenario ID to the concrete seeded record(s) and their computed values. Tests, demos, and browser verification assert against the manifest, never against numbers hard-coded in this catalogue. Figures from the source architecture documents (e.g. 87.3% utilization, $412M vs $400M) are **illustrative of shape and magnitude only**.

## Links
- Parent: [docs/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Realized by: [data/seeds](../../data/seeds/CLAUDE.md) (dataset + expectations manifest)
- Consumed by: [tests/integration](../../tests/integration/CLAUDE.md), [tests/evaluation](../../tests/evaluation/CLAUDE.md), [interfaces/analyst-ui](../../interfaces/analyst-ui/CLAUDE.md) (browser demo script reads the manifest)
- IDs from: [data/canonical](../../data/canonical/CLAUDE.md)

## Governing source documents
- [List of subagents](<../../../ChennAI_list of subagents.md>) and [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) — worked examples (illustrative only)

## What must be built later (ordered)
Write `scenarios.md` defining each scenario as: scenario ID, user question template(s), involved agents/tools, **required data characteristics**, **invariants that must hold**, expected provenance fields, and expected UI presentation. The seed generator selects/guarantees matching records and records them in the manifest.

### Demo scenarios (characteristics, not figures)
1. **S1 — NSE warning:** ≥1 counterparty whose NSE utilization at the anchor date falls in the **warning band (>85%, ≤100%)** — flagged WARNING, not breach. Invariant: utilization = NSE/limit. Must also have prior-date values supporting a "why did it change?" question.
2. **S2 — LimMon hard breach:** ≥1 counterparty with a **product-level sub-limit in HARD breach** (utilized > limit) while its entity-level limit is not breached; ≥1 separate **soft breach** elsewhere. Invariants: hierarchy rolls up consistently; breach severity matches the stored hard/soft classification.
3. **S3 — Stress scenario:** ≥1 historical-replay and ≥1 rate-shock scenario with counterparty and portfolio stressed results. Invariant: **stressed results reconcile to the base exposure** served by madrisk-credit (base value echoed in the result; uplift arithmetic consistent).
4. **S4 — Capital/RWA:** HVAR, GSST, RWA by category, capital ratios, and quarter-over-quarter RWA movement. Invariants: **movement drivers sum exactly to the period delta**; category RWA sums to total; ratios internally consistent across periods.
5. **S5 — Lineage:** the NSE metric family has a complete lineage chain (source feed → transformations → owning system), an authoritative definition, and correct entity mapping — sufficient for a grounded movement explanation.
6. **S6 — Work management:** ≥2 epics with child issues, sprint history, ≥2 releases with categorized linked issues, ≥1 known issue, ≥1 blocker with an explicit reason — all with canonical ticket keys.
7. **S7–S9 — Cross-domain (≥3):** questions requiring ≥2 specialists whose underlying records share canonical IDs so the combined answer reconciles, e.g. (a) NSE warning + limit status for the same counterparty (NSE+LimMon); (b) RWA movement + rate-shock GSST for the same period (RWA+GSST/HVAR); (c) latest release contents + open blockers (Release Notes+JIRA).

### Phase-3 demo scenarios (WS4 enrichment; decision P32)
8. **S10 — PFE/MtM + intraday:** every exposure carries PFE ≥ NSE ≥ MtM > 0; anchor-date intraday snapshots are chronologically ordered and the final snapshot equals the daily close.
9. **S11 — Parameterized shock:** every stress scenario exposes shock parameters + authoring metadata; stressed = round-to-millions(base × (1 + shock_pct/100)) exactly.
10. **S12 — Temporary/pending limits + audit:** ≥1 TEMPORARY uplift (classified against its own amount, clearing the base breach) and ≥1 PENDING_APPROVAL record; limit-change audit chains link prior→new and terminate at the stored amount.
11. **S13 — Desk-level RWA:** desk rows sum to their business line and all desks sum to total RWA per period; the query surface reproduces the same totals.
12. **S14 — Documents/comments:** ≥1 Confluence-style document and ≥1 comment; all linked ticket keys/doc IDs resolve.
13. **V1 — AI-variance seeds:** deliberate metadata anomalies (STALE, LOW_COMPLETENESS, MISSING_OWNER, ORPHAN_LINEAGE) present and detectable by Atlatica variance (WS2).

### Failure scenarios
**F1** unavailable tool/service · **F2** ambiguous entity alias (≥2 candidates; never auto-resolved) · **F3** stale data (`data_quality=STALE`) · **F4** malformed/schema-invalid upstream response (via test hook) · **F5** conflicting values for the same fact across two systems. Required behaviour in all cases: transparent limitation reporting — never guesswork, never a fabricated answer.

## The expectations manifest (contract with seeds and tests)
Generated by [data/seeds](../../data/seeds/CLAUDE.md) alongside the data. For each scenario ID: the selected canonical IDs, dates/periods, the computed expected values (from the generated data), and the invariants to assert. Machine-readable (JSON/YAML). Regenerating seeds regenerates the manifest atomically; a scenario with no satisfying record fails generation.

## Non-goals
No fixed figures as requirements; no seed files here; no test code; no real institutions' data (business-name aliases only, per decision D10).

## Interfaces
Markdown scenario definitions with stable IDs (S1…S9, F1…F5) + the manifest schema definition (field list; the schema itself lives in [platform/contracts](../../platform/contracts/CLAUDE.md)).

## Data / grounding / security
Ground truth = generated data + manifest, verified by invariants. Fictional only.

## Acceptance criteria
- All scenarios defined by characteristics + invariants with stable IDs.
- Seed generation produces a manifest entry for every scenario; every invariant holds over the generated data (checked by the seed-consistency suite).

## Future test expectations
[tests/integration](../../tests/integration/CLAUDE.md) and [tests/evaluation](../../tests/evaluation/CLAUDE.md) load the manifest and assert both the invariants and end-to-end answers; browser acceptance executes S1, S2, one of S7–S9, and one failure scenario using manifest-selected records.

## Assumptions & Phase 5+
Assumption: characteristics above are satisfiable within the seed scale spec (no hard record cap — see [data/seeds](../../data/seeds/CLAUDE.md) sizing principle); if a characteristic proves unsatisfiable, adjust the scale spec (not the invariant) and record in decisions.md. Phase 3 adds scenarios for the enriched data (PFE/intraday, param-shock, temp/pending limits, desk-level RWA, documents/comments, AI-variance anomalies). Phase 4 (P34): multi-currency/FX scenarios S15–S16 (WS1) and a lineage-grounded context scenario S17 + V2 anomaly seeds (WS2). Phase 5+: richer scenario families, time-series stress paths.

## Before changing this component
Changing a characteristic or invariant requires synchronized updates to the seed generators, the manifest schema, and every consuming test; log in `docs/architecture/decisions.md`.

## Execution & verification
After seeding: validate the manifest against its schema, verify each scenario's invariants over the generated data via the public REST APIs, and confirm every scenario ID has ≥1 manifest entry. Complete when all scenario expectations are satisfiable end-to-end.
