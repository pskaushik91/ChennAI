"""Seed loader: ingest work_management.json into the private SQLite DB."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from . import settings

_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE issues (
    key TEXT PRIMARY KEY, type TEXT, summary TEXT, description TEXT, status TEXT, assignee TEXT,
    sprint TEXT, epic_key TEXT, labels_json TEXT, category TEXT, is_blocker INTEGER,
    blocker_reason TEXT, release_id TEXT, updated_at TEXT
);
CREATE TABLE sprints (sprint_id TEXT PRIMARY KEY, name TEXT, state TEXT, start_date TEXT, end_date TEXT);
CREATE TABLE releases (
    release_id TEXT PRIMARY KEY, version TEXT, name TEXT, date TEXT, status TEXT, linked_json TEXT
);
CREATE TABLE documents (
    doc_id TEXT PRIMARY KEY, title TEXT, space TEXT, author TEXT, body TEXT,
    created_at TEXT, updated_at TEXT, linked_json TEXT, labels_json TEXT
);
CREATE TABLE comments (
    comment_id TEXT PRIMARY KEY, parent_type TEXT, parent_id TEXT,
    author TEXT, body TEXT, created_at TEXT
);
CREATE INDEX idx_issues_epic ON issues(epic_key);
CREATE INDEX idx_issues_sprint ON issues(sprint);
CREATE INDEX idx_comments_parent ON comments(parent_type, parent_id);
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
        conn.executemany(
            "INSERT INTO issues VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(i["key"], i["type"], i["summary"], i["description"], i["status"], i["assignee"],
              i["sprint"], i["epic_key"], json.dumps(i["labels"]), i["category"],
              1 if i["is_blocker"] else 0, i["blocker_reason"], i["release_id"], i["updated_at"])
             for i in art["issues"]],
        )
        conn.executemany(
            "INSERT INTO sprints VALUES (?, ?, ?, ?, ?)",
            [(s["sprint_id"], s["name"], s["state"], s["start_date"], s["end_date"]) for s in art["sprints"]],
        )
        conn.executemany(
            "INSERT INTO releases VALUES (?, ?, ?, ?, ?, ?)",
            [(r["release_id"], r["version"], r["name"], r["date"], r["status"],
              json.dumps(r["linked_issue_keys"])) for r in art["releases"]],
        )
        conn.executemany(
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(d["doc_id"], d["title"], d["space"], d["author"], d["body"], d["created_at"],
              d["updated_at"], json.dumps(d["linked_issue_keys"]), json.dumps(d["labels"]))
             for d in art.get("documents", [])],
        )
        conn.executemany(
            "INSERT INTO comments VALUES (?, ?, ?, ?, ?, ?)",
            [(c["comment_id"], c["parent_type"], c["parent_id"], c["author"], c["body"], c["created_at"])
             for c in art.get("comments", [])],
        )
        conn.commit()
        return len(art["issues"])
    finally:
        conn.close()


def main() -> None:
    print(f"Loaded {load()} issues into {settings.db_path()}")


if __name__ == "__main__":
    main()
