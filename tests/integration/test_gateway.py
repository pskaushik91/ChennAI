"""Gateway integration tests: discovery, scoping, invoke, error semantics.

Requires the gateway (8300) + madrisk-credit (8101) running with seeds loaded
(`make dev-up`). Skips cleanly if the gateway is unreachable.
"""

from __future__ import annotations

import json as _json

import httpx
import pytest

_REGISTRY = __import__("pathlib").Path(__file__).resolve().parents[2] / "data" / "canonical" / "registry.json"
CP_TOTAL = len(_json.loads(_REGISTRY.read_text())["counterparties"]) if _REGISTRY.exists() else 0


GATEWAY = "http://127.0.0.1:8300"


def _reachable() -> bool:
    try:
        return httpx.get(f"{GATEWAY}/health", timeout=1.0).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _reachable(), reason="gateway not running; run `make dev-up`.")


def test_discovery_full_and_scoped():
    full = httpx.get(f"{GATEWAY}/tools").json()["tools"]
    names = {t["name"] for t in full}
    assert "credit_risk.get_nse" in names
    assert "credit_risk.list_counterparties" in names
    assert "credit_risk.get_utilization_overview" in names
    # Every tool has a compliant description with an explicit exclusion.
    for t in full:
        assert "Do NOT use" in t["description"]
    scoped = httpx.get(f"{GATEWAY}/tools", params={"agent": "limmon"}).json()["tools"]
    scoped_names = {t["name"] for t in scoped}
    # LimMon sees only its limits.* tools plus the shared lineage.get_metadata — never credit_risk.*.
    assert "limits.get_status" in scoped_names
    assert "limits.get_breaches" in scoped_names
    assert "lineage.get_metadata" in scoped_names
    assert not any(n.startswith("credit_risk.") for n in scoped_names)


def test_invoke_nse_ok_with_envelope():
    r = httpx.post(
        f"{GATEWAY}/tools/credit_risk.get_nse/invoke",
        json={"agent": "nse-stress", "arguments": {"counterparty_id": "GS_001_NYC", "as_of_date": "2026-07-01"}},
    )
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["source_system"] == "madrisk-credit"
    assert 85 < data["utilization_pct"] <= 100


def test_list_counterparties_tool():
    r = httpx.post(
        f"{GATEWAY}/tools/credit_risk.list_counterparties/invoke",
        json={"agent": "nse-stress", "arguments": {"limit": 100}},
    )
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["source_system"] == "madrisk-credit"
    assert data["total"] == CP_TOTAL
    ids = {i["counterparty_id"] for i in data["items"]}
    assert "GS_001_NYC" in ids


def test_utilization_overview_tool():
    r = httpx.post(
        f"{GATEWAY}/tools/credit_risk.get_utilization_overview/invoke",
        json={"agent": "nse-stress", "arguments": {"as_of_date": "2026-07-01"}},
    )
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["total"] == CP_TOTAL
    assert len(data["items"]) == CP_TOTAL


def test_out_of_scope_call_denied():
    r = httpx.post(
        f"{GATEWAY}/tools/credit_risk.get_nse/invoke",
        json={"agent": "limmon", "arguments": {"counterparty_id": "GS_001_NYC"}},
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "SCOPE_ERROR"


def test_upstream_not_found_propagates():
    r = httpx.post(
        f"{GATEWAY}/tools/credit_risk.get_nse/invoke",
        json={"agent": "nse-stress", "arguments": {"counterparty_id": "NOPE_000_XXX"}},
    )
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"
