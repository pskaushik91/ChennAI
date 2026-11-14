"""Seed loader: ingest lms.json into the private SQLite DB."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from . import settings

_SCHEMA = """
CREATE TABLE limits (
    -- Keyed by (limit_id, as_of_date): the same limit is stored once per reporting
    -- snapshot so utilization and breach status can be compared over time (P41).
    limit_id            TEXT NOT NULL,
    level               TEXT NOT NULL,
    parent_id           TEXT,
    counterparty_id     TEXT NOT NULL,
    display_name        TEXT NOT NULL,
    legal_entity_id     TEXT,
    product_id          TEXT,
    label               TEXT NOT NULL,
    limit_usd           REAL NOT NULL,
    utilized_usd        REAL NOT NULL,
    utilization_pct     REAL NOT NULL,
    limit_type          TEXT NOT NULL,
    breach_status       TEXT NOT NULL,
    expiry_date         TEXT NOT NULL,
    approving_authority TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'ACTIVE',
    currency            TEXT NOT NULL DEFAULT 'USD',
    limit_native        REAL,
    utilized_native     REAL,
    fx_rate_used        REAL,
    fx_as_of            TEXT,
    as_of_date          TEXT NOT NULL,
    PRIMARY KEY (limit_id, as_of_date)
);
CREATE TABLE limit_changes (
    change_id       TEXT PRIMARY KEY,
    limit_id        TEXT NOT NULL,
    counterparty_id TEXT NOT NULL,
    changed_at      TEXT NOT NULL,
    changed_by      TEXT NOT NULL,
    field           TEXT NOT NULL,
    prior_value     REAL NOT NULL,
    new_value       REAL NOT NULL,
    reason          TEXT NOT NULL
);
CREATE INDEX idx_limits_cp ON limits(counterparty_id, as_of_date);
CREATE INDEX idx_limits_breach ON limits(as_of_date, breach_status);
CREATE INDEX idx_changes_cp ON limit_changes(counterparty_id, changed_at);
"""


def load(db_path: Path | None = None, artifact_path: Path | None = None) -> int:
    db_path = db_path or settings.db_path()
    artifact_path = artifact_path or settings.seed_artifact()
    if not artifact_path.exists():
        raise FileNotFoundError(f"seed artifact not found at {artifact_path}. Run seeds first.")
    art = json.loads(artifact_path.read_text())
    anchor = art["anchor_as_of_date"]
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(_SCHEMA)
        conn.executemany(
            "INSERT INTO limits VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(x["limit_id"], x["level"], x["parent_id"], x["counterparty_id"], x["display_name"],
              x["legal_entity_id"], x["product_id"], x["label"], x["limit_usd"], x["utilized_usd"],
              x["utilization_pct"], x["limit_type"], x["breach_status"], x["expiry_date"],
              x["approving_authority"], x.get("status", "ACTIVE"), x.get("currency", "USD"),
              x.get("limit_native"), x.get("utilized_native"), x.get("fx_rate_used"), x.get("fx_as_of"),
              x.get("as_of_date", anchor)) for x in art["limits"]],
        )
        conn.executemany(
            "INSERT INTO limit_changes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(c["change_id"], c["limit_id"], c["counterparty_id"], c["changed_at"], c["changed_by"],
              c["field"], c["prior_value"], c["new_value"], c["reason"])
             for c in art.get("limit_changes", [])],
        )
        conn.commit()
        return len(art["limits"])
    finally:
        conn.close()


def main() -> None:
    print(f"Loaded {load()} limit records into {settings.db_path()}")


if __name__ == "__main__":
    main()
