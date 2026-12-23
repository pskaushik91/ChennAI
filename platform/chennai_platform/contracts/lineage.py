"""ATLAS / Lineage (atlas-lineage) REST response models (contracts §4).

Metadata dictionary, entity alias mappings, ownership, field-level lineage edges, and
data-quality metadata. This service maps and defines data; it never returns live metric
values. Ambiguity is an explicit result state (AMBIGUOUS), never an error.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .envelope import Envelope


class DomainRecord(BaseModel):
    domain_id: str
    name: str
    type: str = Field(..., description="Core | FEED | API | REPORT | CALCULATION.")
    owning_system: str


class DomainsResponse(Envelope):
    items: list[DomainRecord]
    total: int
    limit: int
    offset: int


class AttributeRecord(BaseModel):
    attribute_id: str
    name: str
    physical_name: str
    type: str
    definition: str
    domain_id: str
    owner: str
    data_quality: str = Field(..., description="COMPLETE | PARTIAL | STALE (per attribute).")
    aliases: list[str] = Field(default_factory=list,
                               description="Business synonyms; each names exactly one attribute (P88).")


class AttributesResponse(Envelope):
    items: list[AttributeRecord]
    total: int
    limit: int
    offset: int


class DefinitionsResponse(Envelope):
    """Definition lookup by term or attribute_id."""

    items: list[AttributeRecord]


class MappingCandidate(BaseModel):
    counterparty_id: str
    display_name: str


class EntityMapping(BaseModel):
    """Alias -> canonical ID(s). AMBIGUOUS returns >=2 candidates; never auto-picks."""

    alias: str
    status: str = Field(..., description="RESOLVED | AMBIGUOUS | NOT_FOUND.")
    candidates: list[MappingCandidate] = Field(default_factory=list)


class EntityMappingsResponse(Envelope, EntityMapping):
    """Enveloped alias-mapping response served by the atlas-lineage REST API."""


class LineageEdge(BaseModel):
    from_node: str
    to_node: str
    relationship: str = Field(..., description="SOURCED_FROM | DERIVED_FROM | USED_IN | REPORTED_IN.")
    transformation: str


class LineageResponse(Envelope):
    """Ordered lineage chain for an attribute in a direction."""

    attribute_id: str
    direction: str = Field(..., description="upstream | downstream.")
    edges: list[LineageEdge]


class DataQualityRecord(BaseModel):
    attribute_id: str
    name: str
    data_quality: str
    completeness_pct: float
    timeliness: str = Field(..., description="e.g. 'T+0'.")


class DataQualityResponse(Envelope):
    items: list[DataQualityRecord]


class MetadataResponse(Envelope):
    """Combined on-demand metadata for a concept (wraps definition + mapping + lineage + quality).

    Backs the ``lineage.get_metadata`` gateway tool: a single grounded metadata bundle.
    """

    query: str
    definition: Optional[AttributeRecord] = None
    entity_mapping: Optional[EntityMapping] = None
    upstream_lineage: list[LineageEdge] = Field(default_factory=list)
    downstream_lineage: list[LineageEdge] = Field(default_factory=list)
    # Renamed to avoid clashing with the envelope's own ``data_quality`` field.
    data_quality_detail: Optional[DataQualityRecord] = None
