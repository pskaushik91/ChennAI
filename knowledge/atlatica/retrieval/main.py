"""Atlatica retrieval FastAPI app (port 8200) — the only agent-facing adapter to the graph.

Returns meaning and structure (definitions, entity resolution, lineage), never live metric
values. If the graph is empty/unavailable, /ready fails and queries report the limitation.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from chennai_platform.contracts import (
    ConceptDetailResponse,
    ConceptMatch,
    ConceptSearchResponse,
    DataQuality,
    EntityResolveResponse,
    LineageTraversalResponse,
    ResolvedEntity,
    RetrievalLineageEdge,
    RetrievalProvenance,
    VarianceFlag,
    VarianceResponse,
)
from chennai_platform.observability import get_logger
from chennai_platform.shared.errors import NotFoundError, UpstreamUnavailableError
from chennai_platform.shared.service import correlation_id_of, install_common
from fastapi import APIRouter, Depends, FastAPI, Query, Request

from knowledge.atlatica.embedding import default_embedder
from knowledge.atlatica.graph_store import GraphConnection, graph_ready
from knowledge.atlatica.retrieval import store

logger = get_logger("atlatica-retrieval")
SOURCE = "atlatica"


def _prov(conn, node_ids, source_refs) -> RetrievalProvenance:
    return RetrievalProvenance(
        graph_node_ids=list(node_ids),
        source_records=[r for r in source_refs if r],
        ingested_at=store.ingested_at(conn),
    )


def _env(request: Request, conn) -> dict:
    return {
        "source_system": SOURCE,
        "as_of_date": store.ingested_at(conn)[:10],
        "data_quality": DataQuality.COMPLETE,
        "correlation_id": correlation_id_of(request),
    }


async def graph_conn() -> AsyncIterator[GraphConnection]:
    """FastAPI dependency: the graph must be ingested, then one connection per request (R-20)."""
    if not graph_ready():
        raise UpstreamUnavailableError("Atlatica graph is not available (run ingestion).",
                                       details={"component": "atlatica-graph"})
    conn = store.connect()
    try:
        yield conn
    finally:
        conn.close()


router = APIRouter()
GraphConn = Annotated[GraphConnection, Depends(graph_conn)]


def create_app(embedder: store.Embedder = None, use_default_embedder: bool = True) -> FastAPI:
    app = FastAPI(title="Atlatica Retrieval", version="0.1.0")
    # RAGi (P26): the embedder comes from config (OPENAI_EMBED_MODEL) unless injected by
    # tests. None → the deterministic lexical baseline serves every query.
    app.state.embedder = default_embedder() if embedder is None and use_default_embedder else embedder
    install_common(app, "atlatica-retrieval", ready_checks={"graph": graph_ready})
    app.include_router(router)
    return app


@router.get("/api/v1/concepts/search", response_model=ConceptSearchResponse)
async def concepts_search(request: Request, conn: GraphConn, q: str = Query(..., min_length=1)):
    matches, mode = store.search_concepts(conn, q, embedder=request.app.state.embedder)
    items = [ConceptMatch(concept_id=m["concept_id"], kind=m["kind"], name=m["name"],
                          definition=m["definition"], matched_on=m["matched_on"], score=m["score"])
             for m in matches]
    return ConceptSearchResponse(
        query=q, status="OK" if items else "NOT_FOUND", items=items, search_mode=mode,
        provenance=_prov(conn, [m["concept_id"] for m in matches],
                         [m["source_ref"] for m in matches]),
        **_env(request, conn),
    )


@router.get("/api/v1/entities/resolve", response_model=EntityResolveResponse)
async def entities_resolve(request: Request, conn: GraphConn, name: str = Query(..., min_length=1)):
    res = store.resolve_entity(conn, name)
    entity = ResolvedEntity(**res["entity"]) if res["entity"] else None
    candidates = [ResolvedEntity(**c) for c in res["candidates"]]
    node_ids = ([entity.counterparty_id] if entity else [c.counterparty_id for c in candidates])
    return EntityResolveResponse(
        name=name, status=res["status"], entity=entity, candidates=candidates,
        provenance=_prov(conn, node_ids, node_ids), **_env(request, conn),
    )


@router.get("/api/v1/concepts/{concept_id}", response_model=ConceptDetailResponse)
async def concept_detail(request: Request, conn: GraphConn, concept_id: str):
    c = store.concept(conn, concept_id)
    if c is None:
        raise NotFoundError(f"Unknown concept '{concept_id}'.", details={"concept_id": concept_id})
    return ConceptDetailResponse(
        concept_id=c["concept_id"], kind=c["kind"], name=c["name"], definition=c["definition"],
        domain=c["domain"], owner=c["owner"], attribute_data_quality=c["data_quality"],
        physical_names=c["physical_names"],
        variance_flags=store.flags_for_concept(conn, concept_id),
        provenance=_prov(conn, [c["concept_id"]], [c["source_ref"]]), **_env(request, conn),
    )


@router.get("/api/v1/variance", response_model=VarianceResponse)
async def variance(request: Request, conn: GraphConn):
    """AI Variance: metadata anomalies detected over the ingested graph (WS2)."""
    flags = store.variance_flags(conn)
    return VarianceResponse(
        items=[VarianceFlag(**f) for f in flags], total=len(flags),
        provenance=_prov(conn, sorted({f["concept_id"] for f in flags}),
                         sorted({f["concept_id"] for f in flags})),
        **_env(request, conn),
    )


@router.get("/api/v1/lineage/{concept_id}", response_model=LineageTraversalResponse)
async def lineage(request: Request, conn: GraphConn, concept_id: str, direction: str = Query("upstream"),
                  depth: int = Query(6, ge=1, le=12)):
    if store.concept(conn, concept_id) is None:
        raise NotFoundError(f"Unknown concept '{concept_id}'.", details={"concept_id": concept_id})
    edges = store.lineage(conn, concept_id, direction, depth)
    node_ids = {concept_id} | {e["to_node"] for e in edges} | {e["from_node"] for e in edges}
    return LineageTraversalResponse(
        concept_id=concept_id, direction=direction,
        edges=[RetrievalLineageEdge(**e) for e in edges],
        provenance=_prov(conn, sorted(node_ids), []), **_env(request, conn),
    )


app = create_app()
