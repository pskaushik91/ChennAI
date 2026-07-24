# knowledge/atlatica/ingestion/ — Offline Graph Ingestion Pipeline

## Purpose & boundary
The offline "AI Data Import" pipeline: reads the complete metadata export from the [atlas-lineage REST API](../../../services/atlas-lineage/CLAUDE.md) (never its SQLite) and builds the Atlatica graph store (SQLite; schema in [atlatica/CLAUDE.md](../CLAUDE.md)). A CLI batch job, not a service; it runs before agents start and can be re-run idempotently.

## Links
- Parent: [atlatica/](../CLAUDE.md) · Root: [../../../CLAUDE.md](../../../CLAUDE.md)
- Sibling: [retrieval/](../retrieval/CLAUDE.md) (consumes the graph this builds)
- Upstream: [services/atlas-lineage](../../../services/atlas-lineage/CLAUDE.md) catalogue/export endpoints

## Governing source documents
- [Atlatica documentation](<../../../../atlas_atlatica_documentation.md>) — AI Data Import + Processing Engine; Gap 1 (export into an AI-accessible instance), Gap 3 (descriptions: POC uses the seeded definition texts as descriptions — no LLM generation needed), Gap 4 (retrieval-oriented schema)

## What must be built later (ordered)
1. Export client: paginate through atlas-lineage domains, attributes, entity-mappings, ownership, lineage edges, data-quality (REST only, with retries and correlation IDs).
2. Transform: map records to the concept-node/relationship model; attach definition text, data-quality state, ownership; normalize IDs from [data/canonical](../../../data/canonical/CLAUDE.md).
3. Load: wipe-and-rebuild the graph-store SQLite file (schema + uniqueness constraints first), batch inserts, deterministic node IDs.
4. Verification step built into the CLI: node/edge counts vs export counts; spot-check the NSE lineage chain; non-zero entity mappings; exits non-zero on mismatch.
5. `make ingest` / CLI entry with clear logs (no secrets).

## Non-goals
Phase 1–2: no embedding generation, full wipe-rebuild only. **Phase 3 adds** an embeddings pass (RAGi, P26) and incremental delta upsert (P27) — the pipeline must still work without embeddings configured. Always: no query-time serving, no direct SQLite reads, no data invention (if the export lacks a field, the node lacks it explicitly).

## Interfaces
Consumes: atlas-lineage `/api/v1` catalogue endpoints. Produces: the populated graph (private to this subtree). CLI exit code + verification report are its public contract.

## Data / grounding / security
Every node/edge carries source-record identifiers so retrieval can cite provenance. Graph-store path + service URLs from env; never logged.

## Acceptance criteria
- Round-trip counts match export exactly; re-running produces an identical graph (idempotent).
- S5 chain (SLAM → Risk Engine → Netting → MadRisk Credit → NSE attribute) present and traversable.
- Ambiguous alias (F2) ingested as two `MAPS_TO` edges; STALE attribute (F3) carries its quality state.

## Future test expectations
Automated round-trip test in [tests/integration](../../../tests/integration/CLAUDE.md); unit tests for the transform layer with fixture exports. Deterministic; no LLM.

## Phase 3 — incremental ingestion + embeddings + variance enrichment (P25–P27)
- **Build:** write to the **libSQL** graph store (P25); add a **delta upsert** path (compute changed nodes/edges vs the current graph; `--full` keeps the wipe-rebuild, P27); add an **embeddings pass** that stores vectors on concept nodes for RAGi (P26); enrich nodes with **AI-variance** signals (quality/ownership/orphan flags) for retrieval to surface.
- **Tests:** delta run applies changes **without** a full rebuild and yields a graph **equivalent** to a full rebuild (extends the round-trip test); idempotent re-run is a no-op; embeddings present on attribute nodes when an embed model is configured (skipped deterministically when not).
- **Acceptance:** incremental ≡ full and faster; the NSE chain + ambiguous alias (F2) + STALE attribute (F3) still ingest correctly; no secrets in logs.

## Assumptions & Phase 5+
Assumption: POC-scale graph rebuilds are fast. Phase 4 (WS2, P34): map the enriched atlas-lineage universe (new node/edge types) through both the incremental and --full paths, re-proving delta ≡ full. Phase 5+: streaming/continuous sync, richer embedding models.

## Before changing this component
Transform changes must stay in lockstep with the graph schema in [atlatica/](../CLAUDE.md) and retrieval's queries — update both and rerun round-trip + retrieval tests.

## Execution & verification
With atlas-lineage seeded and running: run the CLI, confirm verification report passes, re-run and confirm idempotency, then run retrieval's S5 query. Complete when all pass.
