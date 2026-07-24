"""Contract tests for madrisk-credit, self-contained via TestClient over its seeded DB.

Asserts the S1 manifest record round-trips with a valid envelope and that utilization =
NSE/limit holds. Requires seeds generated + loaded (make seeds).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SERVICE = ROOT / "services" / "madrisk-credit"
sys.path.insert(0, str(SERVICE))

from fastapi.testclient import TestClient  # noqa: E402

from madrisk_app.main import app  # noqa: E402
from madrisk_app import db  # noqa: E402

MANIFEST = ROOT / "data" / "seeds" / "_out" / "manifest.json"
REGISTRY = ROOT / "data" / "canonical" / "registry.json"
# The complete counterparty universe comes from the canonical registry, never hard-coded.
CP_TOTAL = (len(json.loads(REGISTRY.read_text())["counterparties"]) if REGISTRY.exists() else 0)

pytestmark = pytest.mark.skipif(
    not db.db_ready() or not MANIFEST.exists(),
    reason="madrisk DB not seeded; run `make seeds` first.",
)

client = TestClient(app)


def _manifest_s1() -> dict:
    return json.loads(MANIFEST.read_text())["scenarios"]["S1"]


def test_health_and_ready():
    assert client.get("/health").json()["service"] == "madrisk-credit"
    assert client.get("/ready").json()["ready"] is True


def test_s1_nse_matches_manifest_and_envelope():
    s1 = _manifest_s1()
    r = client.get(
        "/api/v1/nse",
        params={"counterparty_id": s1["counterparty_id"], "as_of_date": s1["as_of_date"]},
    )
    assert r.status_code == 200
    body = r.json()
    # Envelope present.
    for k in ("source_system", "as_of_date", "data_quality", "correlation_id"):
        assert k in body
    assert body["source_system"] == "madrisk-credit"
    # Values match the manifest.
    exp = s1["expected"]
    assert body["nse_usd"] == exp["nse_usd"]
    assert body["limit_usd"] == exp["limit_usd"]
    assert body["utilization_pct"] == exp["utilization_pct"]
    # Utilization invariant (to 4dp).
    assert round(body["nse_usd"] / body["limit_usd"] * 100, 4) == body["utilization_pct"]
    # Warning band.
    assert 85 < body["utilization_pct"] <= 100


def test_prior_date_history_supports_movement():
    s1 = _manifest_s1()
    r = client.get(
        "/api/v1/nse",
        params={"counterparty_id": s1["counterparty_id"], "as_of_date": s1["prior_as_of_date"]},
    )
    assert r.status_code == 200
    assert r.json()["utilization_pct"] == s1["expected"]["prior_utilization_pct"]
    assert r.json()["utilization_pct"] != s1["expected"]["utilization_pct"]


def test_unknown_counterparty_is_not_found():
    r = client.get("/api/v1/nse", params={"counterparty_id": "DOES_NOT_EXIST"})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


def test_bad_date_is_validation_error():
    r = client.get("/api/v1/nse", params={"counterparty_id": "GS_001_NYC", "as_of_date": "07/01/2026"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_counterparties_pagination():
    r = client.get("/api/v1/counterparties", params={"limit": 5, "offset": 0})
    body = r.json()
    assert body["total"] == CP_TOTAL
    assert len(body["items"]) == 5
    assert body["limit"] == 5


def test_utilization_overview_returns_complete_dataset():
    # The tool must ALWAYS return every counterparty (no truncation) with all fields incl
    # entity_type — the LLM does ranking/aggregation over this complete grounded data.
    s1 = _manifest_s1()
    r = client.get("/api/v1/utilization", params={"as_of_date": s1["as_of_date"]})
    assert r.status_code == 200
    body = r.json()
    assert body["source_system"] == "madrisk-credit"
    assert body["total"] == CP_TOTAL
    assert len(body["items"]) == CP_TOTAL  # complete, not truncated
    for it in body["items"]:
        assert it["entity_type"]  # segment field present for "average NSE of banks" etc.
        assert round(it["nse_usd"] / it["limit_usd"] * 100, 4) == it["utilization_pct"]
    # Convenience order is utilization-desc so the most-utilized (a warning-band name) is first.
    utils = [i["utilization_pct"] for i in body["items"]]
    assert utils == sorted(utils, reverse=True)
    assert utils[0] > 85
    gs = next(i for i in body["items"] if i["counterparty_id"] == s1["counterparty_id"])
    assert gs["utilization_pct"] == s1["expected"]["utilization_pct"]


def test_products_sum_to_nse():
    s1 = _manifest_s1()
    nse = client.get("/api/v1/nse", params={"counterparty_id": s1["counterparty_id"],
                                            "as_of_date": s1["as_of_date"]}).json()["nse_usd"]
    prods = client.get("/api/v1/exposure/products", params={"counterparty_id": s1["counterparty_id"],
                                                            "as_of_date": s1["as_of_date"]}).json()
    assert abs(sum(p["exposure_usd"] for p in prods["products"]) - nse) < 1.0
