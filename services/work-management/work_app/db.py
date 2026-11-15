"""SQLite access for work-management. Owns work_management.sqlite only."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Optional

from .settings import db_path

_ISSUE_COLS = ("key, type, summary, description, status, assignee, sprint, epic_key, labels_json, "
               "category, is_blocker, blocker_reason, release_id, updated_at")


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
            return conn.execute("SELECT COUNT(*) AS n FROM issues").fetchone()["n"] > 0
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def anchor(conn) -> Optional[str]:
    row = conn.execute("SELECT value FROM meta WHERE key='anchor'").fetchone()
    return row["value"] if row else None


def issues(conn, filters: dict, limit: int, offset: int):
    clauses, params = [], []
    if filters.get("epic_key"):
        clauses.append("epic_key = ?")
        params.append(filters["epic_key"])
    if filters.get("sprint"):
        clauses.append("sprint = ?")
        params.append(filters["sprint"])
    if filters.get("status"):
        clauses.append("lower(status) = ?")
        params.append(filters["status"].lower())
    if filters.get("release_id"):
        clauses.append("release_id = ?")
        params.append(filters["release_id"])
    if filters.get("blocked") is True:
        clauses.append("is_blocker = 1")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    total = conn.execute(f"SELECT COUNT(*) AS n FROM issues {where}", params).fetchone()["n"]
    rows = conn.execute(
        f"SELECT {_ISSUE_COLS} FROM issues {where} ORDER BY key LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    return rows, total


def issue(conn, key: str):
    return conn.execute(f"SELECT {_ISSUE_COLS} FROM issues WHERE key = ?", (key,)).fetchone()


def children(conn, epic_key: str):
    return conn.execute(
        f"SELECT {_ISSUE_COLS} FROM issues WHERE epic_key = ? ORDER BY key", (epic_key,)
    ).fetchall()


def sprints(conn):
    return conn.execute(
        "SELECT sprint_id, name, state, start_date, end_date FROM sprints ORDER BY sprint_id"
    ).fetchall()


def releases(conn):
    return conn.execute(
        "SELECT release_id, version, name, date, status, linked_json FROM releases ORDER BY release_id"
    ).fetchall()


def release(conn, release_id: str):
    return conn.execute(
        "SELECT release_id, version, name, date, status, linked_json FROM releases WHERE release_id = ?",
        (release_id,),
    ).fetchone()


def labels(row) -> list:
    return json.loads(row["labels_json"])


def linked(row) -> list:
    return json.loads(row["linked_json"])


# ---- Phase 3 (WS4): documents + comments -----------------------------------
def documents(conn, linked_issue: Optional[str], limit: int, offset: int):
    rows = conn.execute("SELECT * FROM documents ORDER BY doc_id").fetchall()
    if linked_issue:
        rows = [r for r in rows if linked_issue in json.loads(r["linked_json"])]
    total = len(rows)
    return rows[offset:offset + limit], total


def document(conn, doc_id: str):
    return conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()


def comments(conn, parent_type: Optional[str], parent_id: Optional[str], limit: int, offset: int):
    clauses, params = [], []
    if parent_type:
        clauses.append("parent_type = ?")
        params.append(parent_type.upper())
    if parent_id:
        clauses.append("parent_id = ?")
        params.append(parent_id)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    total = conn.execute(f"SELECT COUNT(*) AS n FROM comments {where}", params).fetchone()["n"]
    rows = conn.execute(
        f"SELECT * FROM comments {where} ORDER BY comment_id LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    return rows, total
