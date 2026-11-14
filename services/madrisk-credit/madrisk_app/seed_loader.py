"""Seed loader: ingest data/seeds/_out/madrisk_credit.json into the private SQLite DB.

Run: ``python -m madrisk_app.seed_loader`` from the service dir (or via `make seeds`).
Reads only the seed artifact file — never another service's database.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from . import settings

_SCHEMA = """
CREATE TABLE counterparties (
    counterparty_id TEXT PRIMARY KEY,
    display_name    TEXT NOT NULL,
    entity_type     TEXT NOT NULL
);
CREATE TABLE exposures (
    counterparty_id  TEXT NOT NULL,
    as_of_date       TEXT NOT NULL,
    nse_usd          REAL NOT NULL,
    limit_usd        REAL NOT NULL,
    utilization_pct  REAL NOT NULL,
    collateral_usd   REAL NOT NULL,
    pfe_usd          REAL NOT NULL,
    mtm_usd          REAL NOT NULL,
    currency         TEXT NOT NULL DEFAULT 'USD',
    nse_native       REAL,
    limit_native     REAL,
    collateral_native REAL,
    fx_rate_used     REAL,
    fx_as_of         TEXT,
    PRIMARY KEY (counterparty_id, as_of_date)
);
CREATE TABLE exposure_products (
    counterparty_id  TEXT NOT NULL,
    as_of_date       TEXT NOT NULL,
    product_id       TEXT NOT NULL,
    product_name     TEXT NOT NULL,
    exposure_usd     REAL NOT NULL,
    exposure_native  REAL
);
CREATE TABLE intraday_snapshots (
    counterparty_id  TEXT NOT NULL,
    as_of_date       TEXT NOT NULL,
    timestamp        TEXT NOT NULL,
    nse_usd          REAL NOT NULL,
    utilization_pct  REAL NOT NULL,
    currency         TEXT NOT NULL DEFAULT 'USD',
    nse_native       REAL,
    fx_rate_used     REAL,
    fx_as_of         TEXT,
    PRIMARY KEY (counterparty_id, timestamp)
);
CREATE INDEX idx_exposures_cp ON exposures(counterparty_id);
CREATE INDEX idx_products_cp_date ON exposure_products(counterparty_id, as_of_date);
CREATE INDEX idx_intraday_cp_date ON intraday_snapshots(counterparty_id, as_of_date);
"""


def load(db_path: Path | None = None, artifact_path: Path | None = None) -> int:
    db_path = db_path or settings.db_path()
    artifact_path = artifact_path or settings.seed_artifact()
    if not artifact_path.exists():
        raise FileNotFoundError(
            f"seed artifact not found at {artifact_path}. Run `python -m data.seeds.generate` first."
        )
    artifact = json.loads(artifact_path.read_text())

    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(_SCHEMA)
        conn.executemany(
            "INSERT INTO counterparties VALUES (?, ?, ?)",
            [(c["counterparty_id"], c["display_name"], c["entity_type"]) for c in artifact["counterparties"]],
        )
        exp_rows = []
        prod_rows = []
        for e in artifact["exposures"]:
            exp_rows.append(
                (e["counterparty_id"], e["as_of_date"], e["nse_usd"], e["limit_usd"],
                 e["utilization_pct"], e["collateral_usd"], e["pfe_usd"], e["mtm_usd"],
                 e.get("currency", "USD"), e.get("nse_native"), e.get("limit_native"),
                 e.get("collateral_native"), e.get("fx_rate_used"), e.get("fx_as_of"))
            )
            for p in e["products"]:
                prod_rows.append(
                    (e["counterparty_id"], e["as_of_date"], p["product_id"], p["product_name"],
                     p["exposure_usd"], p.get("exposure_native"))
                )
        conn.executemany("INSERT INTO exposures VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", exp_rows)
        conn.executemany("INSERT INTO exposure_products VALUES (?, ?, ?, ?, ?, ?)", prod_rows)
        conn.executemany(
            "INSERT INTO intraday_snapshots VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(s["counterparty_id"], s["as_of_date"], s["timestamp"], s["nse_usd"], s["utilization_pct"],
              s.get("currency", "USD"), s.get("nse_native"), s.get("fx_rate_used"), s.get("fx_as_of"))
             for s in artifact.get("intraday", [])],
        )
        conn.commit()
        return len(exp_rows)
    finally:
        conn.close()


def main() -> None:
    n = load()
    print(f"Loaded {n} exposure rows into {settings.db_path()}")


if __name__ == "__main__":
    main()
