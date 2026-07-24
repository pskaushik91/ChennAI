# data/canonical/ — Canonical Entity & Reference Model

## Purpose & boundary
Defines the single, stable, fictional reference model every component shares: entity registry, ID formats, aliases for entity resolution, scenario catalogue, reporting calendar, and source-system registry. This is the first implementation artifact of the whole POC (Phase-1 step 1, root §4, alongside [platform/contracts](../../platform/contracts/CLAUDE.md); minimal IDs for the slice first, breadth in Phase 2).

## Links
- Parent: [data/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Sibling: [seeds/](../seeds/CLAUDE.md) (realizes this model as data) · Field names: [platform/contracts](../../platform/contracts/CLAUDE.md)
- Alias resolution is served at query time by [knowledge/atlatica/retrieval](../../knowledge/atlatica/retrieval/CLAUDE.md), sourced from this model via [services/atlas-lineage](../../services/atlas-lineage/CLAUDE.md).

## Governing source documents
- [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) — entity examples (`GS_001_NYC`), field vocabulary
- [Hallucination prevention doc](<../../../ChennAI_hallucination prevention and data grounding.md>) — entity mapping as grounding mechanism 4

## What must be built later (ordered)
1. Machine-readable registry (YAML/JSON + loader) defining:
   - **Counterparties** (fictional; **25–40**, realistic mix of global banks, corporates, funds, sovereigns per the [seeds scale spec](../seeds/CLAUDE.md)). Must include entities whose aliases cover common business names — e.g. `GS_001_NYC` (aliases: "Goldman", "Goldman Sachs") and `DB_002_FRA` (aliases incl. "Deutsche", "Deutsche Bank") — for entity-resolution demos. Alias→ID mapping must be one-to-one and consistent across ALL systems (decision D10: real business names appear only as aliases of fictional demo entities; no figures are tied to these IDs). Include at least one deliberately ambiguous alias (two candidate entities) for failure scenario F2.
   - **Legal entities / sub-entities**: 2–5 per counterparty (for LimMon hierarchy).
   - **Portfolios & business lines** (~10 portfolios, 6–10 business lines, e.g. Global Fixed Income, Corporate Banking) and **products** (10–15, e.g. FX Derivatives, Fixed Income, Loans).
   - **Scenarios**: 8–12 with catalogue metadata (vintage, assumptions), including at least one historical replay (e.g. `SCN-2008-REPLAY`) and one rate shock (e.g. `SCN-RATE-300BP`).
   - **Calendar**: anchor as-of `2026-07-01`; daily dates covering the prior 60–90 days; 4–6 quarterly periods ending `2026-Q2`.
   - **Source systems**: `madrisk-credit`, `stress-analyzer`, `lms`, `marina`, `atlas-lineage`, `work-management` with display names matching source-doc terminology (MadRisk Credit, LimMon, Marina…).
   - **Ticket keys / releases**: JIRA-style prefix (e.g. `CHEN-###`), release IDs (e.g. `REL-2026.06`).
2. ID-format constants + validators exported for reuse by [platform/contracts](../../platform/contracts/CLAUDE.md).

## Non-goals
No metric values (NSE amounts, limits, RWA figures live in [seeds/](../seeds/CLAUDE.md)); no databases; no personal data; no real institutions' identifiers beyond alias strings.

## Interfaces
Owns the registry file(s) and loader API. Consumed by seed generators, atlas-lineage seeds, contracts validators, and tests.

## Data / grounding / security
This registry is the referential backbone: every cross-system record must use these IDs so answers reconcile across agents. Fictional only; no secrets.

## Acceptance criteria
- Registry loads and validates; every ID format documented; alias map resolves "Goldman"→`GS_001_NYC` and flags the ambiguous alias as multi-candidate.
- All six services' seeds and the lineage metadata reference only IDs defined here (integrity test).

## Future test expectations
Deterministic unit tests: registry validation, alias resolution incl. ambiguity, ID-format validators. No LLM.

## Phase 3 — larger universe & deeper calendar
- **Build:** grow the counterparty/legal-entity universe and extend the reporting calendar (more daily history + quarters) while keeping the registry the single source of IDs.
- **Tests:** registry validation still passes at the larger size; alias resolution (incl. the ambiguous alias) unchanged; zero orphan IDs across all systems.
- **Acceptance:** every new entity/date resolves consistently across services; deterministic build.

## Assumptions & Phase 5+
Assumptions: source-doc ID style `GS_001_NYC` retained; single currency (USD) through Phase 3. Phase 4 (WS1, P34): multi-currency with FX reference data — USD remains the reporting/threshold currency.

## Before changing this component
ID or alias changes break seeds, lineage, scenario docs, and tests simultaneously — coordinate updates to [seeds/](../seeds/CLAUDE.md), [docs/scenarios](../../docs/scenarios/CLAUDE.md), [services/atlas-lineage](../../services/atlas-lineage/CLAUDE.md), and re-run integrity tests; log in `docs/architecture/decisions.md`.

## Execution & verification
Run registry validation + alias tests; run the cross-system integrity check after seeding. Complete when the registry is the only source of IDs in the system (grep for hard-coded IDs outside data/).
