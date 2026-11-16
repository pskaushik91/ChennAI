"""Append-only revisions of the saved agent configuration, over an embedded libSQL file.

One table, ``revisions``; the current configuration is the highest revision, and revision 0 (no
row) means nothing was ever saved. A save names the revision it was based on and fails with
``StaleRevision`` when someone else saved first: the check and the insert are one SQL statement,
so two concurrent saves can never both succeed.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import libsql_client
from chennai_platform.contracts import AgentConfigDocument, RevisionInfo
from chennai_platform.shared.settings import load_settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS revisions (
    revision INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    action TEXT NOT NULL,
    agents_changed TEXT NOT NULL,
    document TEXT NOT NULL
)
"""

# Inserts revision max+1 only while the max still equals the caller's expected revision.
# An aggregate without GROUP BY yields one row even on an empty table, so HAVING does the check.
_INSERT_IF_CURRENT = """
INSERT INTO revisions (revision, created_at, action, agents_changed, document)
SELECT COALESCE(MAX(revision), 0) + 1, ?, ?, ?, ?
FROM revisions
HAVING COALESCE(MAX(revision), 0) = ?
"""


class StaleRevision(Exception):
    """The configuration changed after the caller read it."""


class AgentConfigStore:
    """Saved agent-configuration revisions. Holds a sync client with a background thread: close it."""

    def __init__(self, db_path: Path | None = None) -> None:
        # An explicit argument wins; otherwise AGENT_CONFIG_DB / [paths] in config/services.toml.
        path = Path(db_path) if db_path is not None else load_settings().agent_config_db
        path.parent.mkdir(parents=True, exist_ok=True)
        self._client = libsql_client.create_client_sync(url=f"file:{path}")
        self._client.execute(_SCHEMA)

    def current(self) -> tuple[int, AgentConfigDocument]:
        """``(revision, document)``; ``(0, empty)`` when nothing was saved. A corrupt row raises."""
        rs = self._client.execute(
            "SELECT revision, document FROM revisions ORDER BY revision DESC LIMIT 1")
        if not rs.rows:
            return 0, AgentConfigDocument()
        revision, document = rs.rows[0]
        return int(revision), AgentConfigDocument.model_validate_json(document)

    def save(self, document: AgentConfigDocument, expected_revision: int, action: str,
             agents_changed: list[str]) -> int:
        """Append ``document`` as the next revision and return its number."""
        created = datetime.now(UTC).isoformat(timespec="seconds")
        rs = self._client.execute(_INSERT_IF_CURRENT, [
            created, action, json.dumps(sorted(agents_changed)),
            document.model_dump_json(exclude_none=True), expected_revision])
        if rs.rows_affected != 1:
            raise StaleRevision(f"expected revision {expected_revision} is no longer current")
        return int(rs.last_insert_rowid)

    def history(self, limit: int = 50) -> list[RevisionInfo]:
        """The newest ``limit`` revisions, newest first. Reads no document, so one corrupt
        document cannot hide the list."""
        rs = self._client.execute(
            "SELECT revision, created_at, action, agents_changed FROM revisions"
            " ORDER BY revision DESC LIMIT ?", [limit])
        return [_info(row) for row in rs.rows]

    def get(self, revision: int) -> tuple[RevisionInfo, AgentConfigDocument] | None:
        """Revision ``revision`` and the configuration it saved; None when there is no such row."""
        rs = self._client.execute(
            "SELECT revision, created_at, action, agents_changed, document FROM revisions"
            " WHERE revision = ?", [revision])
        if not rs.rows:
            return None
        row = rs.rows[0]
        return _info(row), AgentConfigDocument.model_validate_json(row[4])

    def close(self) -> None:
        self._client.close()


def _info(row) -> RevisionInfo:
    return RevisionInfo(revision=int(row[0]), created_at=row[1], action=row[2],
                        agents_changed=json.loads(row[3]))
