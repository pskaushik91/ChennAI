"""Stress Analyzer seed generation. Stressed results reconcile to madrisk base (S3).

For every scenario, each counterparty's stressed NSE is **computed from the scenario's
shock parameters**: stressed = round_millions(base_nse * (1 + shock_pct/100)) — Phase 3
(WS4) surfaces those parameters + authoring metadata read-only (S11), so parameterized
recomputation is verifiable. base_nse is the madrisk anchor-date NSE, echoed in the
result so movements are traceable; uplift_pct and pnl are derived exactly (S3 invariant).
"""

from __future__ import annotations

import random
from typing import Any

from data.canonical.loader import Registry

from .common import AnchorFact, round_millions

# Deterministic per-scenario shock factors (fraction uplift on base NSE).
_SHOCK_BY_KIND = {
    "HISTORICAL": 0.42,
    "RATE_SHOCK": 0.28,
    "EQUITY_SHOCK": 0.30,
    "FX_SHOCK": 0.14,
    "CREDIT_SHOCK": 0.24,
}
# Scenario-specific overrides so the catalogue has visibly distinct magnitudes.
_SHOCK_BY_ID = {
    "SCN-2008-REPLAY": 0.48,
    "SCN-RATE-300BP": 0.35,
    "SCN-RATE-200BP": 0.22,
    "SCN-COVID-REPLAY": 0.40,
    "SCN-EM-STRESS": 0.30,
}

# Portfolios that receive aggregate stressed results (subset of the registry portfolios).
_PORTFOLIO_MEMBERSHIP = {
    "PF-01": ["GS_001_NYC", "DB_002_FRA", "JPM_004_NYC"],   # FI Trading Book
    "PF-04": ["MS_005_NYC", "HSBC_006_HKG", "CITI_009_NYC"],  # FX Trading Book
    "PF-05": ["BLK_013_NYC", "PIM_014_LAX", "UBS_010_ZRH"],   # Equity Derivatives Book
}


def _shock_for(scenario: dict) -> float:
    return _SHOCK_BY_ID.get(scenario["scenario_id"], _SHOCK_BY_KIND.get(scenario["kind"], 0.25))


# Scenario-authoring metadata (Phase 3 WS4): deterministic, read-only.
_AUTHOR = "Stress Methodology Team (demo)"
_CALIBRATION_BY_KIND = {
    "HISTORICAL": "Calibrated to the named historical episode's observed market moves.",
    "RATE_SHOCK": "Parallel yield-curve shift calibrated to rate-vol percentiles.",
    "EQUITY_SHOCK": "Broad index drawdown calibrated to equity-vol percentiles.",
    "FX_SHOCK": "USD appreciation calibrated to G10 FX-vol percentiles.",
    "CREDIT_SHOCK": "Spread widening calibrated to credit-index history.",
}


def _parameters(scenario: dict) -> dict:
    shock = _shock_for(scenario)
    return {
        "shock_type": scenario["kind"],
        "shock_pct": round(shock * 100.0, 4),
        "calibration_vintage": scenario["vintage"],
        "calibration_inputs": _CALIBRATION_BY_KIND.get(scenario["kind"], "Standard calibration."),
        "author": _AUTHOR,
        "authored_at": f"{scenario['vintage'][:4]}-03-31",
    }


def _result(scope: str, entity_id: str, entity_name: str, base: float, shock: float) -> dict:
    stressed = round_millions(base * (1.0 + shock))
    uplift_pct = round((stressed - base) / base * 100.0, 4) if base else 0.0
    pnl = round(-(stressed - base), 2)
    return {
        "scope": scope,
        "entity_id": entity_id,
        "entity_name": entity_name,
        "base_nse_usd": base,
        "stressed_nse_usd": stressed,
        "uplift_pct": uplift_pct,
        "pnl_usd": pnl,
    }


def generate_stress(
    reg: Registry, facts_by_date: dict[str, dict[str, AnchorFact]], snapshots: list[str]
) -> tuple[dict, dict[str, Any], dict[str, Any], dict[str, Any]]:
    anchor = snapshots[-1]
    anchor_facts = facts_by_date[anchor]
    scenarios_out = []
    results = []  # flat list of {scenario_id, as_of_date, ...result}
    pf_names = {p["portfolio_id"]: p["name"] for p in reg.portfolios}

    for scenario in reg.scenarios:
        sid = scenario["scenario_id"]
        shock = _shock_for(scenario)
        scenarios_out.append({
            "scenario_id": sid,
            "name": scenario["name"],
            "kind": scenario["kind"],
            "vintage": scenario["vintage"],
            "assumptions": scenario["assumptions"],
            "parameters": _parameters(scenario),
        })
        # A stress run per snapshot date (P41): the shock is constant, so the stressed figure
        # moves only because the base exposure moved — which is what makes the trend readable.
        for d in snapshots:
            facts = facts_by_date[d]
            # Counterparty-level stressed results.
            for cid, fact in facts.items():
                r = _result("COUNTERPARTY", cid, fact.display_name, fact.nse_usd, shock)
                r.update({"scenario_id": sid, "as_of_date": d})
                results.append(r)
            # Portfolio-level aggregate stressed results.
            for pid, members in _PORTFOLIO_MEMBERSHIP.items():
                base = round_millions(sum(facts[m].nse_usd for m in members if m in facts))
                r = _result("PORTFOLIO", pid, pf_names.get(pid, pid), base, shock)
                r.update({"scenario_id": sid, "as_of_date": d})
                results.append(r)

    artifact = {
        "source_system": "stress-analyzer",
        "anchor_as_of_date": anchor,
        "snapshot_dates": snapshots,
        "scenarios": scenarios_out,
        "results": results,
    }

    # S3 manifest: 2008 replay (historical) + 300bp (rate shock) for GS_001_NYC.
    s3_subject = "GS_001_NYC"
    hist = next(r for r in results
                if r["scenario_id"] == "SCN-2008-REPLAY" and r["entity_id"] == s3_subject
                and r["as_of_date"] == anchor)
    rate = next(r for r in results
                if r["scenario_id"] == "SCN-RATE-300BP" and r["entity_id"] == s3_subject
                and r["as_of_date"] == anchor)
    s3_entry = {
        "scenario_id": "S3",
        "description": "Stressed results reconcile to madrisk base exposure (historical + rate shock).",
        "counterparty_id": s3_subject,
        "as_of_date": anchor,
        "expected": {
            "historical": {
                "scenario_id": "SCN-2008-REPLAY", "vintage": "2026-Q2",
                "base_nse_usd": hist["base_nse_usd"], "stressed_nse_usd": hist["stressed_nse_usd"],
                "uplift_pct": hist["uplift_pct"], "pnl_usd": hist["pnl_usd"],
            },
            "rate_shock": {
                "scenario_id": "SCN-RATE-300BP", "vintage": "2026-Q2",
                "base_nse_usd": rate["base_nse_usd"], "stressed_nse_usd": rate["stressed_nse_usd"],
                "uplift_pct": rate["uplift_pct"], "pnl_usd": rate["pnl_usd"],
            },
        },
        "invariants": [
            "base_nse_usd == madrisk anchor NSE for the counterparty",
            "stressed_nse_usd > base_nse_usd for a positive-shock scenario",
            "uplift_pct == round((stressed-base)/base*100, 4)",
        ],
    }

    # S11 manifest (Phase 3 WS4): stressed results derive from the published shock params.
    rate_scen = next(s for s in scenarios_out if s["scenario_id"] == "SCN-RATE-300BP")
    params = rate_scen["parameters"]
    s11_entry = {
        "scenario_id": "S11",
        "description": "Parameterized shock computation: stressed = f(base, shock_pct); authoring metadata exposed.",
        "counterparty_id": s3_subject,
        "as_of_date": anchor,
        "expected": {
            "scenario_id": "SCN-RATE-300BP",
            "shock_pct": params["shock_pct"],
            "author": params["author"],
            "base_nse_usd": rate["base_nse_usd"],
            "stressed_nse_usd": rate["stressed_nse_usd"],
        },
        "invariants": [
            "stressed_nse_usd == round_millions(base_nse_usd * (1 + shock_pct/100))",
            "every scenario exposes parameters (shock_type, shock_pct, author, authored_at)",
        ],
    }

    # ---- S20 (P41): stressed-exposure trend across the snapshot dates --------
    # Same scenario, same shock, four dates: the stressed figure tracks the base exposure, so
    # "is our stressed exposure getting worse?" is answerable and traceable to the driver.
    s20_scenario = "SCN-2008-REPLAY"
    s20_points = [
        {
            "as_of_date": d,
            "base_nse_usd": r["base_nse_usd"],
            "stressed_nse_usd": r["stressed_nse_usd"],
            "uplift_pct": r["uplift_pct"],
            "pnl_usd": r["pnl_usd"],
        }
        for d in snapshots
        for r in [next(x for x in results if x["scenario_id"] == s20_scenario
                       and x["entity_id"] == s3_subject and x["as_of_date"] == d)]
    ]
    s20_entry = {
        "scenario_id": "S20",
        "description": "Stressed-exposure trend: one scenario re-run across the snapshot dates.",
        "counterparty_id": s3_subject,
        "as_of_date": anchor,
        "prior_as_of_date": snapshots[-2],
        "expected": {
            "scenario_id": s20_scenario,
            "shock_pct": next(s for s in scenarios_out
                              if s["scenario_id"] == s20_scenario)["parameters"]["shock_pct"],
            "snapshot_dates": snapshots,
            "points": s20_points,
        },
        "invariants": [
            "a stress result exists for the scenario at every snapshot date",
            "base_nse_usd at each date equals the madrisk NSE at that same date",
            "uplift_pct is materially constant across dates (the shock did not change)",
            "stressed_nse_usd moves in the same direction as base_nse_usd",
        ],
    }
    return artifact, s3_entry, s11_entry, s20_entry
