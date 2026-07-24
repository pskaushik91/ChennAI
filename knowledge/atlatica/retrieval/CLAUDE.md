# knowledge/atlatica/retrieval/ — Query-Time Knowledge Retrieval Service

## Purpose & boundary
The query-time face of Atlatica: a FastAPI service (port **8200**) that is **the only agent-facing adapter to the Atlatica graph store** (root rule 2). Provides concept lookup, entity resolution, lineage/graph traversal, and ownership/definition context — with explicit not-found and ambiguous outcomes. It returns *meaning and structure*, never live metric values.

## Links
- Parent: [atlatica/](../CLAUDE.md) · Root: [../../../CLAUDE.md](../../../CLAUDE.md)
- Sibling: [ingestion/](../ingestion/CLAUDE.md) (builds the graph this reads)
- Contracts: [platform/contracts](../../../platform/contracts/CLAUDE.md) (retrieval request/response schemas)
- Consumers: [agents/orchestrator](../../../agents/orchestrator/CLAUDE.md) (entity resolution, decomposition context) and specialists needing definitions/lineage.

## Governing source documents
- [Atlatica documentation](<../../../../atlas_atlatica_documentation.md>) — query-time process, semantic pre-grounding
- [Hallucination prevention doc](<../../../../ChennAI_hallucination prevention and data grounding.md>) — mechanism 4 (entity/metric resolution before tool calls)

## What must be built later (ordered)
1. **Deterministic lexical retrieval** (mandatory baseline, decision D6): normalized exact + alias + token-overlap matching over concept names, aliases, and definition text. Works with no vector DB and no embedding model. Ranking must be deterministic and explainable (matched-on fields returned).
2. Endpoints (`/api/v1`, health/ready, standard envelope + error shape):
   - `GET /concepts/search?q=` → ranked concept matches with matched-field explanation; empty → explicit `NOT_FOUND` semantics.
   - `GET /entities/resolve?name=` → `{status: RESOLVED|AMBIGUOUS|NOT_FOUND, entity|candidates[]}` — AMBIGUOUS returns all candidates and never auto-picks.
   - `GET /concepts/{id}` → definition, domain, owner, data-quality, physical names.
   - `GET /lineage/{concept_id}?direction=upstream|downstream&depth=` → path(s) with relationship types and transformation descriptions (recursive-CTE traversal over the edges table).
3. Provenance on every response: graph node IDs + originating atlas-lineage record refs + ingestion timestamp.
4. OpenAPI, contract tests, behaviour tests.

## Non-goals
No live data (no NSE values, limits, RWA — redirect such queries to MCP tools by design); no graph writes; no LLM calls inside retrieval (embedding calls in Phase 3 go through the shared client and are optional — lexical stays the deterministic fallback, P26); no direct consumption by the chat UI. Phase 1–2 had no embeddings/AI-variance; **Phase 3 adds** both behind the unchanged API.

## Interfaces
Owns the four endpoints above + OpenAPI. Consumed via HTTP by agents only (the gateway does not wrap retrieval — agents call this service directly as their knowledge adapter; record this as the POC interpretation of "always-on knowledge layer", distinct from REST-system tools).

## Data / grounding / security
Reads only the ingested graph. If the graph is empty/unavailable, `/ready` fails and queries return `UPSTREAM_UNAVAILABLE` — agents must then report the limitation, not guess. Graph-store path from env/config.

## Acceptance criteria
- "NSE" search returns the NSE attribute/domain with definition (S5); resolve("Goldman") → RESOLVED `GS_001_NYC`; resolve(ambiguous alias) → AMBIGUOUS with 2 candidates; resolve(unknown) → NOT_FOUND.
- Lineage query returns the full seeded chain with transformations.
- All responses validate against retrieval contracts; deterministic across runs.

## Future test expectations
Contract tests; behaviour tests for the three resolution outcomes; integration tests with the orchestrator (F2 ambiguity flow); no LLM.

## Phase 3 — semantic search + AI-variance flags (decisions P25, P26)
- **Build:** add **embedding-backed semantic search + similarity ranking** to `store.py` **on top of** the deterministic lexical matcher, which stays the **fallback**; read the **libSQL** graph (P25). Add **AI-variance** flags to responses / a `/variance` view (STALE, low-completeness, missing-owner, orphan-lineage). Embeddings via the shared OpenAI-compatible client (optional `OPENAI_EMBED_MODEL`); vectors from the graph.
- **Tests:** paraphrase recall (e.g. "risk-weighted assets" → `ATTR-RWA`, "where does exposure come from" → NSE lineage) beats lexical; lexical fallback is deterministic and asserted when embeddings are off; variance surfaces the seeded anomalies; the three resolution outcomes (RESOLVED/AMBIGUOUS/NOT_FOUND) and the NSE lineage chain are unchanged.
- **Acceptance:** existing endpoint contracts unchanged (semantic is additive: score + `matched_on` still explainable); variance surfaces ≥1 seeded anomaly; all runs deterministic-capable.

## Assumptions & Phase 5+
Assumption: lexical + embeddings over the small POC graph is adequate; API shapes let a graph-DB backend slot in without contract changes. Phase 4 (WS2, P34): retrieval covers the enriched graph (new concept/entity types, deeper lineage traversal) behind unchanged endpoint contracts. Phase 5+: learned ranking, cross-encoder rerank.

## Before changing this component
Response-shape changes ripple to the orchestrator and evaluation tests — change [platform/contracts](../../../platform/contracts/CLAUDE.md) first, then here, then consumers; rerun retrieval + orchestrator suites.

## Execution & verification
Start after ingestion; hit health/ready; execute the four acceptance queries via HTTP; run contract + behaviour tests. Complete when all pass and nothing outside knowledge/ opens the graph-store database (grep check).
