"""Unit tests for the agent-side RetrievalClient (agents/_runtime/retrieval_client.py).

Fakes httpx so no service is needed: verifies the new concept_detail/variance wrappers hit the
right paths and that every method honours the graceful None-on-error contract (never fabricates).
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agents._runtime import retrieval_client as rc  # noqa: E402


class _FakeClient:
    """Context-manager double for httpx.Client that records the last GET and returns a scripted body."""

    last: dict = {}

    def __init__(self, status=200, body=None, raise_err=False):
        self._status, self._body, self._raise = status, body or {}, raise_err

    def __call__(self, *a, **k):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, url, params=None):
        _FakeClient.last = {"url": url, "params": params}
        if self._raise:
            raise httpx.HTTPError("boom")
        return SimpleNamespace(status_code=self._status, json=lambda: self._body)


def _patch(monkeypatch, **kw):
    monkeypatch.setattr(rc.httpx, "Client", _FakeClient(**kw))


def test_concept_detail_path_and_body(monkeypatch):
    _patch(monkeypatch, body={"concept_id": "ATTR-NSE", "name": "NSE"})
    out = rc.RetrievalClient(base_url="http://x").concept_detail("ATTR-NSE")
    assert out == {"concept_id": "ATTR-NSE", "name": "NSE"}
    assert _FakeClient.last["url"].endswith("/api/v1/concepts/ATTR-NSE")


def test_variance_path_and_body(monkeypatch):
    _patch(monkeypatch, body={"total": 1, "items": [{"flag": "STALE"}]})
    out = rc.RetrievalClient(base_url="http://x").variance()
    assert out["total"] == 1
    assert _FakeClient.last["url"].endswith("/api/v1/variance")


def test_none_on_http_error(monkeypatch):
    _patch(monkeypatch, raise_err=True)
    client = rc.RetrievalClient(base_url="http://x")
    assert client.concept_detail("ATTR-NSE") is None
    assert client.variance() is None


def test_none_on_non_200(monkeypatch):
    _patch(monkeypatch, status=404, body={"detail": "nope"})
    assert rc.RetrievalClient(base_url="http://x").concept_detail("MISSING") is None
