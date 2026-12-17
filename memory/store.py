"""libSQL-backed conversation knowledge graph.

Nodes: conversation | turn | entity | fact. Edges: has_turn, mentions, knows.
Traversal uses a recursive CTE from the conversation node (root rule 9's KG pattern). The store is
pure persistence — entity-linking and fact extraction are done by the orchestrating API and
passed in, keeping this component free of LLM/registry dependencies.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Optional

import libsql_client
from chennai_platform.shared.settings import load_settings
from chennai_platform.shared.usage import ModelTally

_SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS nodes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        conversation_id TEXT NOT NULL,
        kind TEXT NOT NULL,
        key  TEXT NOT NULL,
        label TEXT,
        data TEXT,
        seq INTEGER DEFAULT 0,
        UNIQUE(conversation_id, kind, key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS edges (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        conversation_id TEXT NOT NULL,
        src INTEGER NOT NULL,
        dst INTEGER NOT NULL,
        rel TEXT NOT NULL
    )
    """,
    # P86: the running API cost per conversation and model. A table of its own, not graph nodes:
    # it is accounting, never context, and an atomic increment keeps a concurrent write exact.
    """
    CREATE TABLE IF NOT EXISTS costs (
        conversation_id TEXT NOT NULL,
        model TEXT NOT NULL,
        usd REAL NOT NULL DEFAULT 0,
        calls INTEGER NOT NULL DEFAULT 0,
        unreported INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (conversation_id, model)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_nodes_conv ON nodes(conversation_id, kind)",
    "CREATE INDEX IF NOT EXISTS idx_edges_conv ON edges(conversation_id, src)",
]


class ConversationMemory:
    """Per-conversation knowledge graph over an embedded libSQL database."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        # BUG-4 (T1.3): an explicit argument wins; otherwise CHAT_MEMORY_DB / [paths] in
        # config/services.toml, read at construction (P66). The env var used to win over both.
        path = Path(db_path) if db_path is not None else load_settings().chat_memory_db
        path.parent.mkdir(parents=True, exist_ok=True)
        self._client = libsql_client.create_client_sync(url=f"file:{path}")
        for stmt in _SCHEMA:
            self._client.execute(stmt)

    # ---- writes ----
    def _upsert_node(
        self, conversation_id: str, kind: str, key: str, label: str = "", data: Any = None, seq: int = 0
    ) -> int:
        self._client.execute(
            """
            INSERT INTO nodes (conversation_id, kind, key, label, data, seq)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(conversation_id, kind, key) DO UPDATE SET
                label=excluded.label, data=excluded.data, seq=MAX(nodes.seq, excluded.seq)
            """,
            [conversation_id, kind, key, label, json.dumps(data) if data is not None else None, seq],
        )
        rs = self._client.execute(
            "SELECT id FROM nodes WHERE conversation_id=? AND kind=? AND key=?",
            [conversation_id, kind, key],
        )
        return int(rs.rows[0][0])

    def _add_edge(self, conversation_id: str, src: int, dst: int, rel: str) -> None:
        self._client.execute(
            "INSERT INTO edges (conversation_id, src, dst, rel) VALUES (?, ?, ?, ?)",
            [conversation_id, src, dst, rel],
        )

    def _next_seq(self, conversation_id: str) -> int:
        rs = self._client.execute(
            "SELECT COALESCE(MAX(seq), 0) FROM nodes WHERE conversation_id=? AND kind='turn'",
            [conversation_id],
        )
        return int(rs.rows[0][0]) + 1

    def add_turn(
        self,
        conversation_id: str,
        role: str,
        content: str,
        entities: Optional[list[dict]] = None,
        facts: Optional[list[dict]] = None,
    ) -> None:
        """Record one turn, its mentioned entities, and any extracted user facts."""
        seq = self._next_seq(conversation_id)
        conv = self._upsert_node(conversation_id, "conversation", conversation_id, label="conversation")
        turn = self._upsert_node(
            conversation_id, "turn", f"t{seq}", label=role,
            data={"role": role, "content": content[:2000]}, seq=seq,
        )
        self._add_edge(conversation_id, conv, turn, "has_turn")

        for ent in entities or []:
            cid = ent.get("counterparty_id")
            if not cid:
                continue
            node = self._upsert_node(
                conversation_id, "entity", cid, label=ent.get("display_name", cid), seq=seq
            )
            self._add_edge(conversation_id, turn, node, "mentions")

        for fact in facts or []:
            key = fact.get("key")
            if not key:
                continue
            node = self._upsert_node(
                conversation_id, "fact", key, label=str(fact.get("value", "")),
                data={"value": fact.get("value")}, seq=seq,
            )
            self._add_edge(conversation_id, conv, node, "knows")

    # ---- reads ----
    def _reachable_nodes(self, conversation_id: str) -> list[tuple]:
        """Nodes reachable from the conversation node via a recursive CTE over edges."""
        rs = self._client.execute(
            """
            WITH RECURSIVE reach(id, depth) AS (
                SELECT id, 0 FROM nodes WHERE conversation_id=? AND kind='conversation'
                UNION
                SELECT e.dst, r.depth + 1 FROM edges e JOIN reach r ON e.src = r.id
                WHERE e.conversation_id=? AND r.depth < 3
            )
            SELECT n.kind, n.key, n.label, n.data, n.seq
            FROM nodes n JOIN reach r ON n.id = r.id
            WHERE n.conversation_id=?
            """,
            [conversation_id, conversation_id, conversation_id],
        )
        return list(rs.rows)

    def context(self, conversation_id: str, max_entities: int = 6) -> str:
        """A compact memory summary for injecting into the agent (empty string if none)."""
        rows = self._reachable_nodes(conversation_id)
        facts: dict[str, str] = {}
        entities: list[tuple[int, str]] = []
        for kind, key, label, _data, seq in rows:
            if kind == "fact":
                facts[key] = label
            elif kind == "entity":
                # Name AND canonical ID (P79). The ID is what a tool takes; with the name alone a
                # model on a follow-up turn invented one before resolving.
                entities.append((int(seq or 0), f"{label} [{key}]" if label and label != key else key))

        lines: list[str] = []
        if facts.get("user_name"):
            lines.append(f"- The user's name is {facts['user_name']}.")
        interests = [v for k, v in facts.items() if k.startswith("interest:")]
        if interests:
            lines.append(f"- The user has shown interest in: {', '.join(sorted(set(interests)))}.")
        for k, v in facts.items():
            if k.startswith("note:") and v:
                lines.append(f"- Note: {v}")
        # Most-recently mentioned entities (helps resolve 'it'/'that counterparty').
        seen: set[str] = set()
        recent: list[str] = []
        for _, label in sorted(entities, key=lambda x: x[0], reverse=True):
            if label not in seen:
                seen.add(label)
                recent.append(label)
            if len(recent) >= max_entities:
                break
        if recent:
            lines.append("- Counterparties discussed so far (most recent first, canonical ID in "
                         f"brackets): {', '.join(recent)}.")
        return "\n".join(lines)

    # ---- API cost (P86) ----
    def add_costs(self, conversation_id: str, tallies: Mapping[str, ModelTally]) -> None:
        """Add one turn's per-model cost to the conversation's running totals."""
        for model, t in tallies.items():
            self._client.execute(
                """
                INSERT INTO costs (conversation_id, model, usd, calls, unreported)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(conversation_id, model) DO UPDATE SET
                    usd = usd + excluded.usd,
                    calls = calls + excluded.calls,
                    unreported = unreported + excluded.unreported
                """,
                [conversation_id, model, float(t.usd), int(t.calls), int(t.unreported)],
            )

    def costs(self, conversation_id: str) -> dict[str, ModelTally]:
        """The conversation's running cost per model; empty when nothing was recorded."""
        rs = self._client.execute(
            "SELECT model, usd, calls, unreported FROM costs WHERE conversation_id=? ORDER BY model",
            [conversation_id],
        )
        return {str(r[0]): ModelTally(float(r[1]), int(r[2]), int(r[3])) for r in rs.rows}

    # ---- deletes ----
    def delete_conversation(self, conversation_id: str) -> int:
        """Purge every node and edge for one conversation. Returns the node count removed (P49).

        Idempotent: an id that was never written returns 0 rather than raising, which is what lets
        the API expose this as a safe fire-and-forget call.

        Edges are deleted BEFORE nodes on purpose. There are no foreign keys here, so if the two
        statements were reversed and something interrupted them, the surviving edges would point at
        node ids that no longer exist. This order can only ever leave orphaned nodes, which
        ``context()`` already ignores because it walks outward from the conversation node.

        Scoped entirely by ``conversation_id``, so sibling conversations are untouched. Both
        statements are covered by the existing indexes (``idx_nodes_conv``, and
        ``idx_edges_conv``'s leading column).
        """
        rs = self._client.execute(
            "SELECT COUNT(*) FROM nodes WHERE conversation_id=?", [conversation_id]
        )
        removed = int(rs.rows[0][0]) if rs.rows else 0
        self._client.execute("DELETE FROM costs WHERE conversation_id=?", [conversation_id])
        self._client.execute("DELETE FROM edges WHERE conversation_id=?", [conversation_id])
        self._client.execute("DELETE FROM nodes WHERE conversation_id=?", [conversation_id])
        return removed

    def close(self) -> None:
        try:
            self._client.close()
        except Exception:
            pass
