"""Atlatica knowledge-retrieval API schemas (contracts §7).

The query-time face of Atlatica (port 8200): concept search, entity resolution, concept
detail, and lineage traversal over the ingested graph. Returns MEANING and STRUCTURE, never
live metric values. Provenance = graph node IDs + originating atlas-lineage records + ingest ts.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .envelope import Envelope


class RetrievalProvenance(BaseModel):
    graph_node_ids: list[str] = Field(default_factory=list)
    source_records: list[str] = Field(default_factory=list, description="Originating atlas-lineage refs.")
    ingested_at: str


class ConceptMatch(BaseModel):
    concept_id: str
    kind: str = Field(..., description="Domain | Attribute | System | Report | Owner | Entity | Scenario.")
    name: str
    definition: Optional[str] = None
    matched_on: list[str] = Field(default_factory=list, description="Fields that matched (explainable).")
    score: float


class ConceptSearchResponse(Envelope):
    query: str
    status: str = Field(..., description="OK | NOT_FOUND.")
    items: list[ConceptMatch]
    provenance: RetrievalProvenance
    # Phase 3 (P26): how this search ranked — additive, defaults to the lexical baseline.
    search_mode: str = Field(
        "lexical", description="lexical | semantic+lexical (RAGi active for this query)."
    )


class ResolvedEntity(BaseModel):
    counterparty_id: str
    display_name: str
    entity_type: Optional[str] = None


class EntityResolveResponse(Envelope):
    name: str
    status: str = Field(..., description="RESOLVED | AMBIGUOUS | NOT_FOUND.")
    entity: Optional[ResolvedEntity] = None
    candidates: list[ResolvedEntity] = Field(default_factory=list)
    provenance: RetrievalProvenance


class ConceptDetailResponse(Envelope):
    concept_id: str
    kind: str
    name: str
    definition: Optional[str] = None
    domain: Optional[str] = None
    owner: Optional[str] = None
    # Renamed to avoid clashing with the envelope's own ``data_quality`` field.
    attribute_data_quality: Optional[str] = None
    physical_names: list[str] = Field(default_factory=list)
    provenance: RetrievalProvenance
    # Phase 3 (WS2): AI-variance flags for this concept — additive, empty when clean.
    variance_flags: list[str] = Field(
        default_factory=list,
        description="STALE | LOW_COMPLETENESS | MISSING_OWNER | ORPHAN_LINEAGE.",
    )


class RetrievalLineageEdge(BaseModel):
    from_node: str
    to_node: str
    relationship: str
    transformation: str
    depth: int


class LineageTraversalResponse(Envelope):
    concept_id: str
    direction: str = Field(..., description="upstream | downstream.")
    edges: list[RetrievalLineageEdge]
    provenance: RetrievalProvenance


# ---- Phase 3 (WS2): AI Variance --------------------------------------------
class VarianceFlag(BaseModel):
    """One detected metadata anomaly (never a live-data judgement)."""

    concept_id: str
    name: str
    flag: str = Field(..., description="STALE | LOW_COMPLETENESS | MISSING_OWNER | ORPHAN_LINEAGE.")
    detail: str


class VarianceResponse(Envelope):
    """All metadata anomalies AI Variance detects over the ingested graph."""

    items: list[VarianceFlag]
    total: int
    provenance: RetrievalProvenance
