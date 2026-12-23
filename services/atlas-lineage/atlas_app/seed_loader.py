"""Seed loader: ingest atlas_lineage.json into the private SQLite DB."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from . import settings

_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE domains (domain_id TEXT PRIMARY KEY, name TEXT, type TEXT, owning_system TEXT);
CREATE TABLE attributes (
    attribute_id TEXT PRIMARY KEY, name TEXT, physical_name TEXT, type TEXT, definition TEXT,
    domain_id TEXT, owner TEXT, data_quality TEXT, completeness_pct REAL, timeliness TEXT,
    aliases TEXT NOT NULL
);
CREATE TABLE entity_mappings (alias TEXT, counterparty_id TEXT, display_name TEXT);
CREATE TABLE lineage_edges (
    attribute_id TEXT, seq INTEGER, from_node TEXT, to_node TEXT, relationship TEXT, transformation TEXT
);
CREATE TABLE graph_nodes (
    node_id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, aliases TEXT,
    definition TEXT, domain_id TEXT, owner TEXT, data_quality TEXT, physical_name TEXT
);
CREATE TABLE graph_edges (
    src TEXT NOT NULL, dst TEXT NOT NULL, rel TEXT NOT NULL, transformation TEXT, seq INTEGER DEFAULT 0
);
CREATE INDEX idx_map_alias ON entity_mappings(alias);
CREATE INDEX idx_lineage ON lineage_edges(attribute_id, seq);
CREATE INDEX idx_graph_nodes_kind ON graph_nodes(kind);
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
        conn.execute("INSERT INTO meta VALUES ('anchor', ?)", (art["anchor_as_of_date"],))
        conn.executemany("INSERT INTO domains VALUES (?, ?, ?, ?)",
                         [(d["domain_id"], d["name"], d["type"], d["owning_system"]) for d in art["domains"]])
        conn.executemany(
            "INSERT INTO attributes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(a["attribute_id"], a["name"], a["physical_name"], a["type"], a["definition"],
              a["domain_id"], a["owner"], a["data_quality"], a["completeness_pct"], a["timeliness"],
              json.dumps(a["aliases"]))
             for a in art["attributes"]],
        )
        conn.executemany("INSERT INTO entity_mappings VALUES (?, ?, ?)",
                         [(m["alias"], m["counterparty_id"], m["display_name"]) for m in art["entity_mappings"]])
        conn.executemany(
            "INSERT INTO lineage_edges VALUES (?, ?, ?, ?, ?, ?)",
            [(e["attribute_id"], e["seq"], e["from_node"], e["to_node"], e["relationship"], e["transformation"])
             for e in art["lineage_edges"]],
        )
        # Phase 4 (WS2): the enriched universe (new node/edge types), additive.
        conn.executemany(
            "INSERT INTO graph_nodes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(n["node_id"], n["kind"], n["name"], json.dumps(n.get("aliases") or []),
              n.get("definition"), n.get("domain_id"), n.get("owner"), n.get("data_quality"),
              n.get("physical_name")) for n in art.get("graph_nodes", [])],
        )
        conn.executemany(
            "INSERT INTO graph_edges VALUES (?, ?, ?, ?, ?)",
            [(e["src"], e["dst"], e["rel"], e.get("transformation"), e.get("seq", 0))
             for e in art.get("graph_edges", [])],
        )
        conn.commit()
        return len(art["attributes"])
    finally:
        conn.close()


def main() -> None:
    print(f"Loaded {load()} attributes into {settings.db_path()}")


if __name__ == "__main__":
    main()
