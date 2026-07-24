# knowledge/atlatica/ — Atlatica: ATLAS-Powered Insight Engine (POC)

## Purpose & boundary
The POC implementation of **Atlatica**: transforms ATLAS metadata (served by [services/atlas-lineage](../../services/atlas-lineage/CLAUDE.md)) into an AI-queryable knowledge graph stored in a private SQLite database (nodes/edges tables), and exposes it through a retrieval API. Implements the source doc's "two-layer answer pattern": Atlatica supplies *what things mean and how they connect*; MCP tools supply *live values*. Split into [ingestion/](ingestion/CLAUDE.md) (offline) and [retrieval/](retrieval/CLAUDE.md) (query-time).

## Links
- Parent: [knowledge/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Children: [ingestion/](ingestion/CLAUDE.md) · [retrieval/](retrieval/CLAUDE.md)
- Upstream: [services/atlas-lineage](../../services/atlas-lineage/CLAUDE.md) · Contracts: [platform/contracts](../../platform/contracts/CLAUDE.md) (retrieval schemas)

## Governing source documents
- [Atlatica documentation](<../../../atlas_atlatica_documentation.md>) — components (AI Data Import, Processing Engine, ChennAI Integration; AI Variance deferred), gaps 1–4, graph examples

## Graph model (to implement)
Nodes are **concepts**: `Domain` (type: Core/FEED/API/REPORT/CALCULATION…), `Attribute` (name, physical name, definition, data-quality state), `System`, `Report`, `Owner`, `RiskBoundary`, `Entity` (canonical counterparties with alias properties), `Scenario`. Relationships: `CONTAINS`, `SOURCED_FROM`, `DERIVED_FROM`, `USED_IN`, `REPORTED_IN`, `OWNED_BY`, `MAPS_TO` (alias→entity), `IN_BOUNDARY`. Every node carries `source: "atlas-lineage"` + ingestion timestamp for provenance.

## What must be built later (ordered)
1. Graph schema + constraints (unique concept IDs), documented in `docs/architecture`.
2. [ingestion/](ingestion/CLAUDE.md) pipeline.
3. [retrieval/](retrieval/CLAUDE.md) service.

## Non-goals
Phase 1–2: deterministic lexical retrieval only, no embeddings, no AI Variance. **Phase 3 adds** RAGi embeddings/semantic search (on top of the lexical fallback, P26) and AI Variance behind the unchanged retrieval API. Always: no live metric values in the graph; no direct agent access to the graph store; no write API at query time; a dedicated graph database (e.g. Neo4j) remains a Phase 5+ option behind the retrieval API.

## Interfaces
Owns the graph schema. Public surface = retrieval API only. The graph-store SQLite file is internal to this subtree.

## Data / grounding / security
All graph content traces to atlas-lineage records (which trace to [data/canonical](../../data/canonical/CLAUDE.md)). Retrieval responses carry provenance (source records + graph path). Graph-store path from env/config only.

## Acceptance criteria
- Graph node/edge counts match the atlas-lineage export (round-trip).
- Scenario S5 answerable: NSE definition + full lineage chain + correct entity mapping retrieved with provenance.
- Ambiguous alias returns multi-candidate; unknown concept returns explicit not-found.

## Future test expectations
Ingestion round-trip tests, retrieval behaviour tests (found/ambiguous/not-found), integration with orchestrator resolution. Deterministic; no LLM.

## Phase 3 — semantic + libSQL + AI Variance + incremental (decisions P25–P27)
All changes stay **behind the unchanged retrieval API** (root rule 2):
- **libSQL graph (P25):** swap `graph_store.py` from `sqlite3` to `libsql-client` (mirror `memory/store.py`), preserving recursive-CTE traversal. **Acceptance:** existing retrieval behaviour tests pass against the libSQL store; graph node/edge counts unchanged.
- **RAGi semantic (P26):** embeddings + similarity ranking layered **on top of** the deterministic lexical baseline, which remains the fallback. **Tests/acceptance:** paraphrase queries (e.g. "risk-weighted assets" → `ATTR-RWA`) rank correctly; lexical fallback deterministic when embeddings are unavailable.
- **AI Variance:** metadata anomaly detection (STALE/low-completeness attributes, missing ownership, orphan lineage) surfaced via retrieval flags/endpoint. **Acceptance:** surfaces ≥1 seeded anomaly (the STALE `ATTR-HVAR` + a seeded orphan).
- **Incremental ingestion (P27):** delta upsert vs the current graph, `--full` retains rebuild. **Acceptance:** a delta run is equivalent to a full rebuild and faster (round-trip equivalence test).

## Assumptions & Phase 5+
Assumptions: nodes/edges graph, idempotent ingestion. Phase 4 (WS2, P34): enriched-universe ingestion (new node/edge types for desks, documents, currencies/FX feed), deeper lineage, richer aliases, variance over the new types — endpoint contracts unchanged. Phase 5+: a dedicated graph DB (e.g. Neo4j) behind the same retrieval API only if scale outgrows libSQL.

## Before changing this component
Graph-schema changes require updating both children, retrieval contracts in [platform/contracts](../../platform/contracts/CLAUDE.md), and the orchestrator's resolution flow; log in decisions.md.

## Execution & verification
Ingest seeded metadata → verify counts → start retrieval → run S5 + F2 queries → run test suites. Complete when both children's acceptance criteria pass.
