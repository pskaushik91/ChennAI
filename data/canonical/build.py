"""Deterministically build the canonical registry JSON.

Run with ``python -m data.canonical.build`` to (re)generate ``registry.json``.
All entities are fictional demo material (decision D10): real business names appear
ONLY as aliases of fictional demo entities, and no figures are tied to these IDs.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from chennai_platform.shared import ANCHOR_AS_OF_DATE, SNAPSHOT_DATES
from chennai_platform.shared.settings import load_settings

REGISTRY_PATH = Path(__file__).resolve().parent / "registry.json"

# Sourced from platform so the agents' prompts and the seeds cannot drift apart (P41).
ANCHOR_AS_OF = ANCHOR_AS_OF_DATE
SNAPSHOT_AS_OF_DATES = list(SNAPSHOT_DATES)
DAILY_HISTORY_DAYS = 90  # top of the 60-90 day spec band (Phase 3: deeper series)
QUARTERS = ["2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2"]
COUNTERPARTY_TOTAL = 36  # Phase 3: larger universe, within the 25-40 spec band

# ---- Named counterparties (business names appear only as aliases; D10) ------
# Each: id, display_name (clearly fictional demo), entity_type, aliases, domicile.
_NAMED = [
    ("GS_001_NYC", "Golden State Securities (demo)", "BANK", ["Goldman", "Goldman Sachs", "GS"], "US"),
    ("DB_002_FRA", "Danube Bank AG (demo)", "BANK", ["Deutsche", "Deutsche Bank", "DB"], "DE"),
    ("BARC_003_LON", "Barrow Capital (demo)", "BANK", ["Barclays", "Barrow"], "GB"),
    ("JPM_004_NYC", "Jamesport Mercantile (demo)", "BANK", ["JP Morgan", "JPMorgan", "JPM"], "US"),
    ("MS_005_NYC", "Marlow & Stone (demo)", "BANK", ["Morgan Stanley", "Marlow"], "US"),
    ("HSBC_006_HKG", "Harbour & Straits Banking Corp (demo)", "BANK", ["HSBC", "Harbour"], "HK"),
    ("CS_007_ZRH", "Crestline Suisse (demo)", "BANK", ["Credit Suisse", "Crestline"], "CH"),
    ("BNP_008_PAR", "Banque Nord Paris (demo)", "BANK", ["BNP", "BNP Paribas"], "FR"),
    ("CITI_009_NYC", "Citadel Trust Group (demo)", "BANK", ["Citi", "Citigroup"], "US"),
    ("UBS_010_ZRH", "Union Basel Securities (demo)", "BANK", ["UBS", "Union Basel"], "CH"),
    # Ambiguous alias "Meridian": deliberately shared by two entities (failure F2).
    ("MGM_011_LON", "Meridian Global Markets (demo)", "FUND", ["Meridian", "Meridian Global", "MGM"], "GB"),
    ("MRF_012_SGP", "Meridian Reserve Funds (demo)", "FUND", ["Meridian", "Meridian Reserve", "MRF"], "SG"),
    ("BLK_013_NYC", "Blackfield Asset Mgmt (demo)", "FUND", ["Blackfield", "BLK"], "US"),
    ("PIM_014_LAX", "Pacific Income Managers (demo)", "FUND", ["Pacific Income", "PIM"], "US"),
    ("SOV_015_JPN", "Sovereign of Nihonbashi (demo)", "SOVEREIGN", ["Nihonbashi", "Japan Sov (demo)"], "JP"),
    ("SOV_016_DEU", "Federal Treasury of Rhineland (demo)", "SOVEREIGN", ["Rhineland", "Germany Sov (demo)"], "DE"),
    ("COR_017_NYC", "Northwind Manufacturing (demo)", "CORPORATE", ["Northwind"], "US"),
    ("COR_018_LON", "Thames Energy PLC (demo)", "CORPORATE", ["Thames Energy"], "GB"),
]

_ENTITY_TYPES_FOR_PAD = ["CORPORATE", "FUND", "BANK", "SOVEREIGN"]
_LOCS = ["NYC", "LON", "FRA", "SGP", "HKG", "TOK", "SYD", "TOR"]
_PAD_PREFIXES = ["ACME", "ORION", "VERTEX", "SUMMIT", "ATLAS", "NOVA", "PIONEER",
                 "KESTREL", "HALCYON", "MERIDN", "CALYPSO", "ZEPHYR"]

# ---- Phase 4 (WS1): currency reference set (P35) ---------------------------
# USD is the base + reporting/threshold currency; the four quote currencies vary by region.
# INR was considered but dropped — no seeded entity is domiciled in India, so it would carry no
# booking data (a P35 decision); the set is intentionally the smallest that covers every location.
CURRENCIES = [
    {"code": "USD", "display_name": "US Dollar", "minor_units": 2, "is_base": True},
    {"code": "EUR", "display_name": "Euro", "minor_units": 2, "is_base": False},
    {"code": "GBP", "display_name": "Pound Sterling", "minor_units": 2, "is_base": False},
    {"code": "JPY", "display_name": "Japanese Yen", "minor_units": 0, "is_base": False},
    {"code": "SGD", "display_name": "Singapore Dollar", "minor_units": 2, "is_base": False},
]

# Booking currency is derived deterministically from the counterparty's location code (the
# trailing segment of its ID), keeping a clear USD majority so Phase-1–3 figures stay primary.
_CCY_BY_LOC = {
    "NYC": "USD", "LAX": "USD", "HKG": "USD", "SYD": "USD", "TOR": "USD", "ZRH": "USD",
    "FRA": "EUR", "PAR": "EUR", "DEU": "EUR",
    "LON": "GBP",
    "JPN": "JPY", "TOK": "JPY",
    "SGP": "SGD",
}


def booking_currency_for(counterparty_id: str) -> str:
    """Deterministic booking currency from the counterparty's location suffix (default USD)."""
    loc = counterparty_id.split("_")[-1]
    return _CCY_BY_LOC.get(loc, "USD")


def _pad_counterparties(target_total: int) -> list[dict]:
    out: list[dict] = []
    seq = 19
    i = 0
    while len(_NAMED) + len(out) < target_total:
        prefix = _PAD_PREFIXES[i % len(_PAD_PREFIXES)]
        loc = _LOCS[i % len(_LOCS)]
        etype = _ENTITY_TYPES_FOR_PAD[i % len(_ENTITY_TYPES_FOR_PAD)]
        cid = f"{prefix}_{seq:03d}_{loc}"
        name = f"{prefix.title()} {['Holdings','Partners','Capital','Group'][i % 4]} (demo)"
        out.append({
            "counterparty_id": cid,
            "display_name": name,
            "entity_type": etype,
            "aliases": [prefix.title()],
            "domicile": loc[:2],
        })
        seq += 1
        i += 1
    return out


def _legal_entities(cid: str, display_name: str, n: int) -> list[dict]:
    suffixes = ["Intl", "Securities", "AG", "Ltd", "LLC"]
    return [
        {
            "legal_entity_id": f"{cid}-LE{k + 1}",
            "display_name": f"{display_name.replace(' (demo)', '')} {suffixes[k]} (demo)",
            "counterparty_id": cid,
        }
        for k in range(n)
    ]


def build_registry() -> dict:
    counterparties: list[dict] = []
    named = [
        {
            "counterparty_id": cid,
            "display_name": name,
            "entity_type": etype,
            "aliases": aliases,
            "domicile": dom,
        }
        for (cid, name, etype, aliases, dom) in _NAMED
    ]
    counterparties.extend(named)
    counterparties.extend(_pad_counterparties(COUNTERPARTY_TOTAL))

    # Deterministic legal-entity counts (2-5) per counterparty.
    for idx, cp in enumerate(counterparties):
        n = 2 + (idx % 4)  # 2..5
        cp["legal_entities"] = _legal_entities(cp["counterparty_id"], cp["display_name"], n)
        # Phase 4 (WS1): deterministic booking currency from the location code.
        cp["booking_currency"] = booking_currency_for(cp["counterparty_id"])

    products = [
        {"product_id": "PRD-FXD", "product_name": "FX Derivatives"},
        {"product_id": "PRD-IRD", "product_name": "Interest Rate Derivatives"},
        {"product_id": "PRD-CDS", "product_name": "Credit Default Swaps"},
        {"product_id": "PRD-BND", "product_name": "Bonds / Fixed Income"},
        {"product_id": "PRD-LON", "product_name": "Loans"},
        {"product_id": "PRD-REPO", "product_name": "Repo / SFT"},
        {"product_id": "PRD-EQD", "product_name": "Equity Derivatives"},
        {"product_id": "PRD-COMM", "product_name": "Commodities"},
        {"product_id": "PRD-FXSPOT", "product_name": "FX Spot & Forwards"},
        {"product_id": "PRD-STRUCT", "product_name": "Structured Products"},
    ]

    business_lines = [
        {"business_line_id": "BL-GFI", "name": "Global Fixed Income"},
        {"business_line_id": "BL-CORP", "name": "Corporate Banking"},
        {"business_line_id": "BL-MKTS", "name": "Global Markets"},
        {"business_line_id": "BL-FX", "name": "FX & Rates"},
        {"business_line_id": "BL-EQ", "name": "Equities"},
        {"business_line_id": "BL-CMDTY", "name": "Commodities"},
        {"business_line_id": "BL-FIN", "name": "Financing / SFT"},
    ]

    # Phase 3 (WS4): trading desks — the RWA grain below business line (marina desk-level RWA).
    desks = [
        {"desk_id": f"DSK-{bl['business_line_id'].removeprefix('BL-')}-{suffix}",
         "name": f"{bl['name']} — {label}", "business_line_id": bl["business_line_id"]}
        for bl in business_lines
        for suffix, label in (("FLOW", "Flow Desk"), ("STRUCT", "Structured Desk"))
    ]

    portfolios = [
        {"portfolio_id": f"PF-{i:02d}", "name": name, "business_line_id": bl}
        for i, (name, bl) in enumerate(
            [
                ("FI Trading Book", "BL-GFI"),
                ("Rates Flow", "BL-FX"),
                ("Credit Trading", "BL-GFI"),
                ("FX Trading Book", "BL-FX"),
                ("Equity Derivatives Book", "BL-EQ"),
                ("Commodities Book", "BL-CMDTY"),
                ("Corporate Loan Book", "BL-CORP"),
                ("Financing Book", "BL-FIN"),
                ("Structured Credit", "BL-GFI"),
                ("Cross-Asset Macro", "BL-MKTS"),
            ],
            start=1,
        )
    ]

    scenarios = [
        {"scenario_id": "SCN-2008-REPLAY", "name": "2008 Crisis Replay", "kind": "HISTORICAL",
         "vintage": "2026-Q2", "assumptions": "Historical replay of 2008 GFC shocks."},
        {"scenario_id": "SCN-RATE-300BP", "name": "Rate Shock +300bps", "kind": "RATE_SHOCK",
         "vintage": "2026-Q2", "assumptions": "Parallel +300bps rate shock."},
        {"scenario_id": "SCN-RATE-200BP", "name": "Rate Shock +200bps", "kind": "RATE_SHOCK",
         "vintage": "2026-Q2", "assumptions": "Parallel +200bps rate shock."},
        {"scenario_id": "SCN-EQ-30", "name": "Equity -30%", "kind": "EQUITY_SHOCK",
         "vintage": "2026-Q1", "assumptions": "Broad equity market -30%."},
        {"scenario_id": "SCN-FX-15", "name": "USD +15%", "kind": "FX_SHOCK",
         "vintage": "2026-Q1", "assumptions": "USD appreciates 15% vs G10."},
        {"scenario_id": "SCN-EM-STRESS", "name": "EM Sell-off", "kind": "HISTORICAL",
         "vintage": "2025-Q4", "assumptions": "Emerging-market credit sell-off replay."},
        {"scenario_id": "SCN-COVID-REPLAY", "name": "2020 Liquidity Shock Replay", "kind": "HISTORICAL",
         "vintage": "2025-Q4", "assumptions": "March 2020 liquidity shock replay."},
        {"scenario_id": "SCN-CREDIT-WIDEN", "name": "Credit Spread +150bps", "kind": "CREDIT_SHOCK",
         "vintage": "2026-Q2", "assumptions": "Credit spreads widen 150bps."},
    ]

    # Calendar: daily history + quarterly periods + the month-end reporting snapshots (P41).
    anchor = date.fromisoformat(ANCHOR_AS_OF)
    daily = [
        (anchor - timedelta(days=d)).isoformat()
        for d in range(DAILY_HISTORY_DAYS)
    ]
    daily.sort()
    missing = [d for d in SNAPSHOT_AS_OF_DATES if d not in set(daily)]
    if missing:
        raise ValueError(f"snapshot dates outside the daily calendar: {missing}")

    # Ports come from config/services.toml, their one definition (P66); display names stay here.
    settings = load_settings()
    source_systems = [
        {"source_system_id": sid, "display_name": name,
         "port": settings.by_source_system(sid).port}
        for sid, name in (
            ("madrisk-credit", "MadRisk Credit"),
            ("stress-analyzer", "Stress Analyzer"),
            ("lms", "LimMon"),
            ("marina", "Marina Data"),
            ("atlas-lineage", "Atlas / Lineage"),
            ("work-management", "JIRA / Confluence (Quill)"),
        )
    ]

    releases = [
        {"release_id": "REL-2026.05", "name": "ChennAI 2026.05"},
        {"release_id": "REL-2026.06", "name": "ChennAI 2026.06"},
    ]

    return {
        "anchor_as_of_date": ANCHOR_AS_OF,
        "daily_history_days": DAILY_HISTORY_DAYS,
        "calendar": {
            "daily_dates": daily,
            "quarters": QUARTERS,
            "anchor": ANCHOR_AS_OF,
            "snapshot_dates": SNAPSHOT_AS_OF_DATES,
        },
        "counterparties": counterparties,
        "currencies": CURRENCIES,
        "products": products,
        "business_lines": business_lines,
        "desks": desks,
        "portfolios": portfolios,
        "scenarios": scenarios,
        "source_systems": source_systems,
        "ticket_prefix": "CHEN",
        "releases": releases,
    }


def main() -> None:
    registry = build_registry()
    REGISTRY_PATH.write_text(json.dumps(registry, indent=2, sort_keys=False) + "\n")
    print(f"Wrote {REGISTRY_PATH} with {len(registry['counterparties'])} counterparties.")


if __name__ == "__main__":
    main()
