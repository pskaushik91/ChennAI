"""Seed loader: ingest marina.json into the private SQLite DB."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from . import settings

_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE rwa_categories (
    period TEXT NOT NULL, category TEXT NOT NULL, rwa_usd REAL NOT NULL,
    approach TEXT NOT NULL, pct_of_total REAL NOT NULL
);
CREATE TABLE movements (
    to_period TEXT PRIMARY KEY, from_period TEXT NOT NULL,
    opening_rwa_usd REAL NOT NULL, closing_rwa_usd REAL NOT NULL, delta_usd REAL NOT NULL,
    largest_mover_business_line_id TEXT, drivers_json TEXT NOT NULL
);
CREATE TABLE capital (
    period TEXT PRIMARY KEY, cet1_ratio_pct REAL, tier1_ratio_pct REAL,
    total_capital_ratio_pct REAL, regulatory_min_cet1_pct REAL, total_rwa_usd REAL
);
CREATE TABLE hvar (
    portfolio_id TEXT, portfolio_name TEXT, confidence INTEGER, horizon TEXT,
    hvar_usd REAL, prior_period TEXT, prior_hvar_usd REAL, change_pct REAL, period TEXT
);
CREATE TABLE gsst (
    scenario_id TEXT, scenario_name TEXT, portfolio_id TEXT, portfolio_name TEXT,
    stressed_pnl_usd REAL, historical_peak_usd REAL, historical_peak_label TEXT, period TEXT
);
CREATE TABLE rwa_desks (
    period TEXT NOT NULL, business_line_id TEXT NOT NULL, business_line_name TEXT NOT NULL,
    desk_id TEXT NOT NULL, desk_name TEXT NOT NULL, rwa_usd REAL NOT NULL
);
CREATE INDEX idx_rwa_desks ON rwa_desks(period, business_line_id);
CREATE TABLE fx_rates (
    quote_currency TEXT NOT NULL, base_currency TEXT NOT NULL, rate REAL NOT NULL,
    as_of_date TEXT NOT NULL, PRIMARY KEY (quote_currency, as_of_date)
);
CREATE INDEX idx_fx_ccy_date ON fx_rates(quote_currency, as_of_date);
"""


def load(db_path: Path | None = None, artifact_path: Path | None = None,
         fx_artifact_path: Path | None = None) -> int:
    db_path = Path(db_path or settings.db_path())
    artifact_path = artifact_path or settings.seed_artifact()
    fx_artifact_path = fx_artifact_path or settings.fx_seed_artifact()
    if not artifact_path.exists():
        raise FileNotFoundError(f"seed artifact not found at {artifact_path}. Run seeds first.")
    art = json.loads(artifact_path.read_text())
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(_SCHEMA)
        conn.execute("INSERT INTO meta VALUES ('framework', ?)", (art["framework"],))
        conn.execute("INSERT INTO meta VALUES ('anchor', ?)", (art["anchor_as_of_date"],))
        for period, cats in art["rwa_by_period"].items():
            conn.executemany(
                "INSERT INTO rwa_categories VALUES (?, ?, ?, ?, ?)",
                [(period, c["category"], c["rwa_usd"], c["approach"], c["pct_of_total"]) for c in cats],
            )
        conn.executemany(
            "INSERT INTO movements VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(m["to_period"], m["from_period"], m["opening_rwa_usd"], m["closing_rwa_usd"],
              m["delta_usd"], m["largest_mover_business_line_id"], json.dumps(m["drivers"]))
             for m in art["movements"]],
        )
        conn.executemany(
            "INSERT INTO capital VALUES (?, ?, ?, ?, ?, ?)",
            [(c["period"], c["cet1_ratio_pct"], c["tier1_ratio_pct"], c["total_capital_ratio_pct"],
              c["regulatory_min_cet1_pct"], c["total_rwa_usd"]) for c in art["capital"]],
        )
        conn.executemany(
            "INSERT INTO hvar VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(h["portfolio_id"], h["portfolio_name"], h["confidence"], h["horizon"], h["hvar_usd"],
              h["prior_period"], h["prior_hvar_usd"], h["change_pct"], h["period"]) for h in art["hvar"]],
        )
        conn.executemany(
            "INSERT INTO gsst VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [(g["scenario_id"], g["scenario_name"], g["portfolio_id"], g["portfolio_name"],
              g["stressed_pnl_usd"], g["historical_peak_usd"], g["historical_peak_label"], g["period"])
             for g in art["gsst"]],
        )
        conn.executemany(
            "INSERT INTO rwa_desks VALUES (?, ?, ?, ?, ?, ?)",
            [(d["period"], d["business_line_id"], d["business_line_name"], d["desk_id"],
              d["desk_name"], d["rwa_usd"]) for d in art.get("rwa_by_desk", [])],
        )
        # Phase 4 (WS1): FX mid-rate series (separate artifact).
        if fx_artifact_path.exists():
            fx_art = json.loads(fx_artifact_path.read_text())
            conn.executemany(
                "INSERT INTO fx_rates VALUES (?, ?, ?, ?)",
                [(r["quote_currency"], r["base_currency"], r["rate"], r["as_of_date"])
                 for r in fx_art.get("rates", [])],
            )
        conn.commit()
        return len(art["capital"])
    finally:
        conn.close()


def main() -> None:
    print(f"Loaded {load()} capital periods into {settings.db_path()}")


if __name__ == "__main__":
    main()
