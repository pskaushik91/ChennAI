"""SQLite access for marina. Owns marina.sqlite only."""

from __future__ import annotations

import json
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
            return conn.execute("SELECT COUNT(*) AS n FROM capital").fetchone()["n"] > 0
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def meta(conn, key: str) -> Optional[str]:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def latest_period(conn) -> Optional[str]:
    row = conn.execute("SELECT period FROM capital ORDER BY period DESC LIMIT 1").fetchone()
    return row["period"] if row else None


def resolve_period(conn, requested: Optional[str]) -> Optional[str]:
    """As-of semantics for periods: latest period on or before ``requested`` (decision P20).

    ``YYYY-Qn`` sorts chronologically as a string, so a plain ``<=`` comparison is correct.
    Falls back to the latest period when the request predates all data (P42 — previously this
    did an exact-match existence check and fell back to *latest*, which silently returned
    future data for a historical request).
    """
    if requested:
        row = conn.execute(
            "SELECT period FROM capital WHERE period <= ? ORDER BY period DESC LIMIT 1",
            (requested,),
        ).fetchone()
        if row:
            return row["period"]
    return latest_period(conn)


def period_end_date(period: Optional[str]) -> Optional[str]:
    """Calendar date a reporting period closes on — the honest as-of for its data (P42).

    Marina's envelope previously reported the anchor date for every period, so a 2026-Q1
    answer carried provenance claiming it was current.
    """
    if not period or "-Q" not in period:
        return None
    year, _, quarter = period.partition("-Q")
    try:
        end = {"1": "03-31", "2": "06-30", "3": "09-30", "4": "12-31"}[quarter]
    except KeyError:
        return None
    return f"{year}-{end}"


def rwa_categories(conn, period: str):
    return conn.execute(
        "SELECT category, rwa_usd, approach, pct_of_total FROM rwa_categories WHERE period = ? "
        "ORDER BY rwa_usd DESC", (period,)
    ).fetchall()


def movement_to(conn, period: str):
    row = conn.execute("SELECT * FROM movements WHERE to_period = ?", (period,)).fetchone()
    return row


def capital_rows(conn, period: Optional[str]):
    if period:
        return conn.execute("SELECT * FROM capital WHERE period = ?", (period,)).fetchall()
    return conn.execute("SELECT * FROM capital ORDER BY period").fetchall()


def hvar_rows(conn, period: str):
    return conn.execute(
        "SELECT * FROM hvar WHERE period = ? ORDER BY portfolio_id", (period,)
    ).fetchall()


def gsst_rows(conn, period: str, scenario_id: Optional[str]):
    if scenario_id:
        return conn.execute(
            "SELECT * FROM gsst WHERE period = ? AND scenario_id = ? ORDER BY scenario_id, portfolio_id",
            (period, scenario_id),
        ).fetchall()
    return conn.execute(
        "SELECT * FROM gsst WHERE period = ? ORDER BY scenario_id, portfolio_id", (period,)
    ).fetchall()


def load_drivers(row) -> list:
    return json.loads(row["drivers_json"])


def desk_rows(conn, period: str, business_line_id: Optional[str] = None):
    """Desk-grain RWA for a period (optionally one business line), stable order."""
    if business_line_id:
        return conn.execute(
            "SELECT * FROM rwa_desks WHERE period = ? AND business_line_id = ? "
            "ORDER BY business_line_id, desk_id",
            (period, business_line_id),
        ).fetchall()
    return conn.execute(
        "SELECT * FROM rwa_desks WHERE period = ? ORDER BY business_line_id, desk_id", (period,)
    ).fetchall()


# ---- Phase 3 (WS4): Snowflake-style query surface --------------------------
# metric -> (table, value column, allowed group-by key -> column)
_QUERY_METRICS = {
    "rwa": ("rwa_desks", "rwa_usd",
            {"period": "period", "business_line": "business_line_id", "desk": "desk_id"}),
    "hvar": ("hvar", "hvar_usd", {"period": "period", "portfolio": "portfolio_id"}),
    "gsst": ("gsst", "stressed_pnl_usd",
             {"period": "period", "portfolio": "portfolio_id", "scenario": "scenario_id"}),
}
# filter key -> column, per table (validated against the same maps + a period filter)
_FILTER_KEYS = {"period": "period", "business_line_id": "business_line_id", "desk_id": "desk_id",
                "portfolio_id": "portfolio_id", "scenario_id": "scenario_id"}


# ---- Phase 4 (WS1): FX-rates reporting surface -----------------------------
def fx_quote_currencies(conn) -> list[str]:
    return [r["quote_currency"] for r in conn.execute(
        "SELECT DISTINCT quote_currency FROM fx_rates ORDER BY quote_currency").fetchall()]


def fx_latest_date(conn, quote_currency: Optional[str]) -> Optional[str]:
    if quote_currency:
        row = conn.execute(
            "SELECT MAX(as_of_date) AS d FROM fx_rates WHERE quote_currency = ?", (quote_currency,)
        ).fetchone()
    else:
        row = conn.execute("SELECT MAX(as_of_date) AS d FROM fx_rates").fetchone()
    return row["d"] if row and row["d"] else None


def fx_rates(conn, quote_currency: Optional[str], as_of_date: Optional[str]) -> list[dict]:
    """Latest mid-rate on or before ``as_of_date`` (P20) per quote currency; the whole set if omitted."""
    currencies = [quote_currency] if quote_currency else fx_quote_currencies(conn)
    out: list[dict] = []
    for ccy in currencies:
        if as_of_date:
            row = conn.execute(
                "SELECT * FROM fx_rates WHERE quote_currency = ? AND as_of_date <= ? "
                "ORDER BY as_of_date DESC LIMIT 1", (ccy, as_of_date),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM fx_rates WHERE quote_currency = ? ORDER BY as_of_date DESC LIMIT 1", (ccy,)
            ).fetchone()
        if row:
            out.append({"quote_currency": row["quote_currency"], "base_currency": row["base_currency"],
                        "rate": row["rate"], "as_of_date": row["as_of_date"]})
    return out


def query_metric(conn, metric: str, group_by: list[str], filters: dict[str, str]):
    """Grouped SUM over a metric table. Raises KeyError for unknown metric/keys.

    Read-only aggregation with whitelisted columns only — the 'Snowflake-style'
    query surface (D3 remains: this is a REST simulator, not a warehouse).
    """
    table, value_col, group_map = _QUERY_METRICS[metric]
    group_cols = [group_map[g] for g in group_by]  # KeyError on unknown group key
    where, params = [], []
    for k, v in filters.items():
        col = _FILTER_KEYS[k]  # KeyError on unknown filter key
        if col not in {c for c in group_map.values()} | {"period"}:
            raise KeyError(k)
        where.append(f"{col} = ?")
        params.append(v)
    sql = f"SELECT {', '.join(group_cols) if group_cols else '1'}, " \
          f"SUM({value_col}) AS value_usd, COUNT(*) AS row_count FROM {table}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    if group_cols:
        sql += f" GROUP BY {', '.join(group_cols)} ORDER BY {', '.join(group_cols)}"
    return conn.execute(sql, params).fetchall(), group_cols
