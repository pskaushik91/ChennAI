# knowledge/ — Atlatica Knowledge & Lineage Layer
> Component of **ChennAI** · map: [root CLAUDE.md](../CLAUDE.md) · records: [decisions](../docs/architecture/decisions.md) · [status](../docs/implementation-status.md)

## What it is
**Atlatica** — ChennAI's semantic grounding subsystem. It turns ATLAS metadata (served by the
[atlas-lineage service](../services/CLAUDE.md)) into an AI-queryable knowledge graph and exposes it
through one retrieval API. Two halves under `atlatica/`:

- **`ingestion/`** — an offline CLI ("AI Data Import") that reads the complete metadata export from
  the atlas-lineage **REST API** (never its SQLite) and builds the graph. Idempotent; delta upsert by
  default with `--full` for a wipe-and-rebuild (P27). Also writes embeddings and AI-variance signals.
- **`retrieval/`** — a FastAPI service (port in `config/services.toml`) that is **the only agent-facing adapter to the
  graph store** (root rule 2): concept search, entity resolution, lineage traversal, variance.

Storage is a private **libSQL** database (P25) with `nodes`/`edges` tables and recursive CTEs for
traversal — no graph database in ChennAI. Its path is a private implementation detail of this subtree;
nothing outside `knowledge/` may open it.

## Binding rules
- **Context, not data (root rule 5).** Atlatica supplies *what things mean and how they connect* —
  definitions, entity resolution, ownership, lineage, semantic context. It **never** returns a live
  metric value and never replaces a data API. Value questions belong to the MCP tools. This is the
  source doc's "two-layer answer pattern".
- **No invented knowledge.** Every node and edge traces to an atlas-lineage record (which traces to
  [data/canonical](../data/CLAUDE.md)) and carries its source identifiers + ingestion timestamp, so
  retrieval can cite provenance. If the export lacks a field, the node lacks it — explicitly.
- **Resolution outcomes are explicit:** `RESOLVED | AMBIGUOUS | NOT_FOUND`. **`AMBIGUOUS` returns all
  candidates and never auto-picks** (failure scenario F2). Ambiguity is a result state, not an error.
  What matches an Entity is not decided here: `retrieval/store.py::resolve_entity` uses
  [data/](../data/CLAUDE.md)'s `lookup_keys`, so retrieval and the agents' resolver agree (P79).
- **Lexical retrieval is the deterministic baseline; semantic is additive.** RAGi embeddings and
  similarity ranking (P26) layer *on top of* normalized exact + alias + token-overlap matching, which
  stays the fallback whenever embeddings are unconfigured or unavailable. Ranking stays explainable —
  responses return the matched-on fields. A name inside a question matches as whole words, ignoring
  case and hyphens, and the most specific name wins (P88). Embedding calls go through the one shared client; there is
  no other LLM call anywhere in this layer. The embedder lives in **`atlatica/embedding.py`**
  (`Embedder`, `default_embedder()`), imported by both halves — retrieval never imports the
  ingestion CLI (T2.5); a fallback to lexical-only is logged with the exception type (BUG-12).
- **Ingestion is per node family.** `transform` runs `_domain_nodes` → `_attribute_nodes` →
  `_entity_nodes` → `_lineage_nodes` → `_enriched_nodes` → `_embed` over one `_Graph` of `NodeRow`s,
  a frozen dataclass whose fields are asserted equal to `graph_store.NODE_COLUMNS`.
- **Read-only at query time.** No graph writes from retrieval, no direct consumption by the chat UI.
- **Fail honestly.** Empty or unavailable graph → `/ready` fails and queries return
  `UPSTREAM_UNAVAILABLE`, so the agent reports a limitation rather than guessing.

## Graph model
Nodes are **concepts**: `Domain` (Core/FEED/API/REPORT/CALCULATION…), `Attribute` (name, synonyms,
physical name, definition, data-quality state), `System`, `Report`, `Owner`, `RiskBoundary`, `Entity`
(canonical counterparties with alias properties), `Scenario`, plus the Phase-4 enriched types (desks,
documents, currencies, the FX feed). Relationships: `CONTAINS`, `SOURCED_FROM`, `DERIVED_FROM`,
`USED_IN`, `REPORTED_IN`, `OWNED_BY`, `MAPS_TO` (alias→entity), `IN_BOUNDARY`.

## Interfaces
The retrieval REST API is the only public surface — routes are generated into
[docs/contracts/tool-catalogue.md](../docs/contracts/tool-catalogue.md); shapes live in
[platform/contracts](../platform/CLAUDE.md). Ingestion's public contract is its CLI exit code and
verification report (`make ingest` / `make ingest-full`). Consumers: the
[orchestrator](../agents/CLAUDE.md) via LLM-callable knowledge tools, and specialists needing
definitions or lineage.

## Verification
Ingest against seeded atlas-lineage, then check the round-trip: node/edge counts match the export, a
re-run is a no-op, and a **delta run is equivalent to a full rebuild**. Start retrieval and run the
acceptance queries: `search("NSE")` returns the NSE attribute with its definition; the NSE lineage
chain (SLAM feed → Risk Engine → Netting → MadRisk Credit) is traversable with transformations;
`resolve("Goldman")` → `RESOLVED GS_001_NYC`; the seeded ambiguous alias → `AMBIGUOUS` with 2
candidates; an unknown alias → `NOT_FOUND`; the STALE attribute carries its quality state (F3); and
variance surfaces the seeded anomalies. Paraphrase recall (e.g. "risk-weighted assets" → `ATTR-RWA`)
must beat lexical, and the lexical fallback must be deterministic with embeddings off.

Grep check: nothing outside `knowledge/` opens the graph-store database.

**Before changing:** a graph-schema change requires synchronized updates to ingestion, retrieval,
the retrieval contracts in [platform/contracts](../platform/CLAUDE.md), and the orchestrator's
resolution flow — rerun the round-trip + retrieval suites and log it in
`docs/architecture/decisions.md`.

**Phase 5+ (recorded, not scheduled):** a dedicated graph DB (Neo4j) behind this same retrieval API
if scale outgrows libSQL — the stable API is what makes that swap contained; learned/cross-encoder
ranking; streaming ingestion.
