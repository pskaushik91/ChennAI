"""Atlatica ingestion: atlas-lineage REST → private libSQL graph store (offline).

Reads ONLY the atlas-lineage REST API (never its SQLite), transforms records into the
concept-node/relationship model, and writes the graph. Phase 3 (P25–P27):

- Graph store is **libSQL** (via ``graph_store``), P25.
- **Incremental by default**: a delta upsert against the current graph (changed/new nodes
  upserted, removed nodes/edges deleted) that is provably **equivalent** to a full rebuild;
  ``--full`` keeps the wipe-and-rebuild path, P27.
- Optional **embeddings pass** (RAGi, P26): when ``OPENAI_EMBED_MODEL`` is configured,
  Attribute/Domain nodes get an embedding of their name + definition through the shared
  OpenAI-compatible client. Unconfigured → embeddings are skipped deterministically.
- **AI-variance inputs**: completeness/timeliness from ``/api/v1/data-quality`` are stored
  on attribute nodes for retrieval's variance detection.

The ``fetch`` callable is injectable so tests can drive it in-process.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

import httpx
from chennai_platform.shared.settings import load_settings

from knowledge.atlatica.graph_store import NODE_COLUMNS, SCHEMA, connect, graph_db_path

# fetch(path, params) -> parsed JSON dict
Fetch = Callable[[str, dict[str, Any]], dict[str, Any]]
# embedder(texts) -> list of vectors; None disables the embeddings pass
Embedder = Optional[Callable[[list[str]], list[list[float]]]]

# Lineage nodes are systems/processes in the transformation chain.
_LINEAGE_KIND = "System"
# Kinds whose name + definition carry meaning worth embedding for RAGi semantic recall (P26).
# Phase 4 (WS2) adds the enriched concept kinds so paraphrase search covers them too.
_EMBED_KINDS = ("Attribute", "Domain", "Desk", "Document", "Currency", "FxFeed", "Concept")


def _http_fetch(base_url: str, timeout: float) -> Fetch:
    def fetch(path: str, params: dict[str, Any]) -> dict[str, Any]:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(base_url.rstrip("/") + path, params=params)
            resp.raise_for_status()
            return resp.json()
    return fetch


def default_embedder() -> Embedder:
    """Embedder from the shared client iff OPENAI_EMBED_MODEL is configured (P26)."""
    try:
        from chennai_platform.shared import load_config
        from chennai_platform.shared.llm import get_llm_client

        cfg = load_config()
        if not cfg.openai_embed_model:
            return None
        client = get_llm_client(cfg)
        model = cfg.openai_embed_model

        def embed(texts: list[str]) -> list[list[float]]:
            resp = client.embeddings.create(model=model, input=texts)
            return [d.embedding for d in resp.data]

        return embed
    except Exception:
        return None  # no config / no key -> deterministic lexical-only graph


def _paginate(fetch: Fetch, path: str, page: int = 100) -> list[dict]:
    items: list[dict] = []
    offset = 0
    while True:
        body = fetch(path, {"limit": page, "offset": offset})
        batch = body.get("items", [])
        items.extend(batch)
        total = body.get("total", len(items))
        offset += len(batch)
        if not batch or offset >= total:
            break
    return items


def export_all(fetch: Fetch) -> dict[str, Any]:
    """Pull the complete metadata export from atlas-lineage via REST."""
    domains = _paginate(fetch, "/api/v1/domains")
    attributes = _paginate(fetch, "/api/v1/attributes")
    mappings = _paginate(fetch, "/api/v1/catalog/entity-mappings", page=500)
    quality = fetch("/api/v1/data-quality", {}).get("items", [])
    lineage: dict[str, list[dict]] = {}
    for attr in attributes:
        aid = attr["attribute_id"]
        try:
            body = fetch("/api/v1/lineage", {"attribute_id": aid, "direction": "upstream"})
            lineage[aid] = body.get("edges", [])
        except httpx.HTTPStatusError:
            lineage[aid] = []  # attribute may have no lineage chain
    # Phase 4 (WS2): the enriched universe (new node/edge types). Older atlas builds without
    # these endpoints degrade gracefully to empty lists (nodes/edges just aren't added).
    graph_nodes = _safe_paginate(fetch, "/api/v1/graph/nodes", page=500)
    graph_edges = _safe_paginate(fetch, "/api/v1/graph/edges", page=1000)
    return {"domains": domains, "attributes": attributes, "mappings": mappings,
            "quality": quality, "lineage": lineage,
            "graph_nodes": graph_nodes, "graph_edges": graph_edges}


def _safe_paginate(fetch: Fetch, path: str, page: int) -> list[dict]:
    try:
        return _paginate(fetch, path, page=page)
    except httpx.HTTPStatusError:
        return []


def transform(export: dict[str, Any], embedder: Embedder = None) -> tuple[dict[str, tuple], list[tuple]]:
    """Export → desired graph state: {node_id: row tuple} + edge tuples. Deterministic."""
    ingested_at = datetime(2026, 7, 1, tzinfo=timezone.utc).isoformat()  # deterministic
    quality_by_attr = {q["attribute_id"]: q for q in export.get("quality", [])}

    nodes: dict[str, tuple] = {}
    edges: list[tuple] = []

    def put_node(node_id, kind, name, *, aliases=None, definition=None, domain_id=None,
                 owner=None, data_quality=None, physical_name=None, completeness_pct=None,
                 timeliness=None, source_ref=None):
        nodes[node_id] = (
            node_id, kind, name, json.dumps(aliases) if aliases is not None else None,
            definition, domain_id, owner, data_quality, physical_name,
            completeness_pct, timeliness, None,  # embedding filled in below
            "atlas-lineage", source_ref, ingested_at,
        )

    # Domains + owning systems.
    for d in export["domains"]:
        put_node(d["domain_id"], "Domain", d["name"], source_ref=d["domain_id"])
        sys_id = f"SYS:{d['owning_system']}"
        put_node(sys_id, "System", d["owning_system"], source_ref=d["owning_system"])
        edges.append((sys_id, d["domain_id"], "OWNS", None, 0))

    # Attributes (+ owner nodes + domain CONTAINS edges + quality inputs).
    for a in export["attributes"]:
        q = quality_by_attr.get(a["attribute_id"], {})
        put_node(a["attribute_id"], "Attribute", a["name"], definition=a["definition"],
                 domain_id=a["domain_id"], owner=a["owner"], data_quality=a["data_quality"],
                 physical_name=a["physical_name"], completeness_pct=q.get("completeness_pct"),
                 timeliness=q.get("timeliness"), source_ref=a["attribute_id"])
        # NOTE: an attribute may reference a retired domain (seeded ORPHAN_LINEAGE anomaly,
        # V1) — the edge is kept so variance detection can find the dangling reference.
        edges.append((a["domain_id"], a["attribute_id"], "CONTAINS", None, 0))
        owner_id = f"OWNER:{a['owner']}"
        if a["owner"]:
            put_node(owner_id, "Owner", a["owner"], source_ref=a["owner"])
            edges.append((a["attribute_id"], owner_id, "OWNED_BY", None, 0))

    # Entities (aggregate aliases per counterparty).
    alias_by_cp: dict[str, dict[str, Any]] = {}
    for m in export["mappings"]:
        cp = alias_by_cp.setdefault(m["counterparty_id"],
                                    {"display_name": m["display_name"], "aliases": []})
        if m["alias"] not in cp["aliases"]:
            cp["aliases"].append(m["alias"])
    for cid, info in alias_by_cp.items():
        put_node(cid, "Entity", info["display_name"], aliases=info["aliases"], source_ref=cid)

    # Lineage edges (create System nodes for any chain node not already present).
    for _aid, chain in export["lineage"].items():
        for e in chain:
            for node_name in (e["from_node"], e["to_node"]):
                if node_name not in nodes:
                    put_node(node_name, _LINEAGE_KIND, node_name, source_ref=node_name)
            edges.append((e["from_node"], e["to_node"], e["relationship"],
                          e["transformation"], e.get("seq", 0)))

    # Phase 4 (WS2): the enriched universe — new node kinds (Desk/Document/Currency/FxFeed/
    # BusinessLine/Concept/System) and their edges, ingested through the same node/edge model so
    # retrieval contracts are unchanged. Referenced-but-undeclared edge targets are left dangling
    # on purpose (e.g. an orphan desk's unresolved domain) for AI Variance to surface.
    for gn in export.get("graph_nodes", []):
        put_node(gn["node_id"], gn["kind"], gn["name"], aliases=gn.get("aliases") or None,
                 definition=gn.get("definition"), domain_id=gn.get("domain_id"),
                 owner=gn.get("owner"), data_quality=gn.get("data_quality"),
                 physical_name=gn.get("physical_name"), source_ref=gn["node_id"])
    for ge in export.get("graph_edges", []):
        edges.append((ge["src"], ge["dst"], ge["rel"], ge.get("transformation"), ge.get("seq", 0)))

    # Embeddings pass (P26): only when configured; failure -> lexical-only, never fatal.
    if embedder is not None:
        embed_ids = [nid for nid, row in nodes.items() if row[1] in _EMBED_KINDS]
        texts = [f"{nodes[nid][2]}. {nodes[nid][4] or ''}".strip() for nid in embed_ids]
        try:
            vectors = embedder(texts) if texts else []
            # strict: a short/long vector list would otherwise silently pair embeddings with the
            # wrong nodes. Raising lands in the except below, which drops to lexical-only (P26).
            for nid, vec in zip(embed_ids, vectors, strict=True):
                row = list(nodes[nid])
                row[11] = json.dumps([round(x, 6) for x in vec])
                nodes[nid] = tuple(row)
        except Exception:
            pass  # embeddings are optional enrichment; the lexical graph stays authoritative

    return nodes, edges


def _write_full(nodes: dict[str, tuple], edges: list[tuple], path: Path) -> dict[str, int]:
    """Wipe-and-rebuild (P27 --full path)."""
    if path.exists():
        path.unlink()
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
        ingested_at = next(iter(nodes.values()))[14] if nodes else ""
        conn.execute("INSERT INTO meta VALUES ('ingested_at', ?)", (ingested_at,))
        placeholders = ", ".join("?" for _ in NODE_COLUMNS)
        conn.executemany(f"INSERT INTO nodes VALUES ({placeholders})", list(nodes.values()))
        conn.executemany("INSERT INTO edges VALUES (?, ?, ?, ?, ?)", edges)
        return {"nodes": len(nodes), "edges": len(edges), "mode": 0}
    finally:
        conn.close()


def _write_delta(nodes: dict[str, tuple], edges: list[tuple], path: Path) -> dict[str, int]:
    """Delta upsert vs the current graph (P27). Result ≡ a full rebuild."""
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)  # no-op when present
        current: dict[str, tuple] = {}
        for r in conn.execute(f"SELECT {', '.join(NODE_COLUMNS)} FROM nodes").fetchall():
            current[r["node_id"]] = tuple(r[c] for c in NODE_COLUMNS)

        to_upsert = [row for nid, row in nodes.items() if current.get(nid) != row]
        to_delete = [nid for nid in current if nid not in nodes]
        placeholders = ", ".join("?" for _ in NODE_COLUMNS)
        assignments = ", ".join(f"{c}=excluded.{c}" for c in NODE_COLUMNS if c != "node_id")
        conn.executemany(
            f"INSERT INTO nodes VALUES ({placeholders}) "
            f"ON CONFLICT(node_id) DO UPDATE SET {assignments}",
            to_upsert,
        )
        conn.executemany("DELETE FROM nodes WHERE node_id = ?", [(nid,) for nid in to_delete])

        current_edges = [tuple(r[c] for c in ("src", "dst", "rel", "transformation", "seq"))
                         for r in conn.execute("SELECT src, dst, rel, transformation, seq FROM edges").fetchall()]
        desired = [tuple(e) for e in edges]
        added = [e for e in desired if e not in current_edges]
        removed = [e for e in current_edges if e not in desired]
        conn.executemany(
            "DELETE FROM edges WHERE src = ? AND dst = ? AND rel = ? "
            "AND COALESCE(transformation, '') = COALESCE(?, '') AND seq = ?",
            removed,
        )
        conn.executemany("INSERT INTO edges VALUES (?, ?, ?, ?, ?)", added)

        ingested_at = next(iter(nodes.values()))[14] if nodes else ""
        conn.execute(
            "INSERT INTO meta VALUES ('ingested_at', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (ingested_at,),
        )
        return {"nodes": len(nodes), "edges": len(edges), "mode": 1,
                "upserted": len(to_upsert), "deleted": len(to_delete),
                "edges_added": len(added), "edges_removed": len(removed)}
    finally:
        conn.close()


def build_graph(export: dict[str, Any], db_path: Path | None = None, *,
                full: bool = True, embedder: Embedder = None) -> dict[str, int]:
    """Write the graph from an export: full wipe-rebuild or delta upsert (P27)."""
    path = Path(db_path or graph_db_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    nodes, edges = transform(export, embedder)
    if full or not path.exists():
        return _write_full(nodes, edges, path)
    return _write_delta(nodes, edges, path)


def verify(export: dict[str, Any], counts: dict[str, int]) -> list[str]:
    """Round-trip checks; returns a list of problems (empty == pass)."""
    problems: list[str] = []
    n_entities = len({m["counterparty_id"] for m in export["mappings"]})
    if n_entities == 0:
        problems.append("no entity mappings ingested")
    # NSE lineage chain must be present and end at SLAM Feed.
    nse_chain = export["lineage"].get("ATTR-NSE", [])
    nodes = {e["from_node"] for e in nse_chain} | {e["to_node"] for e in nse_chain}
    if "SLAM Feed" not in nodes or "MadRisk Credit" not in nodes:
        problems.append("NSE lineage chain incomplete (missing SLAM Feed / MadRisk Credit)")
    if counts["nodes"] == 0:
        problems.append("no nodes ingested")
    return problems


def ingest(base_url: str | None = None, db_path: Path | None = None,
           fetch: Fetch | None = None, *, full: bool = False,
           embedder: Embedder | None = None, use_default_embedder: bool = True) -> dict[str, int]:
    if fetch is None:
        settings = load_settings()  # read at the call, never at import (P66)
        fetch = _http_fetch(base_url or settings.url("atlas-lineage"), settings.timeouts.ingestion)
    if embedder is None and use_default_embedder:
        embedder = default_embedder()
    export = export_all(fetch)
    counts = build_graph(export, db_path, full=full, embedder=embedder)
    problems = verify(export, counts)
    if problems:
        raise RuntimeError("ingestion verification failed: " + "; ".join(problems))
    return counts


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Build/refresh the Atlatica graph from atlas-lineage.")
    parser.add_argument("--full", action="store_true",
                        help="wipe-and-rebuild instead of the default incremental delta upsert")
    args = parser.parse_args(argv)
    counts = ingest(full=args.full)
    mode = "full rebuild" if counts.get("mode") == 0 else (
        f"delta (upserted {counts.get('upserted', 0)} nodes, removed {counts.get('deleted', 0)}; "
        f"+{counts.get('edges_added', 0)}/-{counts.get('edges_removed', 0)} edges)")
    print(f"Atlatica graph ({mode}): {counts['nodes']} nodes, {counts['edges']} edges at {graph_db_path()}")


if __name__ == "__main__":
    main()
