"""SQLite access for lms. Owns lms.sqlite only."""

from __future__ import annotations

import sqlite3
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Optional

from .settings import db_path

_COLS = ("limit_id, level, parent_id, counterparty_id, legal_entity_id, product_id, label, "
         "limit_usd, utilized_usd, utilization_pct, limit_type, breach_status, expiry_date, "
         "approving_authority, status, as_of_date, display_name, "
         "currency, limit_native, utilized_native, fx_rate_used, fx_as_of")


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
            return conn.execute("SELECT COUNT(*) AS n FROM limits").fetchone()["n"] > 0
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def anchor_date(conn) -> Optional[str]:
    row = conn.execute("SELECT MAX(as_of_date) AS d FROM limits").fetchone()
    return row["d"] if row and row["d"] else None


def effective_date(conn, requested: Optional[str]) -> Optional[str]:
    """As-of semantics: latest limit snapshot on or before ``requested`` (else the latest)."""
    if requested:
        row = conn.execute(
            "SELECT MAX(as_of_date) AS d FROM limits WHERE as_of_date <= ?", (requested,)
        ).fetchone()
        if row and row["d"]:
            return row["d"]
    return anchor_date(conn)


def counterparty_exists(conn, counterparty_id: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM limits WHERE counterparty_id = ? LIMIT 1", (counterparty_id,)
    ).fetchone() is not None


def limits_for(conn, counterparty_id: str, as_of_date: str):
    # ENTITY first, then SUB_ENTITY, then PRODUCT for a readable hierarchy.
    return conn.execute(
        f"SELECT {_COLS} FROM limits WHERE counterparty_id = ? AND as_of_date = ? "
        "ORDER BY CASE level WHEN 'ENTITY' THEN 0 WHEN 'SUB_ENTITY' THEN 1 ELSE 2 END, limit_id",
        (counterparty_id, as_of_date),
    ).fetchall()


def audit_history(conn, counterparty_id: str, limit_id: Optional[str], limit: int, offset: int):
    """Limit-change audit records for a counterparty (optionally one limit), oldest first."""
    where = "counterparty_id = ?"
    params: list = [counterparty_id]
    if limit_id:
        where += " AND limit_id = ?"
        params.append(limit_id)
    total = conn.execute(f"SELECT COUNT(*) AS n FROM limit_changes WHERE {where}", params).fetchone()["n"]
    rows = conn.execute(
        f"SELECT * FROM limit_changes WHERE {where} ORDER BY limit_id, changed_at LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    return rows, total


def breaches(conn, as_of_date: str, severity: Optional[str], limit: int, offset: int):
    where = "as_of_date = ? AND breach_status != 'NONE'"
    params: list = [as_of_date]
    if severity:
        where += " AND breach_status = ?"
        params.append(severity.upper())
    total = conn.execute(f"SELECT COUNT(*) AS n FROM limits WHERE {where}", params).fetchone()["n"]
    rows = conn.execute(
        f"SELECT {_COLS} FROM limits WHERE {where} "
        "ORDER BY CASE breach_status WHEN 'CRITICAL' THEN 0 WHEN 'BREACH' THEN 1 ELSE 2 END, limit_id "
        "LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    return rows, total
