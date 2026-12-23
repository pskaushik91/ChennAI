"""Seed-consistency gate: every scenario present in the manifest, invariants hold.

Self-contained (reads the generated artifacts + manifest; no running stack). Fails fast if the
data is wrong or a scenario has no manifest entry — the contract all other suites depend on.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from chennai_platform.contracts import ExpectationsManifest

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "seeds" / "_out"
MANIFEST = OUT / "manifest.json"

pytestmark = pytest.mark.skipif(not MANIFEST.exists(), reason="seeds not generated; run `make seeds`.")


def _load(name: str) -> dict:
    return json.loads((OUT / name).read_text())


def test_manifest_valid_and_complete():
    m = ExpectationsManifest.model_validate(json.loads(MANIFEST.read_text()))
    # Phase 3 (WS4) adds S10-S14 (enriched per-system data) and V1 (AI-variance seeds);
    # Phase 4 adds S15/S16 (WS1 currency/FX), S17 (WS2 lineage context) and V2 (WS2 variance);
    # P41 adds S18-S20 (multi-date trend: NSE, breach emergence, stressed exposure).
    expected = {f"S{i}" for i in range(1, 21)} | {f"F{i}" for i in range(1, 6)} | {"V1", "V2"}
    assert set(m.scenarios) == expected, f"missing scenarios: {expected - set(m.scenarios)}"


def test_manifest_publishes_snapshot_dates():
    """Tests and demos read the snapshot dates from here rather than hard-coding them (P41)."""
    m = ExpectationsManifest.model_validate(json.loads(MANIFEST.read_text()))
    assert len(m.snapshot_dates) >= 3, "need >= 3 snapshot dates for trend questions"
    assert m.snapshot_dates == sorted(m.snapshot_dates)
    assert m.snapshot_dates[-1] == m.anchor_as_of_date


def test_madrisk_utilization_invariant():
    art = _load("madrisk_credit.json")
    for e in art["exposures"]:
        assert abs(round(e["nse_usd"] / e["limit_usd"] * 100, 4) - e["utilization_pct"]) < 1e-6
        assert abs(round(sum(p["exposure_usd"] for p in e["products"]), 2) - e["nse_usd"]) < 1.0


def test_stress_reconciles_to_madrisk_base():
    """Stress results reconcile to the madrisk NSE at their OWN as-of date (P41: 4 dates)."""
    md = {(e["counterparty_id"], e["as_of_date"]): e["nse_usd"]
          for e in _load("madrisk_credit.json")["exposures"]}
    checked = 0
    for r in _load("stress_analyzer.json")["results"]:
        key = (r["entity_id"], r["as_of_date"])
        if r["scope"] == "COUNTERPARTY" and key in md:
            assert abs(r["base_nse_usd"] - md[key]) < 1.0, f"stress base mismatch at {key}"
            checked += 1
    assert checked, "no counterparty-scope stress results were reconciled"


def test_marina_driver_and_category_sums():
    art = _load("marina.json")
    totals = {c["period"]: c["total_rwa_usd"] for c in art["capital"]}
    for period, cats in art["rwa_by_period"].items():
        assert abs(round(sum(c["rwa_usd"] for c in cats), 2) - totals[period]) < 1.0
    for mv in art["movements"]:
        assert abs(round(sum(d["amount_usd"] for d in mv["drivers"]), 2) - mv["delta_usd"]) < 1.0


def test_limmon_has_hard_and_soft_breaches():
    limits = _load("lms.json")["limits"]
    hard = [x for x in limits if x["limit_type"] == "HARD" and x["breach_status"] in ("BREACH", "CRITICAL")]
    soft = [x for x in limits if x["limit_type"] == "SOFT" and x["breach_status"] in ("BREACH", "CRITICAL")]
    assert hard and soft


def test_f5_conflict_is_intentional_and_marked():
    m = json.loads(MANIFEST.read_text())["scenarios"]["F5"]
    assert m["intentional_conflict"] is True
    assert m["expected"]["madrisk_nse_usd"] != m["expected"]["lms_utilized_usd"]


def test_atlas_has_stale_attribute_and_ambiguous_alias():
    art = _load("atlas_lineage.json")
    assert any(a["data_quality"] == "STALE" for a in art["attributes"])  # F3
    meridian = [m for m in art["entity_mappings"] if m["alias"].lower() == "meridian"]
    assert len({m["counterparty_id"] for m in meridian}) >= 2  # F2


# ---- Phase 3 (WS4) invariants ----------------------------------------------

def test_madrisk_pfe_mtm_and_intraday_invariants():
    art = _load("madrisk_credit.json")
    anchor = art["anchor_as_of_date"]
    close = {}
    for e in art["exposures"]:
        assert e["pfe_usd"] >= e["nse_usd"]
        assert 0 < e["mtm_usd"] <= e["nse_usd"]
        if e["as_of_date"] == anchor:
            close[e["counterparty_id"]] = e["nse_usd"]
    by_cp: dict[str, list] = {}
    for s in art["intraday"]:
        by_cp.setdefault(s["counterparty_id"], []).append(s)
    assert set(by_cp) == set(close)  # intraday covers every anchor-date counterparty
    for cid, snaps in by_cp.items():
        stamps = [s["timestamp"] for s in snaps]
        assert stamps == sorted(stamps)
        assert snaps[-1]["nse_usd"] == close[cid]  # final snapshot == daily close


def test_stress_parameterized_shock_reconciles():
    art = _load("stress_analyzer.json")
    params = {s["scenario_id"]: s["parameters"] for s in art["scenarios"]}
    assert all(p and "shock_pct" in p and p["author"] for p in params.values())
    for r in art["results"]:
        shock = params[r["scenario_id"]]["shock_pct"] / 100.0
        expected = float(round(r["base_nse_usd"] * (1 + shock) / 1_000_000) * 1_000_000)
        assert abs(expected - r["stressed_nse_usd"]) < 1.0


def test_limmon_states_and_audit_chain_integrity():
    art = _load("lms.json")
    limits = {x["limit_id"]: x for x in art["limits"]}
    statuses = {x["status"] for x in art["limits"]}
    assert {"ACTIVE", "TEMPORARY", "PENDING_APPROVAL"} <= statuses
    # Audit chains: consecutive changes link and terminate at the stored amount.
    chains: dict[str, list] = {}
    for c in art["limit_changes"]:
        chains.setdefault(c["limit_id"], []).append(c)
    assert chains
    for limit_id, changes in chains.items():
        changes.sort(key=lambda c: c["changed_at"])
        for a, b in zip(changes, changes[1:], strict=False):  # pairwise: lengths differ by one
            assert a["new_value"] == b["prior_value"], f"audit chain broken for {limit_id}"
        assert changes[-1]["new_value"] == limits[limit_id]["limit_usd"]
    # The temporary uplift clears the breach while the base row keeps it (S12).
    m = json.loads(MANIFEST.read_text())["scenarios"]["S12"]["expected"]["temporary"]
    assert limits[m["limit_id"]]["breach_status"] == "NONE"
    assert limits[m["base_limit_id"]]["breach_status"] in ("BREACH", "CRITICAL")


def test_marina_desk_rollups():
    art = _load("marina.json")
    totals = {c["period"]: c["total_rwa_usd"] for c in art["capital"]}
    by_period_bl: dict[tuple, float] = {}
    by_period: dict[str, float] = {}
    for r in art["rwa_by_desk"]:
        by_period_bl[(r["period"], r["business_line_id"])] = round(
            by_period_bl.get((r["period"], r["business_line_id"]), 0.0) + r["rwa_usd"], 2)
        by_period[r["period"]] = round(by_period.get(r["period"], 0.0) + r["rwa_usd"], 2)
    for period, total in totals.items():
        assert abs(by_period[period] - total) < 1.0  # desk sum == total RWA
    assert len({bl for (_, bl) in by_period_bl}) >= 6  # desk detail spans the business lines


def test_work_documents_and_comments_resolve():
    art = _load("work_management.json")
    keys = {i["key"] for i in art["issues"]}
    doc_ids = {d["doc_id"] for d in art["documents"]}
    assert art["documents"] and art["comments"]
    for d in art["documents"]:
        assert all(k in keys for k in d["linked_issue_keys"])
    for c in art["comments"]:
        target = keys if c["parent_type"] == "ISSUE" else doc_ids
        assert c["parent_id"] in target


def test_fx_exact_reconstruction_all_money_rows():
    """Phase 4 (WS1): every non-USD money row reconstructs USD exactly from native × rate."""
    mad = _load("madrisk_credit.json")
    for e in mad["exposures"]:
        if e["currency"] == "USD":
            assert e["nse_native"] is None and e["fx_rate_used"] is None
            continue
        assert round(e["nse_native"] * e["fx_rate_used"], 2) == e["nse_usd"]
        assert round(e["collateral_native"] * e["fx_rate_used"], 2) == e["collateral_usd"]
    lms = _load("lms.json")
    for lim in lms["limits"]:
        if lim["currency"] == "USD":
            continue
        assert round(lim["limit_native"] * lim["fx_rate_used"], 2) == lim["limit_usd"]
        assert round(lim["utilized_native"] * lim["fx_rate_used"], 2) == lim["utilized_usd"]


def test_fx_booking_distribution_and_series():
    """Booking-currency assignment matches the canonical model; the FX series covers all quotes."""
    from data.canonical import load_registry

    reg = load_registry()
    mad = _load("madrisk_credit.json")
    for cp in mad["counterparties"]:
        assert cp["booking_currency"] == reg.booking_currency(cp["counterparty_id"])
    # A clear USD majority is preserved (Phase-1–3 figures stay the primary path).
    usd = sum(1 for c in mad["counterparties"] if c["booking_currency"] == "USD")
    assert usd > len(mad["counterparties"]) / 2
    fx = _load("fx_rates.json")
    assert set(fx["quote_currencies"]) == {"EUR", "GBP", "JPY", "SGD"}
    assert all(r["rate"] > 0 and r["base_currency"] == "USD" for r in fx["rates"])


def test_s16_crossing_is_fx_driven():
    s16 = json.loads(MANIFEST.read_text())["scenarios"]["S16"]["expected"]
    a, b = s16["date_a"], s16["date_b"]
    assert a["utilization_pct"] < 100.0 < b["utilization_pct"]
    assert b["fx_rate_used"] > a["fx_rate_used"]  # crossing is purely the FX move
    assert round(s16["nse_native"] * a["fx_rate_used"], 2) == a["nse_usd"]
    assert round(s16["nse_native"] * b["fx_rate_used"], 2) == b["nse_usd"]


def test_regeneration_is_byte_identical():
    """Phase 3 (WS4): running the generator again must reproduce every artifact byte-for-byte."""
    import hashlib

    from data.seeds import generate

    def _hashes() -> dict[str, str]:
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(OUT.glob("*.json"))}

    before = _hashes()
    generate.main()
    assert _hashes() == before


def test_every_metric_synonym_names_exactly_one_metric():
    """P88: a synonym two metrics shared would silently pick one of them."""
    attrs = _load("atlas_lineage.json")["attributes"]
    owner: dict[str, str] = {}
    for a in attrs:
        for term in {t.lower().replace("-", " ") for t in (a["name"], *a["aliases"])}:
            assert owner.setdefault(term, a["attribute_id"]) == a["attribute_id"], term
    rwa = next(a for a in attrs if a["attribute_id"] == "ATTR-RWA")
    assert "Risk-Weighted Assets" in rwa["aliases"]


def test_atlas_variance_anomalies_present():
    art = _load("atlas_lineage.json")
    attrs = {a["attribute_id"]: a for a in art["attributes"]}
    domains = {d["domain_id"] for d in art["domains"]}
    v1 = json.loads(MANIFEST.read_text())["scenarios"]["V1"]["expected"]["anomalies"]
    kinds = {a["kind"] for a in v1}
    assert {"STALE", "LOW_COMPLETENESS", "MISSING_OWNER", "ORPHAN_LINEAGE"} <= kinds
    for a in v1:
        rec = attrs[a["attribute_id"]]
        if a["kind"] == "STALE":
            assert rec["data_quality"] == "STALE"
        elif a["kind"] == "LOW_COMPLETENESS":
            assert rec["completeness_pct"] < 90
        elif a["kind"] == "MISSING_OWNER":
            assert not rec["owner"]
        elif a["kind"] == "ORPHAN_LINEAGE":
            assert rec["domain_id"] not in domains
