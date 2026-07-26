"""Contract tests for the multi-date reporting snapshots (decision P41).

Proves, through each service's public HTTP surface only, that:
* every date-stamped system carries COMPLETE data on every snapshot date;
* a dated request returns THAT date's figures (not silently the latest);
* marina's envelope reports the queried period's end date, not the anchor (P42);
* the trend scenarios S18/S19/S20 are retrievable exactly as the manifest describes them.

Manifest-driven — no date or figure literals. Requires `make seeds`. No LLM.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for svc in ["madrisk-credit", "stress-analyzer", "limmon", "marina"]:
    sys.path.insert(0, str(ROOT / "services" / svc))

from fastapi.testclient import TestClient  # noqa: E402

from chennai_platform.contracts import (  # noqa: E402
    IntradayResponse,
    LimitStatusResponse,
    NseResponse,
    StressResultsResponse,
)

import madrisk_app.main as madrisk_main  # noqa: E402
import limmon_app.main as limmon_main  # noqa: E402
import marina_app.main as marina_main  # noqa: E402
import stress_app.main as stress_main  # noqa: E402
from madrisk_app import db as madrisk_db  # noqa: E402
from limmon_app import db as limmon_db  # noqa: E402
from marina_app import db as marina_db  # noqa: E402
from stress_app import db as stress_db  # noqa: E402

MANIFEST = ROOT / "data" / "seeds" / "_out" / "manifest.json"

pytestmark = pytest.mark.skipif(
    not (madrisk_db.db_ready() and limmon_db.db_ready() and marina_db.db_ready()
         and stress_db.db_ready() and MANIFEST.exists()),
    reason="service DBs not seeded; run `make seeds` first.",
)

madrisk = TestClient(madrisk_main.app)
limmon = TestClient(limmon_main.app)
marina = TestClient(marina_main.app)
stress = TestClient(stress_main.app)


def _manifest() -> dict:
    return json.loads(MANIFEST.read_text())


def _man(sid: str) -> dict:
    return _manifest()["scenarios"][sid]


SNAPSHOTS: list[str] = _manifest()["snapshot_dates"] if MANIFEST.exists() else []


# ---- coverage: every snapshot date is complete ------------------------------
def test_madrisk_serves_every_snapshot_date():
    """A dated NSE request returns THAT date — not a forward-filled substitute."""
    cp = _man("S18")["counterparty_id"]
    for d in SNAPSHOTS:
        r = madrisk.get("/api/v1/nse", params={"counterparty_id": cp, "as_of_date": d})
        assert r.status_code == 200, f"{d}: {r.text}"
        body = NseResponse.model_validate(r.json())
        assert body.as_of_date == d, f"requested {d}, got {body.as_of_date}"


def test_limmon_serves_every_snapshot_date():
    cp = _man("S19")["counterparty_id"]
    for d in SNAPSHOTS:
        r = limmon.get("/api/v1/limits", params={"counterparty_id": cp, "as_of_date": d})
        assert r.status_code == 200, f"{d}: {r.text}"
        body = LimitStatusResponse.model_validate(r.json())
        assert body.as_of_date == d, f"requested {d}, got {body.as_of_date}"
        assert body.items, f"no limit records at {d}"


def test_stress_serves_every_snapshot_date():
    man = _man("S20")
    for d in SNAPSHOTS:
        r = stress.get("/api/v1/results", params={
            "scenario_id": man["expected"]["scenario_id"],
            "counterparty_id": man["counterparty_id"],
            "as_of_date": d,
        })
        assert r.status_code == 200, f"{d}: {r.text}"
        body = StressResultsResponse.model_validate(r.json())
        assert body.as_of_date == d, f"requested {d}, got {body.as_of_date}"
        assert body.items, f"no stress results at {d}"


def test_intraday_available_on_every_snapshot_date():
    cp = _man("S18")["counterparty_id"]
    for d in SNAPSHOTS:
        r = madrisk.get("/api/v1/exposure/intraday", params={"counterparty_id": cp, "as_of_date": d})
        assert r.status_code == 200, f"{d}: {r.text}"
        body = IntradayResponse.model_validate(r.json())
        assert body.as_of_date == d
        assert body.snapshots, f"no intraday snapshots at {d}"
        # The final snapshot of a day reconciles to that day's close.
        close = NseResponse.model_validate(
            madrisk.get("/api/v1/nse", params={"counterparty_id": cp, "as_of_date": d}).json()
        )
        assert abs(body.snapshots[-1].nse_usd - close.nse_usd) < 1.0


# ---- S18: NSE utilization trend ---------------------------------------------
def test_s18_nse_trend_matches_manifest():
    man = _man("S18")
    cp = man["counterparty_id"]
    seen = []
    for point in man["expected"]["points"]:
        body = NseResponse.model_validate(
            madrisk.get("/api/v1/nse",
                        params={"counterparty_id": cp, "as_of_date": point["as_of_date"]}).json()
        )
        assert body.nse_usd == point["nse_usd"]
        assert body.utilization_pct == point["utilization_pct"]
        seen.append(body.utilization_pct)
    assert seen == sorted(seen), f"CLIMB subject is not rising over time: {seen}"
    assert seen[0] <= 85.0 < seen[-1] <= 100.0, "the trend should cross into the warning band"


# ---- S19: breach emergence ---------------------------------------------------
def test_s19_breach_emerges_across_snapshots():
    man = _man("S19")
    cp, limit_id = man["counterparty_id"], man["expected"]["limit_id"]
    statuses = []
    for point in man["expected"]["points"]:
        body = LimitStatusResponse.model_validate(
            limmon.get("/api/v1/limits",
                       params={"counterparty_id": cp, "as_of_date": point["as_of_date"]}).json()
        )
        row = next(i for i in body.items if i.limit_id == limit_id)
        assert row.utilized_usd == point["utilized_usd"]
        assert row.breach_status == point["breach_status"]
        statuses.append(row.breach_status)
    assert statuses[0] == "NONE", "the limit should start clean"
    assert statuses[-1] == "BREACH", "the limit should be breached at the anchor"
    assert "WARNING" in statuses, "the breach should pass through the warning band"


# ---- S20: stressed-exposure trend -------------------------------------------
def test_s20_stress_trend_tracks_base_exposure():
    man = _man("S20")
    cp, scenario = man["counterparty_id"], man["expected"]["scenario_id"]
    bases, stressed = [], []
    for point in man["expected"]["points"]:
        body = StressResultsResponse.model_validate(
            stress.get("/api/v1/results", params={
                "scenario_id": scenario, "counterparty_id": cp,
                "as_of_date": point["as_of_date"],
            }).json()
        )
        row = next(i for i in body.items if i.entity_id == cp)
        assert row.base_nse_usd == point["base_nse_usd"]
        assert row.stressed_nse_usd == point["stressed_nse_usd"]
        bases.append(row.base_nse_usd)
        stressed.append(row.stressed_nse_usd)
        # The base echoes madrisk's NSE at the SAME date — that is what makes it traceable.
        nse = NseResponse.model_validate(
            madrisk.get("/api/v1/nse",
                        params={"counterparty_id": cp, "as_of_date": point["as_of_date"]}).json()
        )
        assert abs(nse.nse_usd - row.base_nse_usd) < 1.0
    assert bases == sorted(bases) and stressed == sorted(stressed), "stress should track the base"


# ---- P42: marina reports the period's own as-of date -------------------------
def test_marina_envelope_reports_the_queried_period_not_the_anchor():
    anchor = _manifest()["anchor_as_of_date"]
    latest = marina.get("/api/v1/rwa").json()
    earlier_period = "2026-Q1"
    body = marina.get("/api/v1/rwa", params={"period": earlier_period}).json()
    assert body["period"] == earlier_period
    assert body["as_of_date"] == "2026-03-31", (
        f"historical RWA must not claim to be as-of {body['as_of_date']}"
    )
    assert body["as_of_date"] != latest["as_of_date"], "two periods must not share one as-of date"
    assert body["as_of_date"] < anchor


def test_marina_period_resolution_is_latest_on_or_before():
    """Decision P20: an unknown period resolves BACKWARDS, never forwards to newer data."""
    # A period between two seeded quarters resolves down to the earlier one.
    body = marina.get("/api/v1/rwa", params={"period": "2025-Q9"}).json()
    assert body["period"] == "2025-Q4", f"expected latest on-or-before, got {body['period']}"
    # A period before all data falls back to the latest available (nothing earlier exists).
    early = marina.get("/api/v1/rwa", params={"period": "2020-Q1"}).json()
    assert early["period"] == marina.get("/api/v1/rwa").json()["period"]
