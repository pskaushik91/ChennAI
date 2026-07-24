# services/atlas-lineage/ — ATLAS Metadata & Lineage REST Façade

## Purpose & boundary
Simulates **ATLAS**, the metadata/lineage governance platform, as a REST façade: metadata dictionary (domains, attributes, definitions), entity alias mappings, ownership, field-level lineage chains, and data-quality metadata. Port **8105**, SQLite-backed, read-only. **This service is not the knowledge graph** — it is the *source* that [knowledge/atlatica/ingestion](../../knowledge/atlatica/ingestion/CLAUDE.md) reads to build the Atlatica graph, and it also serves on-demand lineage/metadata queries via the gateway.

## Links
- Parent: [services/](../CLAUDE.md) (shared conventions) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Contracts: [platform/contracts](../../platform/contracts/CLAUDE.md) · Seeds: [data/seeds](../../data/seeds/CLAUDE.md) · IDs/aliases: [data/canonical](../../data/canonical/CLAUDE.md)
- Consumers: [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md) (`lineage.*` tools) **and** [knowledge/atlatica/ingestion](../../knowledge/atlatica/ingestion/CLAUDE.md) (offline ingestion — the only non-gateway consumer, per root rule 2).

## Governing source documents
- [Atlatica documentation](<../../../atlas_atlatica_documentation.md>) — ATLAS concepts: domains (Core/FEED/API/REPORT/CALCULATION…), attributes, lineage, ownership, risk boundaries
- [Underlying systems doc](<../../../ChennAI_List of underlying systems exposing REST APIs.md>) — System 5 (dual role: REST + KG source)

## What must be built later (ordered)
1. SQLite schema: domains (name, type, owning system), attributes (name, physical name, type, definition text, domain, data-quality state), entity_mappings (alias → canonical ID, incl. one ambiguous alias for F2), ownership (steward, owning system, risk boundary), lineage_edges (from-node, to-node, relationship: SOURCED_FROM/DERIVED_FROM/USED_IN/REPORTED_IN, transformation description).
2. Seed loader from [data/seeds](../../data/seeds/CLAUDE.md) (includes the NSE chain: SLAM feed → Risk Engine → Netting → MadRisk Credit; one STALE-marked attribute for F3).
3. Endpoints:
   - `GET /api/v1/definitions?term|attribute_id` → definition, domain, owner.
   - `GET /api/v1/entity-mappings?alias` → canonical ID(s); multi-candidate result for ambiguous aliases (never silently picks one).
   - `GET /api/v1/lineage?attribute_id&direction=upstream|downstream` → edge chain with transformations.
   - `GET /api/v1/domains`, `GET /api/v1/attributes?domain_id` → paginated catalogue (used by ingestion's full export).
   - `GET /api/v1/data-quality?attribute_id|system_id` → quality metadata.
4. OpenAPI, health/ready, contract tests, smoke script.

## Non-goals
No graph traversal semantics/semantic search (that is [knowledge/atlatica/retrieval](../../knowledge/atlatica/retrieval/CLAUDE.md)), no graph store, no embeddings, no live metric values (it maps and defines data; it never returns NSE amounts), no writes.

## Interfaces
Endpoints above + OpenAPI. The catalogue endpoints must support a complete, paginated export so ingestion is reproducible.

## Data ownership & storage
Owns `atlas_lineage.sqlite`. Authoritative (at runtime) for definitions, mappings, ownership, lineage edges, quality metadata — all seeded from the canonical model. `source_system="atlas-lineage"` (display: "Atlas/Lineage").

## Grounding / provenance / observability
This service powers grounding for everyone else (entity resolution, definitions), so its own responses must be impeccably enveloped and deterministic; ambiguity is an explicit result state, not an error; correlation-ID logging.

## Acceptance criteria
- "Goldman" mapping returns exactly `GS_001_NYC`; the seeded ambiguous alias returns 2 candidates; unknown alias → `NOT_FOUND`.
- NSE lineage query returns the full seeded chain with transformations (scenario S5).
- Full catalogue export is complete and stable (ingestion round-trip test).

## Future test expectations
Contract tests, smoke script, ingestion round-trip test (export → graph → counts match), F2/F3 evaluation dependencies. Deterministic; no LLM.

## Phase 3 — AI-variance inputs + completeness metrics
- **Build:** enrich attribute/lineage metadata with the inputs Atlatica's AI Variance needs — completeness scores, ownership presence, and deliberately seeded anomalies (e.g. an orphan-lineage attribute, a low-completeness field) — served read-only via the existing catalogue/quality endpoints.
- **Tests:** contract tests for the new quality fields; the seeded anomalies are present and exportable; the full catalogue export (used by ingestion) stays complete and stable.
- **Acceptance:** variance inputs retrievable via HTTP; ingestion round-trip still matches; the seeded anomalies flow through to retrieval's variance flags.

## Assumptions & Phase 5+
Assumption: explicit lineage edges. Phase 4 (WS2, P34): enriched lineage universe via seeds (FX feed, desks, documents; deeper chains, richer aliases) with no breaking schema change. Phase 5+: risk-boundary reporting, computed completeness at scale.

## Before changing this component
Schema changes break both the gateway `lineage.*` tools **and** Atlatica ingestion — update [knowledge/atlatica/ingestion](../../knowledge/atlatica/ingestion/CLAUDE.md), [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md), contracts, docs, and rerun the round-trip test.

## Execution & verification
Start on 8105, health/ready, curl mappings (resolved + ambiguous), definitions, and the NSE lineage chain; run contract tests + round-trip export check. Complete when all pass via HTTP only.
