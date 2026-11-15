"""SQLite access for stress-analyzer. Owns stress_analyzer.sqlite only."""

from __future__ import annotations

import sqlite3
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Optional

from .settings import db_path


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
            return conn.execute("SELECT COUNT(*) AS n FROM scenarios").fetchone()["n"] > 0
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def list_scenarios(conn, limit: int, offset: int):
    total = conn.execute("SELECT COUNT(*) AS n FROM scenarios").fetchone()["n"]
    rows = conn.execute(
        "SELECT scenario_id, name, kind, vintage, assumptions, parameters FROM scenarios "
        "ORDER BY scenario_id LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    return rows, total


def get_scenario(conn, scenario_id: str):
    return conn.execute(
        "SELECT scenario_id, name, kind, vintage, assumptions, parameters FROM scenarios "
        "WHERE scenario_id = ?",
        (scenario_id,),
    ).fetchone()


def latest_result_date(conn, scenario_id: str) -> Optional[str]:
    row = conn.execute(
        "SELECT MAX(as_of_date) AS d FROM stress_results WHERE scenario_id = ?", (scenario_id,)
    ).fetchone()
    return row["d"] if row and row["d"] else None


def effective_result_date(conn, scenario_id: str, requested: Optional[str]) -> Optional[str]:
    """As-of semantics: latest result date on or before ``requested`` (else the latest)."""
    if requested:
        row = conn.execute(
            "SELECT MAX(as_of_date) AS d FROM stress_results WHERE scenario_id = ? AND as_of_date <= ?",
            (scenario_id, requested),
        ).fetchone()
        if row and row["d"]:
            return row["d"]
    return latest_result_date(conn, scenario_id)


def get_results(conn, scenario_id: str, as_of_date: str, counterparty_id: Optional[str]):
    if counterparty_id:
        rows = conn.execute(
            "SELECT * FROM stress_results WHERE scenario_id = ? AND as_of_date = ? AND entity_id = ? "
            "ORDER BY scope, entity_id",
            (scenario_id, as_of_date, counterparty_id),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM stress_results WHERE scenario_id = ? AND as_of_date = ? ORDER BY scope, entity_id",
            (scenario_id, as_of_date),
        ).fetchall()
    return rows
