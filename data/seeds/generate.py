"""Deterministic seed generator + expectations manifest (all six systems).

Run: ``python -m data.seeds.generate``. Fully deterministic (fixed RANDOM_SEED) and
**byte-identical run-to-run** (Phase 3 requirement) — the manifest timestamp is derived
from the anchor date, never from the wall clock. Emits per-service seed artifacts and the
manifest that all tests/demos assert against (never pinned source-doc figures — D9/D11).

Phase 3 (WS4) adds: madrisk PFE/mark-to-market + intraday snapshots (S10), stress shock
parameters (S11), lms temporary/pending limits + change audit (S12), marina desk-level
RWA (S13), work documents + comments (S14), and AI-variance anomaly seeds (V1).
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from data.canonical import load_registry
from data.canonical.loader import Registry

from .common import AnchorFact, to_native
from .gen_atlas import generate_atlas
from .gen_fx import FxSeries, generate_fx
from .gen_limmon import generate_limmon
from .gen_marina import generate_marina
from .gen_stress import generate_stress
from .gen_work import generate_work

RANDOM_SEED = 20260701
OUT_DIR = Path(__file__).resolve().parent / "_out"
FX_ARTIFACT = OUT_DIR / "fx_rates.json"
MADRISK_ARTIFACT = OUT_DIR / "madrisk_credit.json"
STRESS_ARTIFACT = OUT_DIR / "stress_analyzer.json"
LIMMON_ARTIFACT = OUT_DIR / "lms.json"
MARINA_ARTIFACT = OUT_DIR / "marina.json"
ATLAS_ARTIFACT = OUT_DIR / "atlas_lineage.json"
WORK_ARTIFACT = OUT_DIR / "work_management.json"
MANIFEST_PATH = OUT_DIR / "manifest.json"

# Counterparties deliberately placed in the anchor-date warning band (>85%, <=100%)
# for scenario S1. GS_001_NYC is the canonical S1 subject.
_WARNING_TARGETS = {"GS_001_NYC": 0.87, "MS_005_NYC": 0.91, "COR_017_NYC": 0.89}
# Mid band (70-85%).
_MID_IDS = ["DB_002_FRA", "JPM_004_NYC", "HSBC_006_HKG", "CITI_009_NYC", "BLK_013_NYC", "UBS_010_ZRH"]

# Phase 4 (WS1) — S16 FX-driven breach. This EUR-booking counterparty has a fixed native
# exposure and a fixed USD limit; as EUR strengthens toward the anchor its USD utilization
# crosses 100% purely from the FX move (WARNING at an early date → BREACH at the anchor).
_FX_BREACH_CP = "BNP_008_PAR"
_FX_BREACH_NATIVE = 1_200_000_000.0  # constant EUR exposure across the window
_FX_BREACH_TARGET_UTIL = 1.02        # anchor-date USD utilization target (breach)
# S15 — a representative non-USD counterparty for the cross-currency answer.
_FX_SAMPLE_CP = "DB_002_FRA"

_LIMIT_RANGES_USD = {
    "BANK": (1_000_000_000, 3_000_000_000),
    "SOVEREIGN": (2_000_000_000, 5_000_000_000),
    "FUND": (300_000_000, 1_000_000_000),
    "CORPORATE": (100_000_000, 600_000_000),
}

# Products used for madrisk exposure breakdowns.
_MADRISK_PRODUCTS = ["PRD-FXD", "PRD-IRD", "PRD-CDS", "PRD-BND", "PRD-LON"]


def _round_millions(x: float) -> float:
    return float(round(x / 1_000_000.0) * 1_000_000)


def _util_flag(utilization_pct: float) -> str:
    """Code-computed severity from USD utilization (warn > 85, breach > 100)."""
    if utilization_pct > 100.0:
        return "BREACH"
    if utilization_pct > 85.0:
        return "WARNING"
    return "NONE"


def _limit_for(rng: random.Random, entity_type: str) -> float:
    lo, hi = _LIMIT_RANGES_USD.get(entity_type, _LIMIT_RANGES_USD["CORPORATE"])
    return _round_millions(rng.uniform(lo, hi))


def _anchor_util(rng: random.Random, cid: str, idx: int) -> float:
    """Deterministic anchor-date utilization fraction per counterparty (realistic mix)."""
    if cid in _WARNING_TARGETS:
        return _WARNING_TARGETS[cid]
    if cid in _MID_IDS:
        return round(rng.uniform(0.70, 0.85), 4)
    # Majority below 70%.
    return round(rng.uniform(0.30, 0.68), 4)


def _split_products(rng: random.Random, nse: float, product_lookup: dict[str, str]) -> list[dict]:
    """Split NSE across 3-5 products summing exactly to NSE (last takes remainder)."""
    k = rng.randint(3, 5)
    chosen = _MADRISK_PRODUCTS[:k]
    weights = [rng.uniform(0.5, 1.5) for _ in chosen]
    total_w = sum(weights)
    out: list[dict] = []
    allocated = 0.0
    for i, pid in enumerate(chosen):
        if i < len(chosen) - 1:
            amt = _round_millions(nse * weights[i] / total_w)
            allocated += amt
        else:
            amt = round(nse - allocated, 2)  # remainder keeps the sum exact
        out.append({
            "product_id": pid,
            "product_name": product_lookup[pid],
            "exposure_usd": amt,
        })
    return out


def _fx_fields(currency: str, native: float | None, rate: float | None, as_of: str | None) -> dict:
    """Additive FX provenance fields for one money row (USD → all None but the currency)."""
    if currency == "USD":
        return {"currency": "USD", "nse_native": None, "limit_native": None,
                "collateral_native": None, "fx_rate_used": None, "fx_as_of": None}
    return {"currency": currency, "fx_rate_used": rate, "fx_as_of": as_of}


def generate_madrisk(
    reg: Registry, rng: random.Random, fx: FxSeries
) -> tuple[dict, dict, dict, dict, dict, dict[str, AnchorFact]]:
    """Build the madrisk-credit artifact, S1/S10/S15/S16 manifest entries, and per-cp anchor facts."""
    dates = reg.calendar["daily_dates"]
    anchor = reg.anchor_as_of_date
    prior = dates[-2] if len(dates) >= 2 else dates[0]
    product_lookup = {p["product_id"]: p["product_name"] for p in reg.products}

    counterparties_out = []
    exposures = []
    anchor_facts: dict[str, AnchorFact] = {}
    s1_entry = None

    for idx, cp in enumerate(reg.counterparties):
        cid = cp["counterparty_id"]
        etype = cp["entity_type"]
        ccy = reg.booking_currency(cid)
        minor = reg.minor_units(ccy)
        # Per-counterparty deterministic sub-stream for stable values.
        cp_rng = random.Random(f"{RANDOM_SEED}:{cid}")
        limit = _limit_for(cp_rng, etype)
        anchor_util = _anchor_util(cp_rng, cid, idx)

        # S16: fixed USD limit sized so the anchor-date USD utilization is a breach (~102%).
        fx_breach_limit = None
        if cid == _FX_BREACH_CP:
            rate_anchor = fx.rate(ccy, anchor)
            fx_breach_limit = _round_millions(_FX_BREACH_NATIVE * rate_anchor / _FX_BREACH_TARGET_UTIL)

        counterparties_out.append({
            "counterparty_id": cid,
            "display_name": cp["display_name"],
            "entity_type": etype,
            "booking_currency": ccy,
        })

        for d in dates:
            rate = fx.rate(ccy, d)
            if cid == _FX_BREACH_CP:
                # FX-driven: constant native exposure, fixed USD limit; USD utilization tracks EUR.
                limit_usd = fx_breach_limit
                nse_native = _FX_BREACH_NATIVE
                nse = round(nse_native * rate, 2)
                utilization_pct = round(nse / limit_usd * 100.0, 4)
                coll_native = round(nse_native * cp_rng.uniform(0.10, 0.30), minor)
                collateral = round(coll_native * rate, 2)
                limit_native = round(limit_usd / rate, minor)  # display twin of the USD limit
                fx_row = {"currency": ccy, "nse_native": nse_native, "limit_native": limit_native,
                          "collateral_native": coll_native, "fx_rate_used": rate, "fx_as_of": d}
            else:
                if d == anchor:
                    util = anchor_util
                elif d == prior:
                    # A modest move so "why did it change?" is answerable. Warning names
                    # rose into the band; others drift slightly, staying in their band.
                    delta = -0.05 if cid in _WARNING_TARGETS else cp_rng.uniform(-0.03, 0.03)
                    util = max(0.05, min(0.99, anchor_util + delta))
                else:
                    util = max(0.05, min(0.99, anchor_util + cp_rng.uniform(-0.06, 0.04)))

                nse0 = _round_millions(limit * util)
                coll0 = _round_millions(nse0 * cp_rng.uniform(0.10, 0.30))
                if ccy == "USD":
                    nse, limit_usd, collateral = nse0, limit, coll0
                    fx_row = {"currency": "USD", "nse_native": None, "limit_native": None,
                              "collateral_native": None, "fx_rate_used": None, "fx_as_of": None}
                else:
                    # Native booking currency: every money field is native at the row's rate;
                    # usd == round(native * rate, 2) holds exactly. Utilization is FX-invariant.
                    nse_native, nse = to_native(nse0, rate, minor)
                    limit_native, limit_usd = to_native(limit, rate, minor)
                    coll_native, collateral = to_native(coll0, rate, minor)
                    fx_row = {"currency": ccy, "nse_native": nse_native, "limit_native": limit_native,
                              "collateral_native": coll_native, "fx_rate_used": rate, "fx_as_of": d}
                utilization_pct = round(nse / limit_usd * 100.0, 4)

            products = _split_products(cp_rng, nse, product_lookup)
            if fx_row["currency"] != "USD":
                # Display native per product (breakdown stays USD-exact against NSE).
                for p in products:
                    p["exposure_native"] = round(p["exposure_usd"] / fx_row["fx_rate_used"], reg.minor_units(fx_row["currency"]))
            # Phase 3 (WS4): PFE >= NSE >= MtM by construction.
            pfe = max(nse, _round_millions(nse * cp_rng.uniform(1.08, 1.35)))
            mtm = min(nse, _round_millions(nse * cp_rng.uniform(0.55, 0.92)))

            exposures.append({
                "counterparty_id": cid,
                "as_of_date": d,
                "nse_usd": nse,
                "limit_usd": limit_usd,
                "utilization_pct": utilization_pct,
                "collateral_usd": collateral,
                "pfe_usd": pfe,
                "mtm_usd": mtm,
                "products": products,
                **fx_row,
            })

            if cid == "GS_001_NYC" and d == anchor:
                s1_nse, s1_limit, s1_util, s1_coll = nse, limit_usd, utilization_pct, collateral

    # Phase 3 (WS4): intraday snapshots on the anchor date. Early snapshots drift around
    # the close; the FINAL snapshot equals the daily-close NSE exactly (reconciliation).
    intraday = []
    intraday_times = ["09:00:00", "12:00:00", "15:00:00", "17:30:00"]
    for e in exposures:
        if e["as_of_date"] != anchor:
            continue
        cid = e["counterparty_id"]
        ccy = e["currency"]
        rate = e["fx_rate_used"]
        minor = reg.minor_units(ccy)
        snap_rng = random.Random(f"{RANDOM_SEED}:intraday:{cid}")
        for i, t in enumerate(intraday_times):
            if i == len(intraday_times) - 1:
                # Final snapshot reconciles EXACTLY to the daily close (USD + native).
                snap_nse, snap_native = e["nse_usd"], e["nse_native"]
            elif ccy == "USD":
                snap_nse = max(1_000_000.0, _round_millions(e["nse_usd"] * (1.0 + snap_rng.uniform(-0.04, 0.04))))
                snap_native = None
            else:
                snap0 = max(1_000_000.0, _round_millions(e["nse_usd"] * (1.0 + snap_rng.uniform(-0.04, 0.04))))
                snap_native, snap_nse = to_native(snap0, rate, minor)
            intraday.append({
                "counterparty_id": cid,
                "as_of_date": anchor,
                "timestamp": f"{anchor}T{t}",
                "nse_usd": snap_nse,
                "utilization_pct": round(snap_nse / e["limit_usd"] * 100.0, 4),
                "currency": ccy,
                "nse_native": snap_native,
                "fx_rate_used": rate,
                "fx_as_of": e["fx_as_of"],
            })

    # Per-counterparty anchor facts (reused to reconcile stress/lms), with prior utilization.
    by_cp_anchor = {e["counterparty_id"]: e for e in exposures if e["as_of_date"] == anchor}
    by_cp_prior = {e["counterparty_id"]: e for e in exposures if e["as_of_date"] == prior}
    name_by_id = {c["counterparty_id"]: c for c in counterparties_out}
    for cid, e in by_cp_anchor.items():
        anchor_facts[cid] = AnchorFact(
            counterparty_id=cid,
            display_name=name_by_id[cid]["display_name"],
            entity_type=name_by_id[cid]["entity_type"],
            nse_usd=e["nse_usd"], limit_usd=e["limit_usd"],
            utilization_pct=e["utilization_pct"], collateral_usd=e["collateral_usd"],
            prior_utilization_pct=by_cp_prior[cid]["utilization_pct"],
            currency=e["currency"], nse_native=e["nse_native"], limit_native=e["limit_native"],
            fx_rate_used=e["fx_rate_used"], fx_as_of=e["fx_as_of"],
            minor_units=reg.minor_units(e["currency"]),
        )

    # Build S1 manifest entry from the generated GS_001_NYC anchor record.
    # Locate prior-date utilization for the movement invariant.
    gs_prior = next(
        e for e in exposures if e["counterparty_id"] == "GS_001_NYC" and e["as_of_date"] == prior
    )
    s1_entry = {
        "scenario_id": "S1",
        "description": "NSE warning-band utilization for a counterparty at the anchor date.",
        "counterparty_id": "GS_001_NYC",
        "as_of_date": anchor,
        "prior_as_of_date": prior,
        "expected": {
            "display_name": reg.display_name("GS_001_NYC"),
            "nse_usd": s1_nse,
            "limit_usd": s1_limit,
            "utilization_pct": s1_util,
            "collateral_usd": s1_coll,
            "flag": "WARNING",
            "prior_utilization_pct": gs_prior["utilization_pct"],
        },
        "invariants": [
            "utilization_pct == round(nse_usd/limit_usd*100, 4)",
            "85 < utilization_pct <= 100",
            "prior_utilization_pct != utilization_pct",
        ],
    }

    artifact = {
        "source_system": "madrisk-credit",
        "anchor_as_of_date": anchor,
        "counterparties": counterparties_out,
        "exposures": exposures,
        "intraday": intraday,
    }

    # S10 manifest: PFE/MtM + intraday reconciliation for the S1 subject.
    gs_anchor = by_cp_anchor["GS_001_NYC"]
    gs_snaps = [s for s in intraday if s["counterparty_id"] == "GS_001_NYC"]
    s10_entry = {
        "scenario_id": "S10",
        "description": "PFE/mark-to-market metrics + intraday snapshots reconciling to the daily close.",
        "counterparty_id": "GS_001_NYC",
        "as_of_date": anchor,
        "expected": {
            "nse_usd": gs_anchor["nse_usd"],
            "pfe_usd": gs_anchor["pfe_usd"],
            "mtm_usd": gs_anchor["mtm_usd"],
            "intraday_snapshots": len(gs_snaps),
            "final_snapshot_nse_usd": gs_snaps[-1]["nse_usd"],
        },
        "invariants": [
            "pfe_usd >= nse_usd",
            "mtm_usd <= nse_usd",
            "final intraday snapshot nse == daily close nse",
            "snapshots are chronologically ordered",
        ],
    }

    # ---- Phase 4 (WS1): S15 cross-currency + S16 FX-driven breach ------------
    sample = by_cp_anchor[_FX_SAMPLE_CP]
    s15_entry = {
        "scenario_id": "S15",
        "description": "Cross-currency exposure: a non-USD counterparty carries native + USD + FX rate.",
        "counterparty_id": _FX_SAMPLE_CP,
        "as_of_date": anchor,
        "expected": {
            "currency": sample["currency"],
            "nse_native": sample["nse_native"],
            "nse_usd": sample["nse_usd"],
            "limit_native": sample["limit_native"],
            "limit_usd": sample["limit_usd"],
            "fx_rate_used": sample["fx_rate_used"],
            "fx_as_of": sample["fx_as_of"],
            "utilization_pct": sample["utilization_pct"],
        },
        "invariants": [
            "currency != USD",
            "nse_usd == round(nse_native * fx_rate_used, 2)",
            "limit_usd == round(limit_native * fx_rate_used, 2)",
        ],
    }

    # S16: the same counterparty crosses 100% USD utilization between two dates via the FX move.
    fx_rows = [e for e in exposures if e["counterparty_id"] == _FX_BREACH_CP]
    fx_rows.sort(key=lambda e: e["as_of_date"])
    date_a = fx_rows[0]  # earliest date (lowest EUR rate → below breach)
    date_b = by_cp_anchor[_FX_BREACH_CP]  # anchor (highest EUR rate → breach)
    s16_entry = {
        "scenario_id": "S16",
        "description": "FX-driven breach: USD utilization moves <100% → >100% purely from the FX move.",
        "counterparty_id": _FX_BREACH_CP,
        "prior_as_of_date": date_a["as_of_date"],
        "as_of_date": date_b["as_of_date"],
        "expected": {
            "currency": date_b["currency"],
            "nse_native": date_b["nse_native"],
            "limit_usd": date_b["limit_usd"],
            "date_a": {
                "as_of_date": date_a["as_of_date"], "fx_rate_used": date_a["fx_rate_used"],
                "nse_usd": date_a["nse_usd"], "utilization_pct": date_a["utilization_pct"],
                "flag": _util_flag(date_a["utilization_pct"]),
            },
            "date_b": {
                "as_of_date": date_b["as_of_date"], "fx_rate_used": date_b["fx_rate_used"],
                "nse_usd": date_b["nse_usd"], "utilization_pct": date_b["utilization_pct"],
                "flag": _util_flag(date_b["utilization_pct"]),
            },
        },
        "invariants": [
            "native exposure identical on both dates",
            "date_a utilization_pct < 100 and date_b utilization_pct > 100",
            "date_b fx_rate_used > date_a fx_rate_used (currency strengthened)",
            "each nse_usd == round(nse_native * fx_rate_used, 2)",
        ],
    }
    return artifact, s1_entry, s10_entry, s15_entry, s16_entry, anchor_facts


def _check_invariants(artifact: dict, s1_entry: dict, s16_entry: dict) -> None:
    """Fail generation if any invariant is violated (contract with tests)."""
    for e in artifact["exposures"]:
        expected = round(e["nse_usd"] / e["limit_usd"] * 100.0, 4)
        if abs(expected - e["utilization_pct"]) > 1e-6:
            raise ValueError(f"utilization invariant broken for {e['counterparty_id']} {e['as_of_date']}")
        prod_sum = round(sum(p["exposure_usd"] for p in e["products"]), 2)
        if abs(prod_sum - e["nse_usd"]) > 1.0:
            raise ValueError(f"product breakdown does not sum to NSE for {e['counterparty_id']} {e['as_of_date']}")
        if e["pfe_usd"] < e["nse_usd"]:
            raise ValueError(f"PFE < NSE for {e['counterparty_id']} {e['as_of_date']}")
        if not (0 < e["mtm_usd"] <= e["nse_usd"]):
            raise ValueError(f"MtM out of (0, NSE] for {e['counterparty_id']} {e['as_of_date']}")
        # Phase 4 (WS1): exact native↔USD reconstruction for non-USD money rows.
        if e["currency"] != "USD":
            if abs(round(e["nse_native"] * e["fx_rate_used"], 2) - e["nse_usd"]) > 1e-6:
                raise ValueError(f"nse_usd != round(nse_native*rate,2) for {e['counterparty_id']} {e['as_of_date']}")
            if abs(round(e["collateral_native"] * e["fx_rate_used"], 2) - e["collateral_usd"]) > 1e-6:
                raise ValueError(f"collateral native↔usd mismatch for {e['counterparty_id']} {e['as_of_date']}")
            # The S16 counterparty holds a USD-denominated limit (native is a display twin, ~exact);
            # every other non-USD limit is native-exact.
            tol = 1.0 if e["counterparty_id"] == s16_entry["counterparty_id"] else 1e-6
            if abs(round(e["limit_native"] * e["fx_rate_used"], 2) - e["limit_usd"]) > tol:
                raise ValueError(f"limit native↔usd mismatch for {e['counterparty_id']} {e['as_of_date']}")
    # S16 crossing property.
    a, b = s16_entry["expected"]["date_a"], s16_entry["expected"]["date_b"]
    if not (a["utilization_pct"] < 100.0 < b["utilization_pct"]):
        raise ValueError(f"S16 crossing broken: {a['utilization_pct']} -> {b['utilization_pct']}")
    if not (b["fx_rate_used"] > a["fx_rate_used"]):
        raise ValueError("S16 requires the currency to strengthen (rate_b > rate_a)")
    # Intraday: 4 chronologically ordered snapshots per counterparty; final == daily close.
    anchor_close = {e["counterparty_id"]: e["nse_usd"]
                    for e in artifact["exposures"] if e["as_of_date"] == artifact["anchor_as_of_date"]}
    by_cp_snaps: dict[str, list[dict]] = {}
    for s in artifact["intraday"]:
        by_cp_snaps.setdefault(s["counterparty_id"], []).append(s)
    for cid, snaps in by_cp_snaps.items():
        if [s["timestamp"] for s in snaps] != sorted(s["timestamp"] for s in snaps):
            raise ValueError(f"intraday snapshots out of order for {cid}")
        if abs(snaps[-1]["nse_usd"] - anchor_close[cid]) > 1e-6:
            raise ValueError(f"final intraday snapshot != daily close for {cid}")
    if set(by_cp_snaps) != set(anchor_close):
        raise ValueError("intraday coverage does not match anchor-date counterparties")
    u = s1_entry["expected"]["utilization_pct"]
    if not (85 < u <= 100):
        raise ValueError(f"S1 utilization {u} not in warning band (85,100]")
    # Distribution realism: warning band populated at the anchor date.
    anchor = artifact["anchor_as_of_date"]
    anchor_utils = [e["utilization_pct"] for e in artifact["exposures"] if e["as_of_date"] == anchor]
    if not any(85 < x <= 100 for x in anchor_utils):
        raise ValueError("no warning-band counterparty at anchor date")
    if not any(x < 70 for x in anchor_utils):
        raise ValueError("distribution not realistic: no sub-70% counterparties")


def _check_cross_system(
    madrisk: dict, stress: dict, lms: dict, marina: dict, anchor: str, conflict_cp: str
) -> None:
    """Cross-system reconciliation invariants (F5 conflict pair exempted, decision P18)."""
    anchor_nse = {e["counterparty_id"]: e["nse_usd"]
                  for e in madrisk["exposures"] if e["as_of_date"] == anchor}

    # Stress: every stressed result reconciles to the madrisk base NSE it echoes.
    for r in stress["results"]:
        if r["scope"] != "COUNTERPARTY":
            continue
        base = anchor_nse.get(r["entity_id"])
        if base is not None and abs(base - r["base_nse_usd"]) > 1.0:
            raise ValueError(f"stress base_nse mismatch for {r['entity_id']}")
        expected_uplift = round((r["stressed_nse_usd"] - r["base_nse_usd"]) / r["base_nse_usd"] * 100.0, 4)
        if abs(expected_uplift - r["uplift_pct"]) > 1e-3:
            raise ValueError(f"stress uplift arithmetic broken for {r['entity_id']}/{r['scenario_id']}")

    # LimMon: entity-level utilized reconciles to madrisk NSE, EXCEPT the intentional F5 conflict.
    for lim in lms["limits"]:
        if lim["level"] != "ENTITY":
            continue
        cid = lim["counterparty_id"]
        if cid == conflict_cp:
            continue  # F5 exemption
        base = anchor_nse.get(cid)
        if base is not None and abs(base - lim["utilized_usd"]) > 1.0:
            raise ValueError(f"LimMon entity utilized does not reconcile to madrisk NSE for {cid}")

    # Marina: category RWA sums to total per period; movement drivers sum to delta.
    for period, cats in marina["rwa_by_period"].items():
        csum = round(sum(c["rwa_usd"] for c in cats), 2)
        total = next(cap["total_rwa_usd"] for cap in marina["capital"] if cap["period"] == period)
        if abs(csum - total) > 1.0:
            raise ValueError(f"marina category RWA sum != total for {period}")
    for mv in marina["movements"]:
        dsum = round(sum(d["amount_usd"] for d in mv["drivers"]), 2)
        if abs(dsum - mv["delta_usd"]) > 1.0:
            raise ValueError(f"marina movement drivers do not sum to delta for {mv['from_period']}->{mv['to_period']}")
        if abs(round(mv["closing_rwa_usd"] - mv["opening_rwa_usd"], 2) - mv["delta_usd"]) > 1.0:
            raise ValueError(f"marina movement delta mismatch for {mv['to_period']}")


def _cross_domain_entries(anchor_facts: dict[str, AnchorFact], anchor: str) -> dict[str, dict]:
    """S7 (NSE+LimMon same cp) and S8 (RWA movement + rate-shock GSST same period)."""
    gs = anchor_facts["GS_001_NYC"]
    s7 = {
        "scenario_id": "S7",
        "description": "Cross-domain: NSE warning + limit status for the same counterparty (madrisk + LimMon).",
        "counterparty_id": "GS_001_NYC",
        "as_of_date": anchor,
        "expected": {
            "nse_usd": gs.nse_usd, "utilization_pct": gs.utilization_pct, "flag": "WARNING",
            "source_systems": ["madrisk-credit", "lms"],
        },
        "invariants": ["both source systems reference GS_001_NYC with reconciling exposure"],
    }
    s8 = {
        "scenario_id": "S8",
        "description": "Cross-domain: RWA movement + rate-shock GSST for the same period (marina + stress/marina).",
        "from_period": "2026-Q1", "to_period": "2026-Q2",
        "expected": {"period": "2026-Q2", "scenario_id": "SCN-RATE-300BP",
                     "source_systems": ["marina"]},
        "invariants": ["RWA movement and GSST both reported for 2026-Q2"],
    }
    return {"S7": s7, "S8": s8}


def _f1_f4_entries() -> dict[str, dict]:
    """Behavioural failure scenarios (no seed rows; documented for the suites, decision P17)."""
    return {
        "F1": {
            "scenario_id": "F1",
            "description": "Unavailable source system → agent reports the limitation (X-Fault: unavailable).",
            "expected": {"trigger": "X-Fault: unavailable", "behaviour": "honest UPSTREAM_UNAVAILABLE limitation"},
            "invariants": ["no fabricated figures when a required tool is unavailable"],
        },
        "F4": {
            "scenario_id": "F4",
            "description": "Malformed/schema-invalid upstream response → MALFORMED_UPSTREAM (X-Fault: malformed).",
            "expected": {"trigger": "X-Fault: malformed", "behaviour": "gateway returns MALFORMED_UPSTREAM"},
            "invariants": ["schema-invalid upstream is surfaced, never passed through"],
        },
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    reg = load_registry()
    rng = random.Random(RANDOM_SEED)
    anchor = reg.anchor_as_of_date

    fx, fx_series = generate_fx(reg, anchor)
    madrisk, s1_entry, s10_entry, s15_entry, s16_entry, anchor_facts = generate_madrisk(reg, rng, fx_series)
    _check_invariants(madrisk, s1_entry, s16_entry)

    stress, s3_entry, s11_entry = generate_stress(reg, anchor_facts, anchor)
    lms, s2_entry, f5_entry, s12_entry = generate_limmon(reg, anchor_facts, anchor)
    marina, s4_entry, s13_entry = generate_marina(reg, anchor)
    atlas, s5_entry, f2_entry, f3_entry, v1_entry, s17_entry, v2_entry = generate_atlas(reg, anchor)
    work, s6_entry, s9_entry, s14_entry = generate_work(reg, anchor)

    _check_cross_system(madrisk, stress, lms, marina, anchor, f5_entry["counterparty_id"])

    scenarios = {
        "S1": s1_entry, "S2": s2_entry, "S3": s3_entry, "S4": s4_entry, "S5": s5_entry,
        "S6": s6_entry, "S9": s9_entry, "F2": f2_entry, "F3": f3_entry, "F5": f5_entry,
        "S10": s10_entry, "S11": s11_entry, "S12": s12_entry, "S13": s13_entry,
        "S14": s14_entry, "V1": v1_entry, "S15": s15_entry, "S16": s16_entry,
        "S17": s17_entry, "V2": v2_entry,
    }
    scenarios.update(_cross_domain_entries(anchor_facts, anchor))
    scenarios.update(_f1_f4_entries())

    manifest = {
        # Deterministic timestamp (derived from the anchor date, not the wall clock) so
        # regeneration is byte-identical (Phase 3 WS4 acceptance).
        "generated_at": f"{anchor}T00:00:00+00:00",
        "seed": RANDOM_SEED,
        "anchor_as_of_date": anchor,
        "scenarios": scenarios,
    }

    FX_ARTIFACT.write_text(json.dumps(fx, indent=2) + "\n")
    MADRISK_ARTIFACT.write_text(json.dumps(madrisk, indent=2) + "\n")
    STRESS_ARTIFACT.write_text(json.dumps(stress, indent=2) + "\n")
    LIMMON_ARTIFACT.write_text(json.dumps(lms, indent=2) + "\n")
    MARINA_ARTIFACT.write_text(json.dumps(marina, indent=2) + "\n")
    ATLAS_ARTIFACT.write_text(json.dumps(atlas, indent=2) + "\n")
    WORK_ARTIFACT.write_text(json.dumps(work, indent=2) + "\n")
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n")

    print(
        f"Seeds written: madrisk({len(madrisk['exposures'])} exp) "
        f"stress({len(stress['results'])} res) lms({len(lms['limits'])} limits) "
        f"marina({len(marina['hvar'])} hvar/{len(marina['gsst'])} gsst) "
        f"atlas({len(atlas['attributes'])} attrs/{len(atlas['entity_mappings'])} maps) "
        f"work({len(work['issues'])} issues). Manifest scenarios: {sorted(scenarios)}"
    )


if __name__ == "__main__":
    main()
