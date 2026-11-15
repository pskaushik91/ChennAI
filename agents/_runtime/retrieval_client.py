"""HTTP client for the Atlatica retrieval API (the agent-facing knowledge adapter).

Used by the orchestrator for entity resolution (F2), concept/lineage context, and — via the
LLM-callable knowledge tools (agents/orchestrator/knowledge_tools.py) — enrichment of grounded
answers with definitions, lineage, data-quality, and AI-variance/anomaly context.

Every method returns the typed contract model from ``chennai_platform.contracts.retrieval`` or
``None`` (T2.2). ``None`` covers an unreachable service, any non-200, and a body that fails schema
validation — the last is logged as ``MALFORMED_UPSTREAM`` and never passed through (root rule 7).
Callers then fall back to the canonical resolver or report the limitation; nothing is fabricated.
"""

from __future__ import annotations

from typing import Any, Optional, TypeVar

import httpx
from chennai_platform.contracts import (
    ConceptDetailResponse,
    ConceptSearchResponse,
    EntityResolveResponse,
    LineageTraversalResponse,
    VarianceResponse,
)
from chennai_platform.contracts.errors import ErrorCode
from chennai_platform.observability import get_logger
from chennai_platform.shared import http
from chennai_platform.shared.settings import load_settings
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

logger = get_logger("retrieval-client")
M = TypeVar("M", bound=BaseModel)


class RetrievalClient:
    def __init__(self, base_url: str | None = None, timeout: float | None = None) -> None:
        # Settings are read here, at construction, never at import (P66).
        settings = load_settings()
        self.base_url = (base_url or settings.url("atlatica-retrieval")).rstrip("/")
        self.timeout = timeout if timeout is not None else settings.timeouts.retrieval

    async def _get(self, path: str, params: dict[str, Any], model: type[M]) -> Optional[M]:
        try:
            async with http.async_client(self.timeout) as client:
                resp = await client.get(self.base_url + path, params=params)
        except httpx.HTTPError:
            return None
        if resp.status_code != 200:
            return None
        try:
            return model.model_validate(resp.json())
        except (PydanticValidationError, ValueError):
            logger.info("%s retrieval path=%s returned a schema-invalid body",
                        ErrorCode.MALFORMED_UPSTREAM.value, path)
            return None

    async def resolve_entity(self, name: str) -> Optional[EntityResolveResponse]:
        """status RESOLVED | AMBIGUOUS | NOT_FOUND, with entity / candidates."""
        return await self._get("/api/v1/entities/resolve", {"name": name}, EntityResolveResponse)

    async def search_concepts(self, q: str) -> Optional[ConceptSearchResponse]:
        return await self._get("/api/v1/concepts/search", {"q": q}, ConceptSearchResponse)

    async def lineage(self, concept_id: str, direction: str = "upstream") -> Optional[LineageTraversalResponse]:
        return await self._get(f"/api/v1/lineage/{concept_id}", {"direction": direction},
                               LineageTraversalResponse)

    async def concept_detail(self, concept_id: str) -> Optional[ConceptDetailResponse]:
        return await self._get(f"/api/v1/concepts/{concept_id}", {}, ConceptDetailResponse)

    async def variance(self) -> Optional[VarianceResponse]:
        """AI-variance/anomaly flags over the ingested graph."""
        return await self._get("/api/v1/variance", {}, VarianceResponse)
