"""Contract tests for the Phase-3 (WS4) service surfaces, self-contained via TestClient.

Covers every new endpoint/field: madrisk PFE/MtM + intraday, stress scenario parameters,
LimMon limit states + change audit, marina desk-level RWA + query surface, atlas variance
inputs, work documents + comments. Validates schema conformance + envelope and asserts
the S10-S14/V1 manifest facts round-trip. Requires `make seeds`. No LLM.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

import atlas_app.main as atlas_main  # noqa: E402
import limmon_app.main as limmon_main  # noqa: E402
import madrisk_app.main as madrisk_main  # noqa: E402
import marina_app.main as marina_main  # noqa: E402
import stress_app.main as stress_main  # noqa: E402
import work_app.main as work_main  # noqa: E402
from chennai_platform.contracts import (  # noqa: E402
    CommentsResponse,
    DataQualityResponse,
    DeskRwaResponse,
    DocumentDetailResponse,
    DocumentsResponse,
    IntradayResponse,
    LimitAuditResponse,
    LimitStatusResponse,
    MarinaQueryResponse,
    NseResponse,
    ScenarioDetailResponse,
)
from fastapi.testclient import TestClient  # noqa: E402
from limmon_app import db as limmon_db  # noqa: E402
from madrisk_app import db as madrisk_db  # noqa: E402
from marina_app import db as marina_db  # noqa: E402
from work_app import db as work_db  # noqa: E402

MANIFEST = ROOT / "data" / "seeds" / "_out" / "manifest.json"

pytestmark = pytest.mark.skipif(
    not (madrisk_db.db_ready() and limmon_db.db_ready() and marina_db.db_ready()
         and work_db.db_ready() and MANIFEST.exists()),
    reason="service DBs not seeded; run `make seeds` first.",
)

madrisk = TestClient(madrisk_main.app)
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


# ---- madrisk: PFE/MtM + intraday (S10) -------------------------------------
def test_madrisk_nse_carries_pfe_and_mtm():
    s10 = _man("S10")
    r = madrisk.get("/api/v1/nse", params={"counterparty_id": s10["counterparty_id"],
                                           "as_of_date": s10["as_of_date"]})
    assert r.status_code == 200
    body = r.json()
    NseResponse.model_validate(body)
    _envelope_ok(body, "madrisk-credit")
    assert body["pfe_usd"] == s10["expected"]["pfe_usd"]
    assert body["mtm_usd"] == s10["expected"]["mtm_usd"]
    assert body["pfe_usd"] >= body["nse_usd"] >= body["mtm_usd"]


def test_madrisk_intraday_ordered_and_reconciles():
    s10 = _man("S10")
    r = madrisk.get("/api/v1/exposure/intraday",
                    params={"counterparty_id": s10["counterparty_id"], "as_of_date": s10["as_of_date"]})
    assert r.status_code == 200
    body = r.json()
    IntradayResponse.model_validate(body)
    _envelope_ok(body, "madrisk-credit")
    stamps = [s["timestamp"] for s in body["snapshots"]]
    assert stamps == sorted(stamps) and len(stamps) == s10["expected"]["intraday_snapshots"]
    assert body["snapshots"][-1]["nse_usd"] == body["eod_nse_usd"]
    assert body["eod_nse_usd"] == s10["expected"]["nse_usd"]


def test_madrisk_intraday_unknown_counterparty_404():
    r = madrisk.get("/api/v1/exposure/intraday", params={"counterparty_id": "NOPE_000_XXX"})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


# ---- stress: scenario parameters (S11) -------------------------------------
def test_stress_scenario_parameters_exposed_and_reconcile():
    s11 = _man("S11")
    r = stress.get(f"/api/v1/scenarios/{s11['expected']['scenario_id']}")
    assert r.status_code == 200
    body = r.json()
    ScenarioDetailResponse.model_validate(body)
    _envelope_ok(body, "stress-analyzer")
    params = body["parameters"]
    assert params["shock_pct"] == s11["expected"]["shock_pct"]
    assert params["author"] == s11["expected"]["author"]
    # Parameterized reconciliation: stressed = round_millions(base * (1 + shock)).
    expected = float(round(s11["expected"]["base_nse_usd"] * (1 + params["shock_pct"] / 100.0)
                           / 1_000_000) * 1_000_000)
    assert abs(expected - s11["expected"]["stressed_nse_usd"]) < 1.0


# ---- limmon: states + audit (S12) ---------------------------------------------
def test_limmon_hierarchy_carries_states_and_temp_uplift():
    s12 = _man("S12")
    r = limmon.get("/api/v1/limits", params={"counterparty_id": s12["counterparty_id"]})
    assert r.status_code == 200
    body = r.json()
    LimitStatusResponse.model_validate(body)
    _envelope_ok(body, "lms")
    by_id = {i["limit_id"]: i for i in body["items"]}
    temp = by_id[s12["expected"]["temporary"]["limit_id"]]
    base = by_id[s12["expected"]["temporary"]["base_limit_id"]]
    assert temp["status"] == "TEMPORARY" and temp["breach_status"] == "NONE"
    assert base["status"] == "ACTIVE" and base["breach_status"] in ("BREACH", "CRITICAL")


def test_limmon_pending_state_present():
    s12 = _man("S12")
    pend = s12["expected"]["pending"]
    r = limmon.get("/api/v1/limits", params={"counterparty_id": pend["counterparty_id"]})
    items = {i["limit_id"]: i for i in r.json()["items"]}
    assert items[pend["limit_id"]]["status"] == "PENDING_APPROVAL"


def test_limmon_audit_history_chain():
    s12 = _man("S12")
    audit = s12["expected"]["audit"]
    r = limmon.get("/api/v1/limit-audit", params={"counterparty_id": "GS_001_NYC",
                                               "limit_id": audit["limit_id"]})
    assert r.status_code == 200
    body = r.json()
    LimitAuditResponse.model_validate(body)
    _envelope_ok(body, "lms")
    items = body["items"]
    assert len(items) == audit["changes"]
    for a, b in zip(items, items[1:], strict=False):  # pairwise: lengths differ by one by design
        assert a["new_value"] == b["prior_value"]
    assert items[-1]["new_value"] == audit["current_limit_usd"]


def test_limmon_audit_unknown_counterparty_404():
    r = limmon.get("/api/v1/limit-audit", params={"counterparty_id": "NOPE_000_XXX"})
    assert r.status_code == 404


# ---- marina: desk RWA + query surface (S13) --------------------------------
def test_marina_desk_rwa_rolls_up():
    s13 = _man("S13")
    r = marina.get("/api/v1/rwa/desks", params={"period": s13["expected"]["period"]})
    assert r.status_code == 200
    body = r.json()
    DeskRwaResponse.model_validate(body)
    _envelope_ok(body, "marina")
    assert len(body["items"]) == s13["expected"]["desk_rows"]
    assert abs(body["total_rwa_usd"] - s13["expected"]["total_rwa_usd"]) < 1.0
    # Business-line totals equal the sum of their desks.
    for bl in body["business_line_totals"]:
        desk_sum = round(sum(i["rwa_usd"] for i in body["items"]
                             if i["business_line_id"] == bl["business_line_id"]), 2)
        assert abs(desk_sum - bl["rwa_usd"]) < 1.0
    corp = next(b for b in body["business_line_totals"] if b["business_line_id"] == "BL-CORP")
    assert abs(corp["rwa_usd"] - s13["expected"]["bl_corp_desk_sum_usd"]) < 1.0


def test_marina_query_surface_groups_and_validates():
    s13 = _man("S13")
    r = marina.get("/api/v1/query", params={"metric": "rwa", "group_by": "business_line",
                                            "period": s13["expected"]["period"]})
    assert r.status_code == 200
    body = r.json()
    MarinaQueryResponse.model_validate(body)
    _envelope_ok(body, "marina")
    assert abs(sum(row["value_usd"] for row in body["rows"]) - s13["expected"]["total_rwa_usd"]) < 1.0
    r = marina.get("/api/v1/query", params={"metric": "hvar", "group_by": "period,portfolio"})
    MarinaQueryResponse.model_validate(r.json())
    assert r.json()["rows"]


def test_marina_query_unknown_metric_or_key_validation_error():
    r = marina.get("/api/v1/query", params={"metric": "positions", "group_by": "desk"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = marina.get("/api/v1/query", params={"metric": "rwa", "group_by": "trader"})
    assert r.status_code == 422


# ---- atlas: AI-variance inputs (V1) ----------------------------------------
def test_atlas_variance_inputs_retrievable():
    v1 = _man("V1")["expected"]["anomalies"]
    r = atlas.get("/api/v1/data-quality")
    assert r.status_code == 200
    body = r.json()
    DataQualityResponse.model_validate(body)
    _envelope_ok(body, "atlas-lineage")
    dq = {i["attribute_id"]: i for i in body["items"]}
    low = next(a for a in v1 if a["kind"] == "LOW_COMPLETENESS")
    assert dq[low["attribute_id"]]["completeness_pct"] == low["completeness_pct"]
    # Missing owner + orphan domain are visible via the attribute catalogue export.
    r = atlas.get("/api/v1/attributes", params={"limit": 500})
    attrs = {i["attribute_id"]: i for i in r.json()["items"]}
    missing = next(a for a in v1 if a["kind"] == "MISSING_OWNER")
    orphan = next(a for a in v1 if a["kind"] == "ORPHAN_LINEAGE")
    assert attrs[missing["attribute_id"]]["owner"] == ""
    domains = {d["domain_id"] for d in atlas.get("/api/v1/domains").json()["items"]}
    assert attrs[orphan["attribute_id"]]["domain_id"] not in domains


@pytest.mark.parametrize("term,expected", [
    ("RWA", "ATTR-RWA"),                      # not "Desk RWA", which merely contains it
    ("risk-weighted assets", "ATTR-RWA"),     # a seeded synonym (P88)
    ("Potential Future Exposure", "ATTR-PFE"),
])
def test_atlas_metadata_finds_the_metric_named(term, expected):
    body = atlas.get("/api/v1/metadata", params={"term": term}).json()
    assert body["definition"] and body["definition"]["attribute_id"] == expected


def test_atlas_attribute_export_carries_synonyms():
    attrs = {i["attribute_id"]: i for i in
             atlas.get("/api/v1/attributes", params={"limit": 500}).json()["items"]}
    assert "Risk-Weighted Assets" in attrs["ATTR-RWA"]["aliases"]


# ---- work: documents + comments (S14) --------------------------------------
def test_work_documents_and_detail():
    s14 = _man("S14")
    r = work.get("/api/v1/documents")
    assert r.status_code == 200
    body = r.json()
    DocumentsResponse.model_validate(body)
    _envelope_ok(body, "work-management")
    assert body["total"] == s14["expected"]["document_count"]
    r = work.get(f"/api/v1/documents/{s14['expected']['release_doc_id']}")
    detail = r.json()
    DocumentDetailResponse.model_validate(detail)
    assert detail["document"]["linked_issue_keys"] == s14["expected"]["release_doc_linked_keys"]
    # Linked keys resolve to real tickets over HTTP.
    for key in detail["document"]["linked_issue_keys"]:
        assert work.get(f"/api/v1/issues/{key}").status_code == 200


def test_work_comments_filter_and_pagination():
    s14 = _man("S14")
    r = work.get("/api/v1/comments", params={"parent_type": "ISSUE", "parent_id": "CHEN-741"})
    assert r.status_code == 200
    body = r.json()
    CommentsResponse.model_validate(body)
    _envelope_ok(body, "work-management")
    assert sorted(c["comment_id"] for c in body["items"]) == s14["expected"]["blocker_comment_ids"]
    r = work.get("/api/v1/comments", params={"limit": 2, "offset": 0})
    assert len(r.json()["items"]) == 2
    assert r.json()["total"] == s14["expected"]["comment_count"]


def test_work_comments_bad_parent_type_validation_error():
    r = work.get("/api/v1/comments", params={"parent_type": "PAGE"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_work_unknown_document_404():
    r = work.get("/api/v1/documents/DOC-999")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"
