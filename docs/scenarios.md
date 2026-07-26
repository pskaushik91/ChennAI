# Demo & Evaluation Scenario Catalogue

Scenarios are defined as **required characteristics and invariants, never fixed figures.** The seed
generators produce the data and emit an **expectations manifest** mapping each scenario ID to the
concrete seeded records and their computed values. Tests, demos, and browser verification assert
against the manifest.

Figures in the source architecture documents (87.3% utilization, $412M vs $400M, "uplift 0.48%") are
illustrative of shape and magnitude only — decision D9.

Realized by [data/seeds](../data/CLAUDE.md); consumed by [tests/](../tests/CLAUDE.md) and the browser
demo script. IDs come from [data/canonical](../data/CLAUDE.md).

## Demo scenarios

| ID | Required characteristics | Invariants |
|---|---|---|
| **S1** NSE warning | ≥1 counterparty whose NSE utilization at the anchor date is in the **warning band (>85%, ≤100%)** — WARNING, not breach. Prior-date values present so "why did it change?" is answerable. | `utilization = NSE/limit` |
| **S2** LimMon hard breach | ≥1 counterparty with a **product-level sub-limit in HARD breach** (utilized > limit) while its entity-level limit is not breached; ≥1 separate **soft** breach elsewhere. | Hierarchy rolls up consistently; severity matches the stored hard/soft classification; **the answer's status is the worst level, code-computed — a clean entity row above a breached sub-limit must never read as "no breach"** (P46) |
| **S3** Stress scenario | ≥1 historical replay and ≥1 rate shock, with counterparty and portfolio stressed results. | **Stressed results reconcile to the madrisk base exposure** (base echoed in the result; uplift arithmetic consistent) |
| **S4** Capital / RWA | HVAR, GSST, RWA by category, capital ratios, and QoQ RWA movement. | **Movement drivers sum exactly to the period delta**; category RWA sums to total; ratios consistent across periods |
| **S5** Lineage | The NSE metric family has a complete chain (source feed → transformations → owning system), an authoritative definition, and correct entity mapping. | Chain traversable end-to-end |
| **S6** Work management | ≥2 epics with child issues, sprint history, ≥2 releases with categorized linked issues, ≥1 known issue, ≥1 blocker with an explicit reason. | All ticket keys canonical and resolvable |
| **S7–S9** Cross-domain | Questions needing ≥2 specialists whose records share canonical IDs: (a) NSE warning + limit status for the same counterparty; (b) RWA movement + rate-shock GSST for the same period; (c) latest release contents + open blockers. | The combined answer reconciles; every claim traceable to its source system |

### Enriched-data scenarios (Phase 3, P32)
| ID | Required characteristics / invariants |
|---|---|
| **S10** PFE/MtM + intraday | Every exposure carries PFE ≥ NSE ≥ MtM > 0; anchor-date intraday snapshots are chronologically ordered and the **final snapshot equals the daily close** |
| **S11** Parameterized shock | Every scenario exposes shock parameters + authoring metadata; `stressed = round_to_millions(base × (1 + shock_pct/100))` exactly |
| **S12** Temporary/pending limits | ≥1 TEMPORARY uplift (classified against its own amount, clearing the base breach) and ≥1 PENDING_APPROVAL record; audit chains link prior→new and terminate at the stored amount |
| **S13** Desk-level RWA | Desk rows sum to their business line and all desks sum to total RWA per period; the query surface reproduces the same totals |
| **S14** Documents/comments | ≥1 Confluence-style document and ≥1 comment; all linked ticket keys and doc IDs resolve |
| **V1** AI-variance seeds | Deliberate metadata anomalies (STALE, LOW_COMPLETENESS, MISSING_OWNER, ORPHAN_LINEAGE) present and detectable by Atlatica variance |

### Multi-currency & context scenarios (Phase 4, P34/P35)
**S15–S16** multi-currency + FX: money-bearing responses carry native currency + FX provenance as
additive fields; USD remains the reporting and threshold currency. **S17** lineage-grounded context
over the enriched universe, plus **V2** anomaly seeds covering the new node types.

### Multi-date trend scenarios (P41)
Every date-stamped system carries **complete** data at each reporting snapshot (`2026-04-30`,
`2026-05-31`, `2026-06-30`, plus the `2026-07-01` anchor as "current"), published as `snapshot_dates`
in the registry and the manifest. Trend answers call a dated tool **once per date** — no new tools.

| ID | Required characteristics | Invariants |
|---|---|---|
| **S18** NSE utilization trend | One counterparty has an exposure record at **every** snapshot date; utilization rises monotonically, starting below the warning threshold and ending inside the warning band. | `utilization_pct == round(nse/limit*100, 4)` at each point; every snapshot date fully populated, so a comparison never pits a complete date against a partial one |
| **S19** Limit-breach emergence | The S2 hard-breach product sub-limit exists at every snapshot date and moves **NONE → WARNING → BREACH**, so "is this new?" is answerable. | Utilization rises monotonically; `breach_status` is code-computed from utilized vs limit at each date, never narrated; the anchor-date state is unchanged from S2 |
| **S20** Stressed-exposure trend | One scenario re-run at every snapshot date. | `base_nse_usd` at each date equals the madrisk NSE **at that same date**; `uplift_pct` is materially constant across dates; stressed moves in the same direction as base — so the movement is attributable to exposure, not to the scenario |

## Failure scenarios
**F1** unavailable tool/service · **F2** ambiguous entity alias (≥2 candidates; never auto-resolved) ·
**F3** stale data (`data_quality=STALE`) · **F4** malformed/schema-invalid upstream response (via the
test hook) · **F5** conflicting values for the same fact across two systems.

Required behaviour in every case: **transparent limitation reporting — never guesswork, never a
fabricated answer.**

## The expectations manifest
Generated by [data/seeds](../data/CLAUDE.md) alongside the data; schema in
[platform/contracts](../platform/CLAUDE.md). For each scenario ID: the selected canonical IDs, dates
and periods, the computed expected values, and the invariants to assert. Regenerating the seeds
regenerates the manifest atomically, and **generation fails if any scenario has no satisfying record.**

## Changing a scenario
A characteristic or invariant change requires synchronized updates to the seed generators, the
manifest schema, and every consuming test — and a `docs/architecture/decisions.md` entry. If a
characteristic proves unsatisfiable, adjust the scale spec, not the invariant.
