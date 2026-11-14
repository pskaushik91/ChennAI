"""Atlatica graph store: a private **libSQL** nodes/edges knowledge graph (decision P25).

Shared by ingestion (writer) and retrieval (read-only). Traversal uses a recursive CTE over
the edges table (root rule 9's graph pattern); libSQL preserves full SQLite SQL semantics, so
the swap is invisible above this module. This file is internal to the knowledge/ subtree —
nothing outside it may open the graph-store database (root rule 2).

The connection object mimics the small slice of the ``sqlite3`` API the callers use
(``execute(...).fetchall()/fetchone()``, ``executemany``, ``executescript``, ``commit``,
``close``) so ingestion/retrieval code is backend-agnostic. Per P12, use
``libsql_client.create_client_sync(url="file:…")`` and always ``close()`` in scripts/tests.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

import libsql_client
from chennai_platform.shared.settings import load_settings


def graph_db_path() -> Path:
    """``ATLATICA_GRAPH_DB``, else ``[paths].atlatica_graph_db`` — read per call, never at import (P66)."""
    return load_settings().atlatica_graph_db


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS nodes (
    node_id     TEXT PRIMARY KEY,
    kind        TEXT NOT NULL,
    name        TEXT NOT NULL,
    aliases     TEXT,              -- JSON list of alias strings (Entity nodes)
    definition  TEXT,
    domain_id   TEXT,
    owner       TEXT,
    data_quality TEXT,
    physical_name TEXT,
    completeness_pct REAL,         -- Phase 3 (WS2): AI-variance input
    timeliness  TEXT,              -- Phase 3 (WS2): AI-variance input
    embedding   TEXT,              -- Phase 3 (WS2): JSON vector for RAGi (optional)
    source      TEXT NOT NULL,
    source_ref  TEXT,
    ingested_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS edges (
    src            TEXT NOT NULL,
    dst            TEXT NOT NULL,
    rel            TEXT NOT NULL,
    transformation TEXT,
    seq            INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_nodes_kind ON nodes(kind);
CREATE INDEX IF NOT EXISTS idx_edges_src ON edges(src);
CREATE INDEX IF NOT EXISTS idx_edges_dst ON edges(dst);
"""

NODE_COLUMNS = (
    "node_id", "kind", "name", "aliases", "definition", "domain_id", "owner", "data_quality",
    "physical_name", "completeness_pct", "timeliness", "embedding", "source", "source_ref",
    "ingested_at",
)


class _Result:
    """sqlite3-cursor-shaped view over a libSQL result set."""

    def __init__(self, rows: list) -> None:
        self._rows = rows

    def fetchall(self) -> list:
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class GraphConnection:
    """Thin sqlite3-compatible facade over the sync libSQL client (P12/P25)."""

    def __init__(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._client = libsql_client.create_client_sync(url=f"file:{path}")

    def execute(self, sql: str, params: Sequence[Any] = ()) -> _Result:
        return _Result(list(self._client.execute(sql, list(params)).rows))

    def executemany(self, sql: str, seq: Iterable[Sequence[Any]]) -> None:
        stmts = [libsql_client.Statement(sql, list(p)) for p in seq]
        if stmts:
            self._client.batch(stmts)

    def executescript(self, script: str) -> None:
        for stmt in script.split(";"):
            if stmt.strip():
                self._client.execute(stmt)

    def commit(self) -> None:  # libSQL sync client autocommits per statement/batch
        pass

    def close(self) -> None:
        self._client.close()


def connect(path: Optional[Path] = None) -> GraphConnection:
    return GraphConnection(path or graph_db_path())


def graph_ready(path: Optional[Path] = None) -> bool:
    p = path or graph_db_path()
    if not Path(p).exists():
        return False
    try:
        conn = connect(p)
        try:
            return conn.execute("SELECT COUNT(*) AS n FROM nodes").fetchone()["n"] > 0
        finally:
            conn.close()
    except Exception:
        return False
