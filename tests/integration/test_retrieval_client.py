"""Unit tests for the agent-side RetrievalClient (agents/_runtime/retrieval_client.py).

Fakes the shared httpx client builder (``chennai_platform.shared.http.async_client``, T2.2) so no
service is needed: verifies each wrapper hits the right path and returns the typed contract model,
and that every method honours the graceful None contract — unreachable, non-200, and a
schema-invalid body (logged MALFORMED_UPSTREAM, never passed through) all give ``None``.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace

import httpx
import pytest
from chennai_platform.contracts import ConceptDetailResponse, VarianceResponse
from chennai_platform.shared import http

from agents._runtime import retrieval_client as rc
from agents.orchestrator import knowledge_tools
from tests._helpers import retrieval_models

pytestmark = pytest.mark.anyio


class _FakeClient:
    """Async context-manager double for an httpx.AsyncClient, recording the last GET (P45)."""

    last: dict = {}

    def __init__(self, status=200, body=None, raise_err=False):
        self._status, self._body, self._raise = status, body or {}, raise_err

    def __call__(self, *a, **k):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, params=None):
        _FakeClient.last = {"url": url, "params": params}
        if self._raise:
            raise httpx.HTTPError("boom")
        return SimpleNamespace(status_code=self._status, json=lambda: self._body)


def _patch(monkeypatch, **kw):
    monkeypatch.setattr(http, "async_client", _FakeClient(**kw))


_CONCEPT = retrieval_models.concept(concept_id="ATTR-NSE", name="NSE", kind="Attribute",
                                    definition="Net Settlement Exposure.",
                                    physical_names=["nse_usd"]).model_dump()
_VARIANCE = retrieval_models.variance([{"concept_id": "ATTR-HVAR", "name": "HVAR", "flag": "STALE",
                                        "detail": "Old."}]).model_dump()


async def test_concept_detail_path_and_typed_body(monkeypatch):
    _patch(monkeypatch, body=_CONCEPT)
    out = await rc.RetrievalClient(base_url="http://x").concept_detail("ATTR-NSE")
    assert isinstance(out, ConceptDetailResponse) and out.concept_id == "ATTR-NSE"
    assert _FakeClient.last["url"].endswith("/api/v1/concepts/ATTR-NSE")


async def test_variance_path_and_typed_body(monkeypatch):
    _patch(monkeypatch, body=_VARIANCE)
    out = await rc.RetrievalClient(base_url="http://x").variance()
    assert isinstance(out, VarianceResponse) and out.total == 1
    assert _FakeClient.last["url"].endswith("/api/v1/variance")


async def test_none_on_http_error(monkeypatch):
    _patch(monkeypatch, raise_err=True)
    client = rc.RetrievalClient(base_url="http://x")
    assert await client.concept_detail("ATTR-NSE") is None
    assert await client.variance() is None


async def test_none_on_non_200(monkeypatch):
    _patch(monkeypatch, status=404, body={"error": {"code": "NOT_FOUND"}})
    assert await rc.RetrievalClient(base_url="http://x").concept_detail("MISSING") is None


async def test_schema_invalid_body_is_none_and_logged(monkeypatch, caplog):
    """T2.2 (root rule 7): a schema-invalid 200 is 'no result', never passed through."""
    _patch(monkeypatch, body={"concept_id": "ATTR-NSE", "name": "NSE"})  # partial body
    with caplog.at_level(logging.INFO, logger="retrieval-client"):
        out = await rc.RetrievalClient(base_url="http://x").concept_detail("ATTR-NSE")
    assert out is None
    assert "MALFORMED_UPSTREAM" in caplog.text


async def test_knowledge_tool_output_unchanged_by_typing(monkeypatch):
    """The dict a knowledge tool hands the model is exactly what the dict-based trim produced."""
    _patch(monkeypatch, body=_CONCEPT)
    out = await knowledge_tools.dispatch("atlatica_get_concept", {"concept_id": "ATTR-NSE"},
                                         rc.RetrievalClient(base_url="http://x"))
    assert out == {"available": True, "concept_id": "ATTR-NSE", "name": "NSE", "kind": "Attribute",
                   "definition": "Net Settlement Exposure.", "domain": None, "owner": None,
                   "data_quality": None, "physical_names": ["nse_usd"], "as_of_date": "2026-07-01"}
    _patch(monkeypatch, body=_VARIANCE)
    out = await knowledge_tools.dispatch("atlatica_data_quality_anomalies", {},
                                         rc.RetrievalClient(base_url="http://x"))
    assert out == {"available": True, "total": 1, "as_of_date": "2026-07-01", "items": [
        {"concept_id": "ATTR-HVAR", "name": "HVAR", "flag": "STALE", "detail": "Old."}]}
