"""Phase 4 (WS1) contract tests: multi-currency + FX, self-contained via TestClient.

Proves the additive currency/FX fields on the three money-bearing services, the marina FX-rates
endpoint (shape, envelope, latest-on-or-before as-of, typed errors), and the exact native↔USD
reconstruction on every non-USD money row. Manifest-driven for S15/S16. Requires `make seeds`. No LLM.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for svc in ["madrisk-credit", "limmon", "marina"]:
    sys.path.insert(0, str(ROOT / "services" / svc))

from fastapi.testclient import TestClient  # noqa: E402

from chennai_platform.contracts import (  # noqa: E402
    ExposureProductsResponse,
    FxRatesResponse,
    IntradayResponse,
    LimitStatusResponse,
    NseResponse,
    UtilizationOverviewResponse,
)

import madrisk_app.main as madrisk_main  # noqa: E402
import limmon_app.main as limmon_main  # noqa: E402
import marina_app.main as marina_main  # noqa: E402
from madrisk_app import db as madrisk_db  # noqa: E402
from limmon_app import db as limmon_db  # noqa: E402
from marina_app import db as marina_db  # noqa: E402

MANIFEST = ROOT / "data" / "seeds" / "_out" / "manifest.json"

pytestmark = pytest.mark.skipif(
    not (madrisk_db.db_ready() and limmon_db.db_ready() and marina_db.db_ready() and MANIFEST.exists()),
    reason="service DBs not seeded; run `make seeds` first.",
)

madrisk = TestClient(madrisk_main.app)
limmon = TestClient(limmon_main.app)
marina = TestClient(marina_main.app)


def _man(sid: str) -> dict:
    return json.loads(MANIFEST.read_text())["scenarios"][sid]


def _envelope_ok(body: dict, source: str) -> None:
    for k in ("source_system", "as_of_date", "data_quality", "correlation_id"):
        assert k in body, f"missing envelope field {k}"
    assert body["source_system"] == source


# ---- FX-rates endpoint (marina) -------------------------------------------
def test_fx_rates_all_shape_and_envelope():
    r = marina.get("/api/v1/fx/rates")
    body = r.json()
    FxRatesResponse.model_validate(body)
    _envelope_ok(body, "marina")
    codes = {i["quote_currency"] for i in body["items"]}
    assert {"EUR", "GBP", "JPY", "SGD"} <= codes
    for item in body["items"]:
        assert item["base_currency"] == "USD"
        assert item["rate"] > 0


def test_fx_rates_filter_and_as_of_latest_on_or_before():
    # Exact seeded date returns that date; a date between seeded dates resolves to the prior one.
    r = marina.get("/api/v1/fx/rates", params={"quote_currency": "EUR", "as_of_date": "2026-07-01"})
    body = r.json()
    FxRatesResponse.model_validate(body)
    assert len(body["items"]) == 1 and body["items"][0]["as_of_date"] == "2026-07-01"
    anchor_rate = body["items"][0]["rate"]
    # A date with no exact rate (Sunday/gap) resolves to the latest on or before.
    r2 = marina.get("/api/v1/fx/rates", params={"quote_currency": "EUR", "as_of_date": "2027-01-01"})
    b2 = r2.json()
    assert b2["items"][0]["as_of_date"] == "2026-07-01" and b2["items"][0]["rate"] == anchor_rate


def test_fx_rates_unknown_currency_and_too_early_date_error():
    assert marina.get("/api/v1/fx/rates", params={"quote_currency": "ZZZ"}).status_code == 404
    # Before the series starts → no rate on or before → NOT_FOUND (never fabricated).
    assert marina.get("/api/v1/fx/rates",
                      params={"quote_currency": "EUR", "as_of_date": "2000-01-01"}).status_code == 404


# ---- S15: cross-currency NSE record (madrisk) -----------------------------
def test_s15_cross_currency_nse_reconciles():
    s15 = _man("S15")
    exp = s15["expected"]
    r = madrisk.get("/api/v1/nse",
                    params={"counterparty_id": s15["counterparty_id"], "as_of_date": s15["as_of_date"]})
    body = r.json()
    NseResponse.model_validate(body)
    _envelope_ok(body, "madrisk-credit")
    assert body["currency"] == exp["currency"] != "USD"
    assert body["nse_native"] == exp["nse_native"]
    assert body["nse_usd"] == exp["nse_usd"]
    assert body["fx_rate_used"] == exp["fx_rate_used"]
    assert body["fx_as_of"] == exp["fx_as_of"]
    # Exact native↔USD reconstruction (no read-time drift).
    assert round(body["nse_native"] * body["fx_rate_used"], 2) == body["nse_usd"]
    assert round(body["limit_native"] * body["fx_rate_used"], 2) == body["limit_usd"]


def test_usd_counterparty_is_explicitly_usd_with_null_fx():
    body = madrisk.get("/api/v1/nse", params={"counterparty_id": "GS_001_NYC"}).json()
    NseResponse.model_validate(body)
    assert body["currency"] == "USD"
    assert body["nse_native"] is None and body["fx_rate_used"] is None and body["fx_as_of"] is None


# ---- S16: FX-driven breach (madrisk) --------------------------------------
def test_s16_fx_driven_breach_flips_severity():
    s16 = _man("S16")
    cp = s16["counterparty_id"]
    a, b = s16["expected"]["date_a"], s16["expected"]["date_b"]
    ra = madrisk.get("/api/v1/nse", params={"counterparty_id": cp, "as_of_date": a["as_of_date"]}).json()
    rb = madrisk.get("/api/v1/nse", params={"counterparty_id": cp, "as_of_date": b["as_of_date"]}).json()
    # Same native exposure both dates; USD crosses 100% purely from the FX move.
    assert ra["nse_native"] == rb["nse_native"] == s16["expected"]["nse_native"]
    assert ra["utilization_pct"] < 100.0 < rb["utilization_pct"]
    assert rb["fx_rate_used"] > ra["fx_rate_used"]
    assert ra["nse_usd"] == a["nse_usd"] and rb["nse_usd"] == b["nse_usd"]
    # Severity is code-derived from USD utilization (warn>85, breach>100).
    assert a["flag"] == "WARNING" and b["flag"] == "BREACH"


# ---- Additive fields on the other money surfaces --------------------------
def test_utilization_overview_carries_per_row_currency():
    body = madrisk.get("/api/v1/utilization").json()
    UtilizationOverviewResponse.model_validate(body)
    by_cp = {r["counterparty_id"]: r for r in body["items"]}
    assert by_cp["GS_001_NYC"]["currency"] == "USD" and by_cp["GS_001_NYC"]["nse_native"] is None
    eur = by_cp["DB_002_FRA"]
    assert eur["currency"] == "EUR" and eur["nse_native"] is not None
    assert round(eur["nse_native"] * eur["fx_rate_used"], 2) == eur["nse_usd"]


def test_limmon_limits_carry_native_and_reconcile():
    s15 = _man("S15")  # DB_002_FRA (EUR)
    body = limmon.get("/api/v1/limits", params={"counterparty_id": s15["counterparty_id"]}).json()
    LimitStatusResponse.model_validate(body)
    assert body["currency"] == "EUR"
    for it in body["items"]:
        assert it["currency"] == "EUR" and it["limit_native"] is not None
        assert round(it["limit_native"] * it["fx_rate_used"], 2) == it["limit_usd"]
        assert round(it["utilized_native"] * it["fx_rate_used"], 2) == it["utilized_usd"]


def test_intraday_and_products_carry_currency():
    s15 = _man("S15")
    intr = madrisk.get("/api/v1/exposure/intraday",
                       params={"counterparty_id": s15["counterparty_id"]}).json()
    IntradayResponse.model_validate(intr)
    assert intr["currency"] == "EUR"
    assert intr["snapshots"][-1]["nse_native"] is not None
    prods = madrisk.get("/api/v1/exposure/products",
                        params={"counterparty_id": s15["counterparty_id"]}).json()
    ExposureProductsResponse.model_validate(prods)
    assert prods["currency"] == "EUR"
    assert all(p["exposure_native"] is not None for p in prods["products"])
