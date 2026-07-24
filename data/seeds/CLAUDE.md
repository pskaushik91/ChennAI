# data/seeds/ — Fictional Cross-System Mock Data Generation (Realistic Scale)

## Purpose & boundary
Deterministic Python generators producing a **compact but comprehensive** fictional dataset that resembles a major multinational bank's credit-risk data, plus the **expectations manifest** that maps scenario IDs to concrete generated records. **There is no hard record cap**; size is governed by the minimality principle below. Source-doc figures (87.3%, $412M, etc.) are illustrative of shape and magnitude only; **no figures are pinned**. Generators produce per-system seed artifacts; each service's own loader ingests them into its private SQLite DB. **No data is created during scaffolding.**

## Links
- Parent: [data/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Sibling dependency: [canonical/](../canonical/CLAUDE.md) (all IDs come from the registry)
- Scenario characteristics & manifest contract: [docs/scenarios](../../docs/scenarios/CLAUDE.md)
- Consumers: the six [services/](../../services/CLAUDE.md); lineage metadata feeds [services/atlas-lineage](../../services/atlas-lineage/CLAUDE.md) → [knowledge/atlatica/ingestion](../../knowledge/atlatica/ingestion/CLAUDE.md); the manifest feeds [tests/](../../tests/CLAUDE.md) and demos.

## Governing source documents
- [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) and [List of subagents](<../../../ChennAI_list of subagents.md>) — data shapes, field vocabulary, realistic magnitudes (illustrative examples, not required values)

## Scale & realism spec (binding targets; tune within reason, record in decisions.md)

**Sizing principle (replaces any record cap):** generate the *smallest* dataset that satisfies every bullet below and every scenario guarantee — no padding rows, no depth or breadth beyond what the spec and scenarios require. Note that daily as-of history dominates the count by construction: 25–40 counterparties × 60–90 days is ~1,500–3,600 counterparty-day exposure rows before products and limits, so an overall total in the **low single-digit thousands of logical rows** is expected and correct. This is a POC, not a load test.
- **Counterparties:** 25–40 fictional entities with a realistic mix (global banks, corporates, funds, sovereigns), each with 2–5 legal entities/sub-entities. Aliases per [canonical/](../canonical/CLAUDE.md), including business-name aliases and one deliberately ambiguous alias.
- **Reference breadth:** ~10 portfolios, 6–10 business lines, 10–15 products.
- **Time depth:** daily as-of history for exposures/limits covering the last **60–90 days** up to the anchor date (2026-07-01), plus **4–6 quarterly periods** for RWA/capital/HVAR reporting — enough for movement and trend questions.
- **madrisk-credit:** NSE/limit/utilization/collateral + product breakdowns per counterparty per as-of date. Utilization distribution realistic: majority < 70%, several at 70–85%, a few in the **85–100% warning band**, borderline cases near thresholds.
- **stress-analyzer:** 8–12 scenarios (historical replays, rate/FX/equity shocks) with assumptions and vintages; counterparty + portfolio stressed results and P&L for recent as-of dates, **each reconciling to base exposure**.
- **lms:** 100+ limit records across the entity » sub-entity » product hierarchy with expiries and approving authorities; mostly healthy utilization, a handful of WARNING-band records, **1–2 hard breaches, ≥1 soft breach**.
- **marina:** HVAR (per portfolio/period, with prior-period values), GSST aggregates linked to scenario IDs, RWA by category with Standardized/IRB split, capital ratios per period, and **movement attribution per quarter pair whose drivers sum exactly to the delta**.
- **atlas-lineage:** metadata dictionary covering the main metric families (NSE, limits, HVAR, GSST, RWA, capital ratios): definitions, domains, ownership, full transformation/lineage chains, entity alias mappings, data-quality metadata — including ≥1 attribute marked STALE (F3).
- **work-management:** 50–80 tickets across 2–3 epics and 4–6 sprints, 2–3 releases with categorized linked issues, ≥1 known issue, ≥1 blocker with explicit reason.
- **Internal consistency everywhere:** derived fields computed, not sampled (utilization = NSE/limit; rollups sum; cross-system records share canonical IDs and reconcile). No isolated fake records.

## Scenario guarantees & expectations manifest
1. The generator **guarantees** at least one record set satisfying every scenario characteristic in [docs/scenarios](../../docs/scenarios/CLAUDE.md) (S1–S9) and every failure seed (F2 ambiguous alias, F3 stale, F4 malformed-response record, F5 cross-system conflict pair). If random generation doesn't produce one, the generator constructs one — still with generated (not pinned) values.
2. After generation, it emits the **expectations manifest** (schema in [platform/contracts](../../platform/contracts/CLAUDE.md)): per scenario ID → selected canonical IDs, dates/periods, computed expected values, and invariants. Generation **fails** if any scenario has no satisfying records or any invariant is violated.

## What must be built later (ordered)
1. Generator package, one module per target system, driven by the canonical registry and a **fixed random seed** (fully deterministic run-to-run).
2. Realistic value models (plausible magnitudes per entity type, correlated across systems).
3. Scenario-guarantee pass + manifest emission.
4. Consistency checker (referential integrity, invariants, manifest validation) and a single `make seeds` entry point.

## Non-goals
No pinned source-doc figures as requirements; no SQLite writing (services own their DBs); no runtime serving; no personal/real data; no nondeterminism; no datasets beyond what the scale spec and scenario guarantees require (see sizing principle — this is a POC, not a load test).

## Interfaces
Owns: seed artifacts, generator CLI, consistency checker, expectations manifest. Consumed by service loaders, tests, and demo scripts.

## Data / grounding / security
The generated data + manifest are the ground truth all grounded answers and tests trace to. Fictional only.

## Acceptance criteria
- Deterministic regeneration (stable values run-to-run); no gratuitous volume — every table's row count is explainable as (entities in spec range) × (time depth in spec range), and no spec range is exceeded.
- Consistency checker green: referential integrity, all invariants (reconciliations, rollups, driver sums), realistic distributions present (warning band populated, breaches present).
- Manifest complete: every S1–S9/F1–F5 entry present and valid against its schema.

## Future test expectations
Seed-consistency suite (deterministic, no LLM) runs before any integration test; integration tests then verify manifest facts via each service's REST API.

## Phase 3 — deeper series, larger universe, AI-variance & richer per-system seeds
- **Build:** extend the generators for deeper daily/quarterly history and a larger entity universe; add **AI-variance anomaly seeds** (e.g. an orphan-lineage attribute, a low-completeness field) for Atlatica to flag; add the new per-system fields (PFE/intraday, shock params/authoring, temp/pending limits + audit, desk-level RWA, Confluence docs/comments) with reconciliation invariants; grow the expectations manifest accordingly.
- **Tests:** determinism (generate twice, byte-identical); consistency checker green over the new invariants; every new manifest scenario has satisfying records or generation fails.
- **Acceptance:** deterministic regeneration; all invariants + rollups + audit-trail integrity hold; AI-variance seeds present and manifest-recorded.

## Assumptions & Phase 5+
Assumptions: artifact format per service (JSON) recorded; "record" = a logical row/document. Phase 4 (P34): WS1 multi-currency + deterministic FX series (scenarios S15–S16); WS2 enriched lineage universe (desks, documents, FX feed; scenario S17 + V2 anomaly seeds).

## Before changing this component
Scale-spec or invariant changes require synchronized updates to [docs/scenarios](../../docs/scenarios/CLAUDE.md), the manifest schema, and dependent tests; reseed and rerun contract + integration suites.

## Execution & verification
Run the generator twice and diff (determinism); run the consistency checker + manifest validation; load all services and spot-check manifest facts via REST. Complete when all three pass.
