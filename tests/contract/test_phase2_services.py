"""Contract tests for the five Phase-2 simulators, self-contained via TestClient.

Validates each response against its contract model (schema conformance + envelope) and asserts
the key manifest facts round-trip. Requires seeds generated + loaded (`make seeds`). No LLM.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for svc in ["stress-analyzer", "limmon", "marina", "atlas-lineage", "work-management"]:
    sys.path.insert(0, str(ROOT / "services" / svc))

from fastapi.testclient import TestClient  # noqa: E402

from chennai_platform.contracts import (  # noqa: E402
    BreachesResponse,
    CapitalRatiosResponse,
    EntityMappingsResponse,
    EpicResponse,
    HvarResponse,
    IssuesResponse,
    LimitStatusResponse,
    MetadataResponse,
    RwaResponse,
    ScenariosResponse,
    StressResultsResponse,
)

import stress_app.main as stress_main  # noqa: E402
import limmon_app.main as limmon_main  # noqa: E402
import marina_app.main as marina_main  # noqa: E402
import atlas_app.main as atlas_main  # noqa: E402
import work_app.main as work_main  # noqa: E402
from stress_app import db as stress_db  # noqa: E402
from limmon_app import db as limmon_db  # noqa: E402
from marina_app import db as marina_db  # noqa: E402
from atlas_app import db as atlas_db  # noqa: E402
from work_app import db as work_db  # noqa: E402

MANIFEST = ROOT / "data" / "seeds" / "_out" / "manifest.json"

pytestmark = pytest.mark.skipif(
    not (stress_db.db_ready() and limmon_db.db_ready() and marina_db.db_ready()
         and atlas_db.db_ready() and work_db.db_ready() and MANIFEST.exists()),
    reason="Phase-2 service DBs not seeded; run `make seeds` first.",
)

stress = TestClient(stress_main.app)
limmon = TestClient(limmon_main.app)
marina = TestClient(marina_main.app)
atlas = TestClient(atlas_main.app)
work = TestClient(work_main.app)


def _man(sid: str) -> dict:
    return json.loads(MANIFEST.read_text())["scenarios"][sid]


def _envelope_ok(body: dict, source: str) -> None:
    for k in ("source_system", "as_of_date", "data_quality", "correlation_id"):
        assert k in body, f"missing envelope field {k}"
    assert body["source_system"] == source


# ---- stress-analyzer (S3) -------------------------------------------------
def test_stress_scenarios_and_results_reconcile():
    r = stress.get("/api/v1/scenarios")
    ScenariosResponse.model_validate(r.json())  # schema conformance
    s3 = _man("S3")
    r = stress.get("/api/v1/results", params={"scenario_id": "SCN-2008-REPLAY",
                                              "counterparty_id": s3["counterparty_id"]})
    body = r.json()
    StressResultsResponse.model_validate(body)
    _envelope_ok(body, "stress-analyzer")
    item = body["items"][0]
    exp = s3["expected"]["historical"]
    assert item["base_nse_usd"] == exp["base_nse_usd"]
    assert item["stressed_nse_usd"] == exp["stressed_nse_usd"]
    # Reconciliation: uplift == (stressed-base)/base*100.
    assert abs(round((item["stressed_nse_usd"] - item["base_nse_usd"]) / item["base_nse_usd"] * 100, 4)
               - item["uplift_pct"]) < 1e-3


def test_stress_unknown_scenario_404():
    assert stress.get("/api/v1/results", params={"scenario_id": "BOGUS"}).status_code == 404


# ---- limmon (S2) -------------------------------------------------------------
def test_limmon_hard_breach_and_hierarchy():
    s2 = _man("S2")
    r = limmon.get("/api/v1/limits", params={"counterparty_id": s2["counterparty_id"]})
    body = r.json()
    LimitStatusResponse.model_validate(body)
    _envelope_ok(body, "lms")
    hb = s2["expected"]["hard_breach"]
    prod = next(i for i in body["items"] if i["limit_id"] == hb["limit_id"])
    assert prod["breach_status"] == "BREACH" and prod["limit_type"] == "HARD"
    assert prod["utilized_usd"] > prod["limit_usd"]
    entity = next(i for i in body["items"] if i["level"] == "ENTITY")
    assert entity["breach_status"] in ("NONE", "WARNING")  # entity unbreached


def test_limmon_breaches_filter_and_soft_breach():
    body = limmon.get("/api/v1/breaches", params={"severity": "BREACH"}).json()
    BreachesResponse.model_validate(body)
    assert all(i["breach_status"] == "BREACH" for i in body["items"])
    # The soft breach exists across the full breaches list.
    allb = limmon.get("/api/v1/breaches").json()["items"]
    assert any(i["limit_type"] == "SOFT" and i["breach_status"] != "NONE" for i in allb)


# ---- marina (S4) ----------------------------------------------------------
def test_marina_rwa_movement_and_category_sums():
    s4 = _man("S4")
    body = marina.get("/api/v1/rwa").json()
    RwaResponse.model_validate(body)
    _envelope_ok(body, "marina")
    assert round(sum(c["rwa_usd"] for c in body["categories"]), 2) == body["total_rwa_usd"]
    mv = body["movement"]
    assert round(sum(d["amount_usd"] for d in mv["drivers"]), 2) == mv["delta_usd"]
    assert round(mv["closing_rwa_usd"] - mv["opening_rwa_usd"], 2) == mv["delta_usd"]
    assert body["total_rwa_usd"] == s4["expected"]["total_rwa_usd"]


def test_marina_hvar_is_stale_and_capital_series():
    hv = marina.get("/api/v1/hvar").json()
    HvarResponse.model_validate(hv)
    assert hv["data_quality"] == "STALE"  # F3 alignment
    cap = marina.get("/api/v1/capital-ratios").json()
    CapitalRatiosResponse.model_validate(cap)
    assert len(cap["items"]) >= 4  # full quarterly series


# ---- atlas-lineage (S5, F2, F3) -------------------------------------------
def test_atlas_nse_lineage_and_definition():
    body = atlas.get("/api/v1/metadata", params={"term": "NSE"}).json()
    MetadataResponse.model_validate(body)
    _envelope_ok(body, "atlas-lineage")
    assert "Net Stress Exposure" in body["definition"]["definition"]
    chain = [e["to_node"] for e in body["upstream_lineage"]]
    for node in ("MadRisk Credit", "Netting Engine", "Risk Engine", "SLAM Feed"):
        assert node in chain


def test_atlas_entity_mapping_resolved_ambiguous_notfound():
    resolved = atlas.get("/api/v1/entity-mappings", params={"alias": "Goldman"}).json()
    EntityMappingsResponse.model_validate(resolved)
    assert resolved["status"] == "RESOLVED"
    assert resolved["candidates"][0]["counterparty_id"] == "GS_001_NYC"
    amb = atlas.get("/api/v1/entity-mappings", params={"alias": "Meridian"}).json()
    assert amb["status"] == "AMBIGUOUS" and len(amb["candidates"]) >= 2
    nf = atlas.get("/api/v1/entity-mappings", params={"alias": "Nonesuch Bank"}).json()
    assert nf["status"] == "NOT_FOUND"


def test_atlas_stale_attribute_f3():
    dq = atlas.get("/api/v1/data-quality", params={"attribute_id": "ATTR-HVAR"}).json()
    assert dq["items"][0]["data_quality"] == "STALE"


def test_atlas_graph_nodes_and_edges_export_ws2():
    """Phase 4 (WS2): the enriched-universe endpoints export new node/edge types (ingestion source)."""
    nodes = atlas.get("/api/v1/graph/nodes").json()
    _envelope_ok(nodes, "atlas-lineage")
    kinds = {n["kind"] for n in nodes["items"]}
    assert {"Desk", "Document", "Currency", "FxFeed", "BusinessLine", "Concept"} <= kinds
    assert nodes["total"] == len(nodes["items"]) > 0
    edges = atlas.get("/api/v1/graph/edges").json()
    _envelope_ok(edges, "atlas-lineage")
    # The FX branch that gives NSE a ≥4-hop lineage is present.
    pairs = {(e["src"], e["dst"]) for e in edges["items"]}
    assert ("Netting Engine", "FX Conversion") in pairs
    assert ("FX Conversion", "FX Rates Feed") in pairs


# ---- work-management (S6) -------------------------------------------------
def test_work_epic_rollup_and_blocker():
    s6 = _man("S6")
    epic = work.get(f"/api/v1/epics/{s6['expected']['epic_key']}").json()
    EpicResponse.model_validate(epic)
    _envelope_ok(epic, "work-management")
    r = epic["rollup"]
    assert r["open"] + r["in_progress"] + r["in_review"] + r["done"] + r["blocked"] == r["total"]
    blocked = work.get("/api/v1/issues", params={"blocked": "true"}).json()
    IssuesResponse.model_validate(blocked)
    keys = {i["key"] for i in blocked["items"]}
    assert s6["expected"]["blocker_key"] in keys
    blk = next(i for i in blocked["items"] if i["key"] == s6["expected"]["blocker_key"])
    assert blk["blocker_reason"]


def test_work_release_has_categorized_issues():
    rel = work.get("/api/v1/releases/REL-2026.05").json()
    assert rel["release"]["release_id"] == "REL-2026.05"
    assert len(rel["issues"]) >= 1
    assert any(i["category"] for i in rel["issues"])
