"""SQLite access layer for madrisk-credit. Owns madrisk_credit.sqlite only."""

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
    """True when the DB exists and has seeded exposure rows."""
    p = path or db_path()
    if not Path(p).exists():
        return False
    try:
        conn = connect(p)
        try:
            n = conn.execute("SELECT COUNT(*) AS n FROM exposures").fetchone()["n"]
            return n > 0
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def latest_date_for(conn: sqlite3.Connection, counterparty_id: str) -> Optional[str]:
    row = conn.execute(
        "SELECT MAX(as_of_date) AS d FROM exposures WHERE counterparty_id = ?",
        (counterparty_id,),
    ).fetchone()
    return row["d"] if row and row["d"] else None


def effective_date_for(conn: sqlite3.Connection, counterparty_id: str, requested: Optional[str]) -> Optional[str]:
    """As-of semantics: the latest as-of date on or before ``requested`` (else the latest available).

    Makes queries robust to a caller supplying a date beyond the seeded history (e.g. 'today').
    """
    if requested:
        row = conn.execute(
            "SELECT MAX(as_of_date) AS d FROM exposures WHERE counterparty_id = ? AND as_of_date <= ?",
            (counterparty_id, requested),
        ).fetchone()
        if row and row["d"]:
            return row["d"]
    return latest_date_for(conn, counterparty_id)


def get_exposure(conn: sqlite3.Connection, counterparty_id: str, as_of_date: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        """
        SELECT e.counterparty_id, e.as_of_date, e.nse_usd, e.limit_usd,
               e.utilization_pct, e.collateral_usd, e.pfe_usd, e.mtm_usd,
               e.currency, e.nse_native, e.limit_native, e.collateral_native,
               e.fx_rate_used, e.fx_as_of, c.display_name
        FROM exposures e JOIN counterparties c ON c.counterparty_id = e.counterparty_id
        WHERE e.counterparty_id = ? AND e.as_of_date = ?
        """,
        (counterparty_id, as_of_date),
    ).fetchone()


def get_intraday(conn: sqlite3.Connection, counterparty_id: str, as_of_date: str) -> list[sqlite3.Row]:
    """Chronologically ordered intraday snapshots for one counterparty/date."""
    return conn.execute(
        """
        SELECT counterparty_id, as_of_date, timestamp, nse_usd, utilization_pct,
               currency, nse_native, fx_rate_used, fx_as_of
        FROM intraday_snapshots
        WHERE counterparty_id = ? AND as_of_date = ?
        ORDER BY timestamp
        """,
        (counterparty_id, as_of_date),
    ).fetchall()


def effective_intraday_date(conn: sqlite3.Connection, counterparty_id: str, requested: Optional[str]) -> Optional[str]:
    """Latest intraday-covered date on or before ``requested`` (else the latest available)."""
    if requested:
        row = conn.execute(
            "SELECT MAX(as_of_date) AS d FROM intraday_snapshots WHERE counterparty_id = ? AND as_of_date <= ?",
            (counterparty_id, requested),
        ).fetchone()
        if row and row["d"]:
            return row["d"]
    row = conn.execute(
        "SELECT MAX(as_of_date) AS d FROM intraday_snapshots WHERE counterparty_id = ?",
        (counterparty_id,),
    ).fetchone()
    return row["d"] if row and row["d"] else None


def get_products(conn: sqlite3.Connection, counterparty_id: str, as_of_date: str) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT product_id, product_name, exposure_usd, exposure_native
        FROM exposure_products
        WHERE counterparty_id = ? AND as_of_date = ?
        ORDER BY product_id
        """,
        (counterparty_id, as_of_date),
    ).fetchall()


def counterparty_exists(conn: sqlite3.Connection, counterparty_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM counterparties WHERE counterparty_id = ?", (counterparty_id,)
    ).fetchone()
    return row is not None


def latest_overall_date(conn: sqlite3.Connection) -> Optional[str]:
    row = conn.execute("SELECT MAX(as_of_date) AS d FROM exposures").fetchone()
    return row["d"] if row and row["d"] else None


def effective_overall_date(conn: sqlite3.Connection, requested: Optional[str]) -> Optional[str]:
    if requested:
        row = conn.execute(
            "SELECT MAX(as_of_date) AS d FROM exposures WHERE as_of_date <= ?", (requested,)
        ).fetchone()
        if row and row["d"]:
            return row["d"]
    return latest_overall_date(conn)


def utilization_overview(
    conn: sqlite3.Connection, as_of_date: str, limit: int, offset: int
) -> tuple[list[sqlite3.Row], int]:
    """Return the COMPLETE set of counterparties at an as-of date (facts only, no flags).

    The service returns every counterparty with its raw figures + entity_type; ranking,
    aggregation, and filtering are done by the LLM over the full grounded data (project rule:
    LLM-side analysis over complete tool data). A stable utilization-desc order is applied only
    as a convenience; correctness never depends on it. limit/offset exist for REST convention
    with a high default so the full dataset is returned.
    """
    total = conn.execute(
        "SELECT COUNT(*) AS n FROM exposures WHERE as_of_date = ?", (as_of_date,)
    ).fetchone()["n"]
    rows = conn.execute(
        """
        SELECT e.counterparty_id, c.display_name, c.entity_type, e.nse_usd, e.limit_usd,
               e.utilization_pct, e.collateral_usd, e.currency, e.nse_native,
               e.fx_rate_used, e.fx_as_of
        FROM exposures e JOIN counterparties c ON c.counterparty_id = e.counterparty_id
        WHERE e.as_of_date = ?
        ORDER BY e.utilization_pct DESC, c.display_name ASC
        LIMIT ? OFFSET ?
        """,
        (as_of_date, limit, offset),
    ).fetchall()
    return rows, total


def list_counterparties(conn: sqlite3.Connection, limit: int, offset: int) -> tuple[list[sqlite3.Row], int]:
    total = conn.execute("SELECT COUNT(*) AS n FROM counterparties").fetchone()["n"]
    rows = conn.execute(
        "SELECT counterparty_id, display_name FROM counterparties ORDER BY counterparty_id LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    return rows, total
