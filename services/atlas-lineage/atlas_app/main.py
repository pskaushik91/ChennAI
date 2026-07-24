"""ATLAS / Lineage FastAPI app: metadata dictionary, entity mappings, lineage over SQLite.

Maps and defines data; never returns live metric values. Ambiguity is an explicit result
state (AMBIGUOUS), never an error.
"""

from __future__ import annotations

from fastapi import FastAPI, Query, Request

from chennai_platform.contracts import (
    AttributeRecord,
    AttributesResponse,
    DataQualityRecord,
    DataQualityResponse,
    DefinitionsResponse,
    DomainRecord,
    DomainsResponse,
    EntityMappingsResponse,
    LineageEdge,
    LineageResponse,
    MappingCandidate,
    MetadataResponse,
)
from chennai_platform.shared.errors import NotFoundError, ValidationError
from chennai_platform.shared.service import envelope_kwargs, install_common

from . import db
from .settings import SOURCE_SYSTEM


def _attr(r) -> AttributeRecord:
    return AttributeRecord(
        attribute_id=r["attribute_id"], name=r["name"], physical_name=r["physical_name"],
        type=r["type"], definition=r["definition"], domain_id=r["domain_id"], owner=r["owner"],
        data_quality=r["data_quality"],
    )


def _mapping_status(rows) -> tuple[str, list[MappingCandidate]]:
    cands = [MappingCandidate(counterparty_id=r["counterparty_id"], display_name=r["display_name"]) for r in rows]
    if not cands:
        return "NOT_FOUND", []
    if len(cands) == 1:
        return "RESOLVED", cands
    return "AMBIGUOUS", cands


def _lineage_edges(rows, direction: str) -> list[LineageEdge]:
    if direction == "downstream":
        return [LineageEdge(from_node=r["to_node"], to_node=r["from_node"],
                            relationship=r["relationship"], transformation=r["transformation"])
                for r in reversed(rows)]
    return [LineageEdge(from_node=r["from_node"], to_node=r["to_node"],
                        relationship=r["relationship"], transformation=r["transformation"]) for r in rows]


def create_app() -> FastAPI:
    app = FastAPI(title="ATLAS / Lineage Simulator", version="0.1.0")
    install_common(app, SOURCE_SYSTEM, db.db_ready)

    @app.get("/api/v1/definitions", response_model=DefinitionsResponse)
    async def definitions(request: Request, term: str | None = Query(None), attribute_id: str | None = Query(None)):
        if not term and not attribute_id:
            raise ValidationError("Provide 'term' or 'attribute_id'.", details={})
        conn = db.connect()
        try:
            rows = db.find_attribute(conn, term, attribute_id)
            if not rows:
                raise NotFoundError("No matching definition.", details={"term": term, "attribute_id": attribute_id})
            return DefinitionsResponse(items=[_attr(r) for r in rows],
                                       **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    @app.get("/api/v1/entity-mappings", response_model=EntityMappingsResponse)
    async def entity_mappings(request: Request, alias: str = Query(...)):
        conn = db.connect()
        try:
            status, cands = _mapping_status(db.mappings_for_alias(conn, alias))
            return EntityMappingsResponse(alias=alias, status=status, candidates=cands,
                                          **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    @app.get("/api/v1/lineage", response_model=LineageResponse)
    async def lineage(request: Request, attribute_id: str = Query(...),
                      direction: str = Query("upstream")):
        if direction not in ("upstream", "downstream"):
            raise ValidationError("direction must be 'upstream' or 'downstream'.", details={"direction": direction})
        conn = db.connect()
        try:
            rows = db.lineage_edges(conn, attribute_id)
            if not rows:
                raise NotFoundError(f"No lineage for attribute '{attribute_id}'.", details={"attribute_id": attribute_id})
            return LineageResponse(attribute_id=attribute_id, direction=direction,
                                   edges=_lineage_edges(rows, direction),
                                   **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    @app.get("/api/v1/domains", response_model=DomainsResponse)
    async def domains(request: Request, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
        conn = db.connect()
        try:
            rows, total = db.domains(conn, limit, offset)
            return DomainsResponse(
                items=[DomainRecord(domain_id=r["domain_id"], name=r["name"], type=r["type"],
                                    owning_system=r["owning_system"]) for r in rows],
                total=total, limit=limit, offset=offset,
                **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)),
            )
        finally:
            conn.close()

    @app.get("/api/v1/attributes", response_model=AttributesResponse)
    async def attributes(request: Request, domain_id: str | None = Query(None),
                         limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
        conn = db.connect()
        try:
            rows, total = db.attributes(conn, domain_id, limit, offset)
            return AttributesResponse(items=[_attr(r) for r in rows], total=total, limit=limit, offset=offset,
                                      **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    @app.get("/api/v1/catalog/entity-mappings")
    async def catalog_entity_mappings(request: Request, limit: int = Query(500, ge=1, le=1000),
                                      offset: int = Query(0, ge=0)):
        """Complete alias→entity export for Atlatica ingestion (not a gateway tool)."""
        conn = db.connect()
        try:
            rows, total = db.all_mappings(conn, limit, offset)
            return {
                "items": [{"alias": r["alias"], "counterparty_id": r["counterparty_id"],
                           "display_name": r["display_name"]} for r in rows],
                "total": total, "limit": limit, "offset": offset,
                **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)),
            }
        finally:
            conn.close()

    @app.get("/api/v1/graph/nodes")
    async def graph_nodes(request: Request, limit: int = Query(500, ge=1, le=1000),
                          offset: int = Query(0, ge=0)):
        """Enriched-universe graph nodes (Phase 4 WS2) for Atlatica ingestion; aliases as a JSON list."""
        import json as _json
        conn = db.connect()
        try:
            rows, total = db.graph_nodes(conn, limit, offset)
            return {
                "items": [{"node_id": r["node_id"], "kind": r["kind"], "name": r["name"],
                           "aliases": _json.loads(r["aliases"]) if r["aliases"] else [],
                           "definition": r["definition"], "domain_id": r["domain_id"],
                           "owner": r["owner"], "data_quality": r["data_quality"],
                           "physical_name": r["physical_name"]} for r in rows],
                "total": total, "limit": limit, "offset": offset,
                **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)),
            }
        finally:
            conn.close()

    @app.get("/api/v1/graph/edges")
    async def graph_edges(request: Request, limit: int = Query(1000, ge=1, le=2000),
                          offset: int = Query(0, ge=0)):
        """Enriched-universe graph edges (Phase 4 WS2) for Atlatica ingestion."""
        conn = db.connect()
        try:
            rows, total = db.graph_edges(conn, limit, offset)
            return {
                "items": [{"src": r["src"], "dst": r["dst"], "rel": r["rel"],
                           "transformation": r["transformation"], "seq": r["seq"]} for r in rows],
                "total": total, "limit": limit, "offset": offset,
                **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)),
            }
        finally:
            conn.close()

    @app.get("/api/v1/data-quality", response_model=DataQualityResponse)
    async def data_quality(request: Request, attribute_id: str | None = Query(None)):
        conn = db.connect()
        try:
            rows = db.data_quality(conn, attribute_id)
            if not rows:
                raise NotFoundError("No data-quality metadata.", details={"attribute_id": attribute_id})
            return DataQualityResponse(
                items=[DataQualityRecord(attribute_id=r["attribute_id"], name=r["name"],
                                         data_quality=r["data_quality"], completeness_pct=r["completeness_pct"],
                                         timeliness=r["timeliness"]) for r in rows],
                **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)),
            )
        finally:
            conn.close()

    @app.get("/api/v1/metadata", response_model=MetadataResponse)
    async def metadata(request: Request, term: str | None = Query(None),
                       attribute_id: str | None = Query(None), alias: str | None = Query(None)):
        if not any([term, attribute_id, alias]):
            raise ValidationError("Provide 'term', 'attribute_id', or 'alias'.", details={})
        conn = db.connect()
        try:
            definition = None
            up: list[LineageEdge] = []
            down: list[LineageEdge] = []
            dq = None
            attr_rows = db.find_attribute(conn, term, attribute_id) if (term or attribute_id) else []
            if attr_rows:
                r = attr_rows[0]
                definition = _attr(r)
                edges = db.lineage_edges(conn, r["attribute_id"])
                up = _lineage_edges(edges, "upstream")
                down = _lineage_edges(edges, "downstream")
                dq = DataQualityRecord(attribute_id=r["attribute_id"], name=r["name"],
                                       data_quality=r["data_quality"], completeness_pct=r["completeness_pct"],
                                       timeliness=r["timeliness"])
            mapping = None
            if alias:
                from chennai_platform.contracts import EntityMapping
                status, cands = _mapping_status(db.mappings_for_alias(conn, alias))
                mapping = EntityMapping(alias=alias, status=status, candidates=cands)
            return MetadataResponse(
                query=term or attribute_id or alias or "", definition=definition,
                entity_mapping=mapping, upstream_lineage=up, downstream_lineage=down, data_quality_detail=dq,
                **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)),
            )
        finally:
            conn.close()

    return app


app = create_app()
