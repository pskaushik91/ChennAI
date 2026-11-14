"""Seed loader: ingest stress_analyzer.json into the private SQLite DB."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from . import settings

_SCHEMA = """
CREATE TABLE scenarios (
    scenario_id TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL,
    vintage     TEXT NOT NULL,
    assumptions TEXT NOT NULL,
    parameters  TEXT NOT NULL DEFAULT '{}'  -- JSON: shock params + authoring metadata (WS4)
);
CREATE TABLE stress_results (
    scenario_id      TEXT NOT NULL,
    as_of_date       TEXT NOT NULL,
    scope            TEXT NOT NULL,
    entity_id        TEXT NOT NULL,
    entity_name      TEXT NOT NULL,
    base_nse_usd     REAL NOT NULL,
    stressed_nse_usd REAL NOT NULL,
    uplift_pct       REAL NOT NULL,
    pnl_usd          REAL NOT NULL
);
CREATE INDEX idx_results ON stress_results(scenario_id, as_of_date, entity_id);
"""


def load(db_path: Path | None = None, artifact_path: Path | None = None) -> int:
    db_path = db_path or settings.db_path()
    artifact_path = artifact_path or settings.seed_artifact()
    if not artifact_path.exists():
        raise FileNotFoundError(f"seed artifact not found at {artifact_path}. Run seeds first.")
    art = json.loads(artifact_path.read_text())
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(_SCHEMA)
        conn.executemany(
            "INSERT INTO scenarios VALUES (?, ?, ?, ?, ?, ?)",
            [(s["scenario_id"], s["name"], s["kind"], s["vintage"], s["assumptions"],
              json.dumps(s.get("parameters", {})))
             for s in art["scenarios"]],
        )
        conn.executemany(
            "INSERT INTO stress_results VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(r["scenario_id"], r["as_of_date"], r["scope"], r["entity_id"], r["entity_name"],
              r["base_nse_usd"], r["stressed_nse_usd"], r["uplift_pct"], r["pnl_usd"])
             for r in art["results"]],
        )
        conn.commit()
        return len(art["results"])
    finally:
        conn.close()


def main() -> None:
    n = load()
    print(f"Loaded {n} stress results into {settings.db_path()}")


if __name__ == "__main__":
    main()
