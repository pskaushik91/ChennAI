"""Marina seed generation: HVAR, GSST, RWA by category, capital ratios, RWA movement.

Invariants (S4): category RWA sums exactly to total; QoQ movement drivers sum exactly to the
period delta (last driver takes the remainder). Quarterly series over the canonical calendar.
"""

from __future__ import annotations

import random
from typing import Any

from data.canonical.loader import Registry

from .common import round_millions

_FRAMEWORK = "Basel III"
_MIN_CET1 = 10.5

# Deterministic total RWA per quarter (USD). Q1->Q2 delta = +4.3B (source-doc shape).
_TOTAL_RWA = {
    "2025-Q1": 268_200_000_000.0,
    "2025-Q2": 271_600_000_000.0,
    "2025-Q3": 274_800_000_000.0,
    "2025-Q4": 279_500_000_000.0,
    "2026-Q1": 281_100_000_000.0,
    "2026-Q2": 285_400_000_000.0,
}
_CAT_SPLIT = {"CREDIT": 0.694, "MARKET": 0.183}  # OPERATIONAL = remainder
_APPROACH = {"CREDIT": "IRB", "MARKET": "STANDARDIZED", "OPERATIONAL": "STANDARDIZED"}

# CET1 ratios per quarter (percent); Tier1/Total derived with fixed spreads.
_CET1 = {"2025-Q1": 12.6, "2025-Q2": 12.7, "2025-Q3": 12.8,
         "2025-Q4": 13.0, "2026-Q1": 13.1, "2026-Q2": 13.2}

# Phase 3 (WS4): business-line share of total RWA (fixed weights; last line = remainder).
_BL_WEIGHTS = [
    ("BL-CORP", 0.24), ("BL-GFI", 0.21), ("BL-MKTS", 0.16),
    ("BL-FX", 0.13), ("BL-EQ", 0.11), ("BL-CMDTY", 0.08),
    # BL-FIN takes the remainder so line totals sum exactly to total RWA.
]
_BL_REMAINDER = "BL-FIN"

_HVAR_PORTFOLIOS = ["PF-01", "PF-02", "PF-03", "PF-04", "PF-05"]
_GSST_PORTFOLIOS = ["PF-01", "PF-04"]
_GSST_SCENARIOS = ["SCN-2008-REPLAY", "SCN-RATE-300BP", "SCN-COVID-REPLAY"]


def _categories(total: float) -> list[dict]:
    credit = round_millions(total * _CAT_SPLIT["CREDIT"])
    market = round_millions(total * _CAT_SPLIT["MARKET"])
    operational = round(total - credit - market, 2)  # remainder → exact sum
    out = []
    for cat, rwa in (("CREDIT", credit), ("MARKET", market), ("OPERATIONAL", operational)):
        out.append({
            "category": cat, "rwa_usd": rwa, "approach": _APPROACH[cat],
            "pct_of_total": round(rwa / total * 100.0, 4),
        })
    return out


def _movement(from_p: str, to_p: str) -> dict:
    opening = _TOTAL_RWA[from_p]
    closing = _TOTAL_RWA[to_p]
    delta = round(closing - opening, 2)
    new_business = round_millions(abs(delta) * 1.4 + 2_000_000_000)
    rating = round_millions(abs(delta) * 0.5)
    fx = -round_millions(abs(delta) * 0.9)
    repayments = round(delta - (new_business + rating + fx), 2)  # remainder → exact
    drivers = [
        {"driver": "New business", "amount_usd": new_business, "business_line_id": "BL-CORP"},
        {"driver": "Rating downgrades", "amount_usd": rating, "business_line_id": "BL-GFI"},
        {"driver": "FX movement", "amount_usd": fx, "business_line_id": "BL-FX"},
        {"driver": "Repayments", "amount_usd": repayments, "business_line_id": None},
    ]
    return {
        "from_period": from_p, "to_period": to_p,
        "opening_rwa_usd": opening, "closing_rwa_usd": closing, "delta_usd": delta,
        "drivers": drivers, "largest_mover_business_line_id": "BL-CORP",
    }


def _desk_rwa(reg: Registry, periods: list[str]) -> list[dict]:
    """Desk-grain RWA: desk rows sum to their business line; lines sum to total (WS4)."""
    bl_names = {bl["business_line_id"]: bl["name"] for bl in reg.business_lines}
    desks_by_bl: dict[str, list[dict]] = {}
    for d in reg.desks:
        desks_by_bl.setdefault(d["business_line_id"], []).append(d)

    rows: list[dict] = []
    for period in periods:
        total = _TOTAL_RWA[period]
        allocated = 0.0
        bl_totals: list[tuple[str, float]] = []
        for bl_id, w in _BL_WEIGHTS:
            amt = round_millions(total * w)
            allocated += amt
            bl_totals.append((bl_id, amt))
        bl_totals.append((_BL_REMAINDER, round(total - allocated, 2)))  # exact remainder

        for bl_id, bl_total in bl_totals:
            desks = desks_by_bl[bl_id]
            desk_alloc = 0.0
            for i, desk in enumerate(desks):
                if i < len(desks) - 1:
                    amt = round_millions(bl_total * 0.62)
                    desk_alloc += amt
                else:
                    amt = round(bl_total - desk_alloc, 2)  # last desk takes the remainder
                rows.append({
                    "period": period, "business_line_id": bl_id,
                    "business_line_name": bl_names[bl_id],
                    "desk_id": desk["desk_id"], "desk_name": desk["name"],
                    "rwa_usd": amt,
                })
    return rows


def generate_marina(reg: Registry, anchor: str) -> tuple[dict, dict[str, Any], dict[str, Any]]:
    periods = reg.calendar["quarters"]
    pf_names = {p["portfolio_id"]: p["name"] for p in reg.portfolios}
    scen_names = {s["scenario_id"]: s["name"] for s in reg.scenarios}

    rwa_by_period = {p: _categories(_TOTAL_RWA[p]) for p in periods}
    movements = [_movement(periods[i - 1], periods[i]) for i in range(1, len(periods))]
    rwa_by_desk = _desk_rwa(reg, periods)

    capital = []
    for p in periods:
        cet1 = _CET1[p]
        capital.append({
            "period": p, "cet1_ratio_pct": cet1,
            "tier1_ratio_pct": round(cet1 + 1.3, 2), "total_capital_ratio_pct": round(cet1 + 3.6, 2),
            "regulatory_min_cet1_pct": _MIN_CET1, "total_rwa_usd": _TOTAL_RWA[p],
        })

    hvar = []
    for p in periods:
        for i, pid in enumerate(_HVAR_PORTFOLIOS):
            rng = random.Random(f"hvar:{pid}:{p}")
            base = 250_000_000 + i * 90_000_000
            val = round_millions(base * (1.0 + rng.uniform(-0.08, 0.12)))
            prior_val = round_millions(val * (1.0 - rng.uniform(0.02, 0.12)))
            hvar.append({
                "portfolio_id": pid, "portfolio_name": pf_names.get(pid, pid),
                "confidence": 99, "horizon": "10d",
                "hvar_usd": val, "prior_period": p, "prior_hvar_usd": prior_val,
                "change_pct": round((val - prior_val) / prior_val * 100.0, 4) if prior_val else 0.0,
                "period": p,
            })

    gsst = []
    for p in periods:
        for sid in _GSST_SCENARIOS:
            for pid in _GSST_PORTFOLIOS:
                rng = random.Random(f"gsst:{sid}:{pid}:{p}")
                loss = -round_millions(700_000_000 + rng.uniform(0, 900_000_000))
                peak = -round_millions(abs(loss) * (1.4 + rng.uniform(0.1, 0.6)))
                gsst.append({
                    "scenario_id": sid, "scenario_name": scen_names.get(sid, sid),
                    "portfolio_id": pid, "portfolio_name": pf_names.get(pid, pid),
                    "stressed_pnl_usd": loss, "historical_peak_usd": peak,
                    "historical_peak_label": "Mar 2020 COVID shock", "period": p,
                })

    artifact = {
        "source_system": "marina",
        "anchor_as_of_date": anchor,
        "framework": _FRAMEWORK,
        "periods": periods,
        "rwa_by_period": rwa_by_period,
        "rwa_by_desk": rwa_by_desk,
        "movements": movements,
        "capital": capital,
        "hvar": hvar,
        "gsst": gsst,
    }

    # S4 manifest: latest movement (Q1->Q2), Q2 categories + capital, one HVAR ref.
    latest_mv = movements[-1]
    q2 = periods[-1]
    q2_cats = rwa_by_period[q2]
    q2_cap = next(c for c in capital if c["period"] == q2)
    s4_entry = {
        "scenario_id": "S4",
        "description": "RWA by category + QoQ movement (drivers sum to delta) + capital ratios.",
        "from_period": latest_mv["from_period"],
        "to_period": q2,
        "expected": {
            "total_rwa_usd": _TOTAL_RWA[q2],
            "category_sum_usd": round(sum(c["rwa_usd"] for c in q2_cats), 2),
            "movement": {
                "opening_rwa_usd": latest_mv["opening_rwa_usd"],
                "closing_rwa_usd": latest_mv["closing_rwa_usd"],
                "delta_usd": latest_mv["delta_usd"],
                "driver_sum_usd": round(sum(d["amount_usd"] for d in latest_mv["drivers"]), 2),
            },
            "cet1_ratio_pct": q2_cap["cet1_ratio_pct"],
            "regulatory_min_cet1_pct": _MIN_CET1,
        },
        "invariants": [
            "category_sum_usd == total_rwa_usd",
            "movement.driver_sum_usd == movement.delta_usd",
            "movement.closing - movement.opening == movement.delta_usd",
        ],
    }

    # S13 manifest (Phase 3 WS4): desk-level RWA rolls up exactly at every level.
    q2_desks = [r for r in rwa_by_desk if r["period"] == q2]
    corp_desks = [r for r in q2_desks if r["business_line_id"] == "BL-CORP"]
    s13_entry = {
        "scenario_id": "S13",
        "description": "Desk-level RWA reconciles up the hierarchy (desk → business line → total).",
        "to_period": q2,
        "expected": {
            "period": q2,
            "total_rwa_usd": _TOTAL_RWA[q2],
            "desk_rows": len(q2_desks),
            "bl_corp_desk_sum_usd": round(sum(r["rwa_usd"] for r in corp_desks), 2),
            "all_desk_sum_usd": round(sum(r["rwa_usd"] for r in q2_desks), 2),
        },
        "invariants": [
            "sum(desk rwa within a business line) == business-line rwa",
            "sum(all desk rwa in a period) == total_rwa_usd",
        ],
    }
    return artifact, s4_entry, s13_entry
