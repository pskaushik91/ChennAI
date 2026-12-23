# data/ — Canonical Model & Fictional Seed Data
> Component of **ChennAI** · map: [root CLAUDE.md](../CLAUDE.md) · records: [decisions](../docs/architecture/decisions.md) · [status](../docs/implementation-status.md)

## What it is
- **`canonical/`** — the single, stable, fictional reference model every component shares: entity
  registry, ID formats, aliases, scenario catalogue, reporting calendar, source-system registry. It
  holds **no metric values**. `registry.json` is built by `data.canonical.build`.
- **`seeds/`** — deterministic Python generators that realize that model as a realistic cross-system
  dataset, plus the **expectations manifest** that maps each scenario ID to the concrete generated
  records. Generators emit per-system artifacts; each service's own loader ingests them.

This directory never runs a service and never serves data at query time.

## Binding rules

### Canonical IDs
This is the authority for `counterparty_id`, `legal_entity_id`, `portfolio_id`, `business_line_id`,
`product_id`, `scenario_id`, `report_date`, `ticket_key`, `release_id`, `source_system_id`. Every
cross-system record uses them, so answers reconcile across agents. Hard-coding an ID outside `data/`
is a defect.

**Constants:** anchor as-of `2026-07-01` with 60–90 days of daily history and 4–6 quarters behind it.
**Reporting snapshots (P41):** `2026-04-30`, `2026-05-31`, `2026-06-30` + the anchor as "current" —
defined once in `platform/chennai_platform/shared/calendar.py`, published as `calendar.snapshot_dates`
and manifest `snapshot_dates`. Money numeric in USD; formatted only at the response layer.

**Aliases (D10):** real business names (e.g. "Goldman", "Deutsche Bank") appear **only** as aliases of
fictional demo entities such as `GS_001_NYC` — no figure is tied to a real institution. At least one
deliberately ambiguous alias with two candidates exists for failure scenario F2.

**Name resolution (P79):** `canonical/loader.py::lookup_keys` is the one statement of which strings
identify a counterparty — its ID, its display name and each alias, with and without a trailing
"(demo)" marker, compared case- and whitespace-insensitively. `Registry.resolve` and Atlatica's
`/entities/resolve` both match against it. A name two entities share is `ambiguous`, never picked.

**Metric synonyms (P88):** `seeds/gen_atlas.py::_SYNONYMS`. Each term names exactly one metric; the
seed-consistency suite fails on a shared one.

### Seed generation
- **Deterministic.** Fixed random seed; regeneration is byte-identical run-to-run. The determinism
  test generates twice and diffs.
- **No pinned figures.** Source-doc numbers (87.3%, $412M, "uplift 0.48%") are illustrative of shape
  and magnitude only — decision D9. Scenarios are defined by *characteristics and invariants*
  ([docs/scenarios.md](../docs/scenarios.md)); tests assert against the manifest, never against a
  number written in a spec.
- **Sizing principle, not a record cap (D11):** generate the *smallest* dataset satisfying every
  scenario guarantee and the scale spec below — no padding. Daily history dominates by construction
  (25–40 counterparties × 60–90 days), so low single-digit thousands of logical rows is expected and
  correct. This is a demo dataset, not a load test.
- **Derived fields are computed, never sampled.** `utilization = NSE/limit`; rollups sum; cross-system
  records share IDs and reconcile. No isolated fake records.
- **Scenario guarantee.** If random generation does not produce a record satisfying a scenario
  characteristic, the generator *constructs* one — still with generated, unpinned values. Generation
  **fails** if any scenario has no satisfying record or any invariant is violated.
- **Behaviour archetypes.** Each counterparty follows a deterministic archetype
  (`common.py:ARCHETYPES` — `STABLE`/`CLIMB`/`DETERIORATE`/`IMPROVE`/`VOLATILE`/`SPIKE_RECOVER`/`STEP`)
  that hits its target exactly on snapshot dates and interpolates with archetype-scaled noise between,
  so the book shows a realistic mix of names rather than one shared drift.

### Scale spec (binding targets; tune within reason, record in decisions.md)
- **Counterparties:** 25–40 fictional entities (global banks, corporates, funds, sovereigns), each
  with 2–5 legal entities/sub-entities.
- **Reference breadth:** ~10 portfolios, 6–10 business lines, 10–15 products, 8–12 scenarios
  (≥1 historical replay, ≥1 rate shock), multiple currencies with a deterministic daily FX series.
- **madrisk-credit:** utilization realistically distributed — majority < 70%, several 70–85%, a few in
  the **85–100% warning band**, borderline cases near thresholds.
- **lms:** 100+ limit records across the hierarchy, with 1–2 hard breaches and ≥1 soft breach.
- **marina:** HVAR with prior-period values, GSST linked to scenario IDs, RWA by category with
  Standardized/IRB split, capital ratios per period, movement drivers summing exactly to each delta.
- **atlas-lineage:** definitions, domains, ownership, full lineage chains, alias mappings, and
  data-quality metadata for the main metric families — including ≥1 STALE attribute (F3) and the
  seeded AI-variance anomalies (orphan lineage, low completeness, missing owner).
- **work-management:** 50–80 tickets across 2–3 epics and 4–6 sprints, 2–3 releases, ≥1 known issue,
  ≥1 blocker with an explicit reason, plus documents and comments.
- **Snapshot coverage (P41):** limits, stress results, and intraday snapshots are generated at
  **every** snapshot date, not just the anchor. Cross-system reconciliation holds at each one.

## Interfaces
Owns `registry.json` + its loader, the seed generator CLI (`make seeds`), the consistency checker,
and the expectations manifest (schema in [platform/contracts](../platform/CLAUDE.md)). Consumed by
the six service seed loaders, the [test suites](../tests/CLAUDE.md), and the demo scripts.

No SQLite files are committed; databases are built at setup time.

## Verification
`make seeds`, then the seed-consistency suite: referential integrity (zero orphan IDs), determinism
(generate twice, byte-identical), every invariant, and manifest validation — every scenario ID has at
least one valid entry. Then spot-check manifest facts through each service's **public REST API**,
never via SQLite.

**Before changing:** an ID, scale-spec, or invariant change ripples to all six services' seeds, the
scenario catalogue, the manifest schema, and every consuming test. Update
[docs/scenarios.md](../docs/scenarios.md) together with them, reseed, and rerun the contract +
integration suites; log it in `docs/architecture/decisions.md`.
