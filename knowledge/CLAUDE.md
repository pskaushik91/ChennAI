# knowledge/ — Knowledge & Lineage Layer

## Purpose & boundary
Container for the Atlatica knowledge layer — the POC's semantic grounding subsystem. Everything graph-related lives under [atlatica/](atlatica/CLAUDE.md); the graph is stored in a private SQLite database (nodes/edges tables, recursive CTEs for traversal — root rule 9; no graph database in the POC). Per root rule 5: this layer provides definitions, entity resolution, ownership, lineage, and semantic context; it **never** replaces live data APIs and never returns metric values.

## Links
- Parent: [Root specification](../CLAUDE.md)
- Child: [atlatica/](atlatica/CLAUDE.md) → [ingestion/](atlatica/ingestion/CLAUDE.md), [retrieval/](atlatica/retrieval/CLAUDE.md)
- Upstream data source: [services/atlas-lineage](../services/atlas-lineage/CLAUDE.md) REST API only.
- Downstream consumers: [agents/orchestrator](../agents/orchestrator/CLAUDE.md) and specialists via the retrieval API only — the graph store is never accessed by agents directly (root rule 2).

## Governing source documents
- [Atlatica documentation](<../../atlas_atlatica_documentation.md>) — the authoritative spec for this layer

## What must be built later (ordered)
1. Graph-store convention: a dedicated SQLite file (e.g. `knowledge/atlatica/graph.db`), path via env/config, git-ignored; schema = nodes, edges, aliases tables with indexes for lexical lookup and recursive-CTE traversal.
2. [ingestion/](atlatica/ingestion/CLAUDE.md) — offline import from atlas-lineage REST into the graph.
3. [retrieval/](atlatica/retrieval/CLAUDE.md) — query-time FastAPI service (port 8200) exposing lookup/resolution/traversal.

## Non-goals
Phase 1–2: deterministic lexical retrieval is the mandated baseline; no embeddings, no AI-variance detection. **Phase 3 adds** RAGi embeddings/semantic search (lexical stays the fallback, P26) and AI-variance detection behind the same retrieval API. Always: no live metric data, no direct agent/graph-store coupling; a dedicated graph database (Neo4j) is a Phase 5+ option behind the retrieval API (Phase 3 uses libSQL, P25).

## Interfaces
Only the retrieval REST API is public. Ingestion is an offline CLI. The graph-store SQLite file is a private implementation detail of this layer.

## Data / grounding / security
Graph content derives 100% from atlas-lineage (which derives from the canonical model) — no independently invented knowledge. The graph-store path comes from env/config.

## Acceptance criteria
- Graph populated deterministically from the atlas-lineage export; retrieval answers definition/resolution/lineage queries with provenance; both children meet their own criteria.

## Future test expectations
Ingestion round-trip counts; retrieval contract + behaviour tests; orchestrator integration tests exercising entity resolution. Deterministic; no LLM.

## Assumptions & roadmap (Phase 3 / Phase 5+)
Assumption: SQLite suffices for the POC graph (hundreds of nodes; recursive CTEs handle lineage depth easily). **Phase 3:** swap the graph store to **libSQL** (P25), add **RAGi** embeddings/semantic search on top of the lexical baseline (P26), **AI Variance** anomaly detection, and **incremental ingestion** (P27) — all behind the unchanged retrieval API. Phase 4 (WS2, P34): ingest the enriched universe (desks, documents, currencies/FX feed; deeper lineage chains, richer aliases, variance over the new node types) behind the same API. Phase 5+: a real graph DB behind that same API if scale demands.

## Before changing this component
Graph schema changes require synchronized updates to ingestion, retrieval, retrieval contracts in [platform/contracts](../platform/contracts/CLAUDE.md), and orchestrator expectations.

## Execution & verification
Run ingestion against seeded atlas-lineage; start retrieval; execute definition, resolution (incl. ambiguous), and lineage queries; run its test suites. Complete when children pass and agents consume only the retrieval API (grep check: nothing outside knowledge/ opens the graph-store database).
