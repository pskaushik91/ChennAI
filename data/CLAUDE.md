# data/ — Canonical Model & Fictional Seed Data

## Purpose & boundary
Owns the single canonical entity/reference model shared by all systems ([canonical/](canonical/CLAUDE.md)) and the generation of the fictional cross-system seed data ([seeds/](seeds/CLAUDE.md)). **No data exists yet — this scaffold defines requirements only; data is created during future implementation.** This directory never runs services and never serves data at query time.

## Links
- Parent: [Root specification](../CLAUDE.md)
- Children: [canonical/](canonical/CLAUDE.md) · [seeds/](seeds/CLAUDE.md)
- Consumers: all six [services/](../services/CLAUDE.md) (load their seeds from here), [knowledge/atlatica/ingestion](../knowledge/atlatica/ingestion/CLAUDE.md) (indirectly, via the atlas-lineage API), [docs/scenarios](../docs/scenarios/CLAUDE.md) (defines the facts seeds must realize), [tests/](../tests/CLAUDE.md).

## Governing source documents
- [Underlying systems doc](<../../ChennAI_List of underlying systems exposing REST APIs.md>) — per-system data categories and example values
- [List of subagents](<../../ChennAI_list of subagents.md>) — worked figures (87.3% utilization, FX breach, RWA movement drivers)
- [Atlatica documentation](<../../atlas_atlatica_documentation.md>) — metadata/lineage concepts to seed

## What must be built later (ordered)
1. Canonical reference model (`canonical/`) — IDs, entities, aliases, anchor dates.
2. Seed generators (`seeds/`) — deterministic Python producing a realistic, MNC-bank-like dataset (no hard record cap; smallest dataset satisfying the scale spec in [seeds/](seeds/CLAUDE.md)) that reconciles with the canonical model, satisfies the scenario characteristics in [docs/scenarios](../docs/scenarios/CLAUDE.md), and emits the expectations manifest tests assert against.

## Non-goals
- No real customer/personal/account data; nothing presented as actual bank information — all figures fabricated for the fictional "Bank of Madras".
- No SQLite files committed to source control; databases are built by seed loaders at setup time.
- No query-time data serving (that is the services' job), no graph-store writes (that is ingestion's job, fed via the atlas-lineage REST API).

## Interfaces
Owns: canonical ID registry (machine-readable), seed generator CLI. Consumed by service seed loaders and tests.

## Data ownership & canonical IDs
This directory is the authority for: `counterparty_id`, `legal_entity_id`, `portfolio_id`, `business_line_id`, `product_id`, `scenario_id`, `report_date`, `ticket_key`, `release_id`, `source_system_id`. Anchor as-of date: **2026-07-01**, with prior data (2026-06-01/2026-06-30 and Q1-2026) sufficient to answer "why did it change?" questions. Currency: numeric USD everywhere; formatting only at response layer.

## Grounding / provenance / security
Seeded values ARE the ground truth every grounded answer must trace to. Cross-system consistency (same entity, reconciling totals) is what makes provenance meaningful. No secrets involved.

## Acceptance criteria
- One canonical model consumed by every system; zero orphan IDs (every cross-system reference resolves).
- Every scenario characteristic in [docs/scenarios](../docs/scenarios/CLAUDE.md) (S1–S9, F1–F5) is satisfied by the generated data, with a complete expectations manifest.
- Regenerating seeds is deterministic (stable IDs and values run-to-run).

## Future test expectations
Seed-consistency test suite (deterministic, no LLM): referential integrity across systems, scenario-characteristic and manifest assertions, reconciliation invariants (stress results vs base exposure; RWA movement drivers sum to the QoQ delta; hierarchy rollups).

## Phase 3 — data realism & scale
- **Build:** a larger entity universe + deeper time series; **AI-variance anomaly seeds** (feed Atlatica variance); and richer per-system data owned by each service (madrisk PFE/mark-to-market + intraday; stress parameterized shock computation + scenario authoring; lms temporary/pending limits + change-audit history; marina desk-level RWA + Snowflake-style query surface; work Confluence-style documents + comments).
- **Tests:** seed-consistency invariants extended to all new data (reconciliations, rollups, audit-trail integrity); the expectations manifest grows; **byte-identical regeneration** preserved.
- **Acceptance:** enriched dataset regenerates deterministically with every invariant green; every new field/record resolves to canonical IDs; the AI-variance seeds are present and detectable by Atlatica.

## Assumptions & Phase 5+
Assumption: the scale spec in [seeds/](seeds/CLAUDE.md) balances realism against POC weight; Phase 3 widens it. Phase 4 (WS1, P34): multi-currency + FX reference data — USD remains the reporting/threshold currency.

## Before changing this component
Any ID, scale-spec, or invariant change ripples to all six services' seeds, the scenario catalogue, the manifest, and test assertions — update [docs/scenarios](../docs/scenarios/CLAUDE.md) and reseed + rerun integration tests.

## Execution & verification
Run seed generation, load all services, run the seed-consistency suite (incl. manifest validation), then spot-check manifest facts through each service's public REST API (never via SQLite directly). Complete when consistency, invariant, and manifest assertions pass.
