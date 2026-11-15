"""Atlatica knowledge tools — LLM-callable enrichment tools for the orchestrator's synthesis step.

These let the synthesizing model weave *meaning and structure* (definitions, lineage chains,
data-quality, and — only on explicit user request — AI-variance/anomaly flags) around the
specialists' already-grounded figures. Atlatica is CONTEXT, not data (root rule 5): these tools
never return live metric values, and every fact they surface is grounded in the retrieval API,
never invented (root rule 3).

Orchestrator-scoped by design (specialists stay narrow/data-only). Backed by the RetrievalClient
the orchestrator already holds; None-safe — if retrieval is unreachable the tool result reports the
limitation so the model degrades honestly instead of guessing.

Mirrors the synthetic-runtime-tool pattern in agents/_runtime/tools.py (resolve_tool / calculator_tool
descriptors + a dispatch helper).
"""

from __future__ import annotations

from typing import Any, Optional

from chennai_platform.contracts import (
    ConceptDetailResponse,
    ConceptSearchResponse,
    LineageTraversalResponse,
    VarianceResponse,
)

from agents._runtime.retrieval_client import RetrievalClient
from agents.domain.tool_names import KnowledgeTool

# Tool name → the Atlatica provenance tool label recorded on any resulting context Claim.
PROVENANCE_TOOL = {
    "atlatica_search_concepts": KnowledgeTool.SEARCH,
    "atlatica_get_concept": KnowledgeTool.CONCEPT,
    "atlatica_get_lineage": KnowledgeTool.LINEAGE,
    "atlatica_data_quality_anomalies": KnowledgeTool.VARIANCE,
}

KNOWLEDGE_TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "atlatica_search_concepts",
            "description": (
                "Look up the MEANING of a metric, term, or entity in the Atlatica knowledge graph "
                "(definitions, related concepts, owning domain). Call this to enrich an answer with "
                "what a figure actually means — e.g. search 'NSE', 'RWA', 'HVAR'. Returns concept "
                "matches with definitions and their concept_id (use that id with the lineage/concept "
                "tools). Never returns live values."
            ),
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Term/metric/entity to look up."}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "atlatica_get_concept",
            "description": (
                "Get the detail card for one concept_id (from atlatica_search_concepts): definition, "
                "owning domain, steward/owner, data-quality state, and physical field names. Use to "
                "add ownership or data-quality context to an answer. Never returns live values."
            ),
            "parameters": {
                "type": "object",
                "properties": {"concept_id": {"type": "string", "description": "Concept id, e.g. 'ATTR-NSE'."}},
                "required": ["concept_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "atlatica_get_lineage",
            "description": (
                "Trace where a figure COMES FROM: the upstream (or downstream) lineage chain for a "
                "concept_id, with the transformation at each hop (e.g. NSE: SLAM feed → Risk Engine "
                "→ Netting → MadRisk Credit). Use to explain provenance/derivation of a metric. "
                "direction is 'upstream' (sources; default) or 'downstream' (where it's used)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "concept_id": {"type": "string", "description": "Concept id, e.g. 'ATTR-NSE'."},
                    "direction": {
                        "type": "string", "enum": ["upstream", "downstream"],
                        "description": "upstream = sources (default); downstream = consumers.",
                    },
                },
                "required": ["concept_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "atlatica_data_quality_anomalies",
            "description": (
                "List metadata anomalies AI Variance detected over the knowledge graph (STALE, "
                "LOW_COMPLETENESS, MISSING_OWNER, ORPHAN_LINEAGE). "
                "ONLY call this when the user is explicitly asking about data quality, anomalies, "
                "completeness, staleness, or freshness of the data/metrics — do NOT call it to "
                "decorate an ordinary figure answer. FAITHFULLY list each flag it returns (concept or "
                "metric, flag type, detail); never claim there are none, or dismiss them, when flags "
                "came back — say none are flagged only for an empty list. This is a graph-wide "
                "metadata scan, not a record's own data_quality field, and never a live-data judgement."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def _trim_search(payload: ConceptSearchResponse) -> dict:
    items = [{"concept_id": i.concept_id, "kind": i.kind, "name": i.name, "definition": i.definition}
             for i in payload.items[:5]]
    return {"available": True, "status": payload.status, "items": items,
            "as_of_date": payload.as_of_date}


def _trim_concept(payload: ConceptDetailResponse) -> dict:
    return {
        "available": True,
        "concept_id": payload.concept_id, "name": payload.name,
        "kind": payload.kind, "definition": payload.definition,
        "domain": payload.domain, "owner": payload.owner,
        "data_quality": payload.attribute_data_quality,
        "physical_names": payload.physical_names,
        "as_of_date": payload.as_of_date,
    }


def _trim_lineage(payload: LineageTraversalResponse) -> dict:
    edges = [{"from": e.from_node, "to": e.to_node, "relationship": e.relationship,
              "transformation": e.transformation}
             for e in payload.edges]
    return {"available": True, "concept_id": payload.concept_id,
            "direction": payload.direction, "edges": edges,
            "as_of_date": payload.as_of_date}


def _trim_variance(payload: VarianceResponse) -> dict:
    items = [{"concept_id": i.concept_id, "name": i.name, "flag": i.flag, "detail": i.detail}
             for i in payload.items]
    return {"available": True, "total": payload.total, "items": items,
            "as_of_date": payload.as_of_date}


_UNAVAILABLE = {
    "available": False,
    "note": "Atlatica knowledge is unavailable for this turn; state that context could not be "
            "retrieved rather than guessing.",
}


async def dispatch(name: str, args: dict[str, Any], retrieval: Optional[RetrievalClient]) -> dict:
    """Execute a knowledge tool. None-safe: returns {'available': False, ...} when retrieval is
    absent, unreachable, or the concept is unknown — never fabricates."""
    if retrieval is None:
        return dict(_UNAVAILABLE)
    if name == "atlatica_search_concepts":
        payload = await retrieval.search_concepts(str(args.get("query", "")).strip())
        return _trim_search(payload) if payload else dict(_UNAVAILABLE)
    if name == "atlatica_get_concept":
        payload = await retrieval.concept_detail(str(args.get("concept_id", "")).strip())
        return _trim_concept(payload) if payload else dict(_UNAVAILABLE)
    if name == "atlatica_get_lineage":
        direction = str(args.get("direction", "upstream")).strip() or "upstream"
        payload = await retrieval.lineage(str(args.get("concept_id", "")).strip(), direction)
        return _trim_lineage(payload) if payload else dict(_UNAVAILABLE)
    if name == "atlatica_data_quality_anomalies":
        payload = await retrieval.variance()
        return _trim_variance(payload) if payload else dict(_UNAVAILABLE)
    return {"available": False, "error": f"unknown knowledge tool '{name}'"}
