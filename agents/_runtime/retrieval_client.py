"""HTTP client for the Atlatica retrieval API (the agent-facing knowledge adapter).

Used by the orchestrator for entity resolution (F2), concept/lineage context, and — via the
LLM-callable knowledge tools (agents/orchestrator/knowledge_tools.py) — enrichment of grounded
answers with definitions, lineage, data-quality, and AI-variance/anomaly context. Degrades
gracefully: if retrieval is unreachable, calls return None so the caller can fall back to the
canonical resolver (or report the limitation) without ever fabricating.
"""

from __future__ import annotations

from typing import Any, Optional

import httpx
from chennai_platform.shared.settings import load_settings


class RetrievalClient:
    def __init__(self, base_url: str | None = None, timeout: float | None = None) -> None:
        # Settings are read here, at construction, never at import (P66).
        settings = load_settings()
        self.base_url = (base_url or settings.url("atlatica-retrieval")).rstrip("/")
        self.timeout = timeout if timeout is not None else settings.timeouts.retrieval

    async def _get(self, path: str, params: dict[str, Any]) -> Optional[dict]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(self.base_url + path, params=params)
                if resp.status_code != 200:
                    return None
                return resp.json()
        except httpx.HTTPError:
            return None

    async def resolve_entity(self, name: str) -> Optional[dict]:
        """{status: RESOLVED|AMBIGUOUS|NOT_FOUND, entity, candidates} or None if unreachable."""
        return await self._get("/api/v1/entities/resolve", {"name": name})

    async def search_concepts(self, q: str) -> Optional[dict]:
        return await self._get("/api/v1/concepts/search", {"q": q})

    async def lineage(self, concept_id: str, direction: str = "upstream") -> Optional[dict]:
        return await self._get(f"/api/v1/lineage/{concept_id}", {"direction": direction})

    async def concept_detail(self, concept_id: str) -> Optional[dict]:
        """{concept_id, kind, name, definition, domain, owner, attribute_data_quality,
        physical_names, variance_flags, ...} or None if unreachable/not found."""
        return await self._get(f"/api/v1/concepts/{concept_id}", {})

    async def variance(self) -> Optional[dict]:
        """AI-variance/anomaly flags over the ingested graph: {items:[{concept_id, name, flag,
        detail}], total} or None if unreachable."""
        return await self._get("/api/v1/variance", {})
