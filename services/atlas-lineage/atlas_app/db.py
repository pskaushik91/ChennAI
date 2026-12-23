"""SQLite access for atlas-lineage. Owns atlas_lineage.sqlite only."""

from __future__ import annotations

import sqlite3
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Optional

from .settings import db_path

_ATTR_COLS = ("attribute_id, name, physical_name, type, definition, domain_id, owner, "
              "data_quality, completeness_pct, timeliness, aliases")


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path or db_path()))
    conn.row_factory = sqlite3.Row
    return conn


async def get_conn() -> AsyncIterator[sqlite3.Connection]:
    """FastAPI dependency: one connection per request, closed after the response (R-20).

    ``async`` so FastAPI runs it on the event-loop thread the async routes use: a sync generator
    dependency runs in a worker thread, and sqlite3 refuses a connection used across threads.
    """
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def db_ready(path: Optional[Path] = None) -> bool:
    p = path or db_path()
    if not Path(p).exists():
        return False
    try:
        conn = connect(p)
        try:
            return conn.execute("SELECT COUNT(*) AS n FROM attributes").fetchone()["n"] > 0
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def anchor(conn) -> Optional[str]:
    row = conn.execute("SELECT value FROM meta WHERE key='anchor'").fetchone()
    return row["value"] if row else None


def find_attribute(conn, term: Optional[str], attribute_id: Optional[str]):
    if attribute_id:
        return conn.execute(
            f"SELECT {_ATTR_COLS} FROM attributes WHERE attribute_id = ?", (attribute_id,)
        ).fetchall()
    if term:
        t = term.strip().lower()
        # An attribute the term names outright precedes one whose name merely contains it, so "RWA"
        # is RWA and not "Desk RWA" (P88).
        return conn.execute(
            f"SELECT {_ATTR_COLS}, (lower(name) = :t OR lower(physical_name) = :t OR EXISTS ("
            "  SELECT 1 FROM json_each(attributes.aliases) WHERE lower(value) = :t)) AS exact "
            "FROM attributes WHERE exact OR lower(name) LIKE :like ORDER BY exact DESC, name",
            {"t": t, "like": f"%{t}%"},
        ).fetchall()
    return []


def domains(conn, limit: int, offset: int):
    total = conn.execute("SELECT COUNT(*) AS n FROM domains").fetchone()["n"]
    rows = conn.execute(
        "SELECT domain_id, name, type, owning_system FROM domains ORDER BY domain_id LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    return rows, total


def attributes(conn, domain_id: Optional[str], limit: int, offset: int):
    where = "WHERE domain_id = ?" if domain_id else ""
    params: list = [domain_id] if domain_id else []
    total = conn.execute(f"SELECT COUNT(*) AS n FROM attributes {where}", params).fetchone()["n"]
    rows = conn.execute(
        f"SELECT {_ATTR_COLS} FROM attributes {where} ORDER BY attribute_id LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    return rows, total


def mappings_for_alias(conn, alias: str):
    return conn.execute(
        "SELECT counterparty_id, display_name FROM entity_mappings WHERE lower(alias) = ? "
        "ORDER BY counterparty_id", (alias.strip().lower(),)
    ).fetchall()


def all_mappings(conn, limit: int, offset: int):
    total = conn.execute("SELECT COUNT(*) AS n FROM entity_mappings").fetchone()["n"]
    rows = conn.execute(
        "SELECT alias, counterparty_id, display_name FROM entity_mappings ORDER BY alias LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    return rows, total


def lineage_edges(conn, attribute_id: str):
    """Upstream chain (as stored, ordered by seq)."""
    return conn.execute(
        "SELECT from_node, to_node, relationship, transformation, seq FROM lineage_edges "
        "WHERE attribute_id = ? ORDER BY seq", (attribute_id,)
    ).fetchall()


# ---- Phase 4 (WS2): enriched-universe graph nodes/edges (ingestion source) --
def graph_nodes(conn, limit: int, offset: int):
    total = conn.execute("SELECT COUNT(*) AS n FROM graph_nodes").fetchone()["n"]
    rows = conn.execute(
        "SELECT node_id, kind, name, aliases, definition, domain_id, owner, data_quality, "
        "physical_name FROM graph_nodes ORDER BY node_id LIMIT ? OFFSET ?", (limit, offset)
    ).fetchall()
    return rows, total


def graph_edges(conn, limit: int, offset: int):
    total = conn.execute("SELECT COUNT(*) AS n FROM graph_edges").fetchone()["n"]
    rows = conn.execute(
        "SELECT src, dst, rel, transformation, seq FROM graph_edges "
        "ORDER BY src, dst, rel, seq LIMIT ? OFFSET ?", (limit, offset)
    ).fetchall()
    return rows, total


def data_quality(conn, attribute_id: Optional[str]):
    if attribute_id:
        return conn.execute(
            "SELECT attribute_id, name, data_quality, completeness_pct, timeliness "
            "FROM attributes WHERE attribute_id = ?", (attribute_id,)
        ).fetchall()
    return conn.execute(
        "SELECT attribute_id, name, data_quality, completeness_pct, timeliness FROM attributes "
        "ORDER BY attribute_id"
    ).fetchall()
