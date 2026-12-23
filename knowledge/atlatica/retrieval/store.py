"""Retrieval over the Atlatica graph store: deterministic lexical baseline + RAGi semantic.

Read-only queries: concept search, entity resolution, concept detail, lineage traversal
(recursive CTE over the edges table), and AI-variance detection. The lexical matcher is the
deterministic **fallback** (D6); Phase 3 (P26) layers embedding-backed similarity ranking on
top of it — RAGi — used only when an embedder is available AND the graph carries vectors.
Ranking stays explainable: every match reports matched-on fields, semantic hits add
"semantic". The graph is libSQL (P25) behind the same connection facade.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Optional

from data.canonical import lookup_keys, normalize_name
from knowledge.atlatica.embedding import Embedder  # noqa: F401 (re-exported; injectable in tests)
from knowledge.atlatica.graph_store import connect, graph_ready  # noqa: F401 (re-exported)

_SEMANTIC_MIN_SCORE = 0.35  # cosine floor below which a semantic hit is noise


def ingested_at(conn) -> str:
    row = conn.execute("SELECT value FROM meta WHERE key='ingested_at'").fetchone()
    return row["value"] if row else "1970-01-01T00:00:00+00:00"


def _norm(s: str) -> str:
    """Case, spacing and hyphens never distinguish two concepts ("risk-weighted" / "risk weighted")."""
    return " ".join(s.lower().replace("-", " ").split())


def _names(term: str, q: str) -> bool:
    """``q`` names ``term`` as whole words, singular or plural: "expense" does not name "NSE" (P88)."""
    return bool(term) and re.search(rf"(?<!\w){re.escape(term)}s?(?!\w)", q) is not None


def _named_score(base: float, term: str) -> float:
    """A longer name is a more specific match: "Stressed NSE" outranks "NSE" when both are named.
    The bonus stays under 0.05, so it only ever orders matches of the same kind."""
    return base + min(len(term), 49) / 1000


def lexical_search(conn, q: str, limit: int = 10) -> list[dict[str, Any]]:
    """The deterministic lexical baseline (D6) — always available, no embeddings."""
    qn = _norm(q)
    if not qn:
        return []
    results: list[dict[str, Any]] = []
    for r in conn.execute("SELECT * FROM nodes").fetchall():
        name_n = _norm(r["name"])
        aliases = json.loads(r["aliases"]) if r["aliases"] else []
        alias_ns = [_norm(a) for a in aliases]
        definition = r["definition"] or ""
        matched, score = [], 0.0
        if name_n == qn:
            matched.append("name")
            score = max(score, 1.0)
        elif qn in name_n or _names(name_n, qn):
            matched.append("name")
            score = max(score, 0.7 if qn in name_n else _named_score(0.7, name_n))
        if qn in alias_ns:
            matched.append("alias")
            score = max(score, 0.9)
        elif any(qn in a or _names(a, qn) for a in alias_ns):
            matched.append("alias")
            named = [_named_score(0.6, a) for a in alias_ns if _names(a, qn)]
            score = max([score, 0.6, *named])
        if definition and qn in _norm(definition):
            matched.append("definition")
            score = max(score, 0.5)
        if matched:
            results.append({
                "concept_id": r["node_id"], "kind": r["kind"], "name": r["name"],
                "definition": r["definition"], "matched_on": matched, "score": round(score, 3),
                "source_ref": r["source_ref"],
            })
    # Deterministic order: score desc, then kind, then id.
    results.sort(key=lambda x: (-x["score"], x["kind"], x["concept_id"]))
    return results[:limit]


def _cosine(a: list[float], b: list[float]) -> float:
    # Mismatched dimensions mean the stored vector came from a different embedder than the query.
    # Score it 0.0 rather than comparing the overlap: a partial dot product is a meaningless
    # similarity that could still clear _SEMANTIC_MIN_SCORE and surface an unrelated concept.
    # Retrieval then degrades to the deterministic lexical baseline, which is the P26 contract.
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na and nb else 0.0


def semantic_search(conn, q: str, embedder: Embedder, limit: int = 10) -> list[dict[str, Any]]:
    """Similarity ranking over stored node vectors. Returns [] when unusable (→ fallback)."""
    if embedder is None:
        return []
    rows = conn.execute(
        "SELECT node_id, kind, name, definition, source_ref, embedding "
        "FROM nodes WHERE embedding IS NOT NULL"
    ).fetchall()
    if not rows:
        return []
    try:
        qvec = embedder([q])[0]
    except Exception:
        return []  # embedder unavailable at query time → lexical fallback (P26)
    scored = []
    for r in rows:
        sim = _cosine(qvec, json.loads(r["embedding"]))
        if sim >= _SEMANTIC_MIN_SCORE:
            scored.append({
                "concept_id": r["node_id"], "kind": r["kind"], "name": r["name"],
                "definition": r["definition"], "matched_on": ["semantic"],
                "score": round(sim, 3), "source_ref": r["source_ref"],
            })
    scored.sort(key=lambda x: (-x["score"], x["kind"], x["concept_id"]))
    return scored[:limit]


def search_concepts(conn, q: str, limit: int = 10,
                    embedder: Embedder = None) -> tuple[list[dict[str, Any]], str]:
    """RAGi search: semantic + lexical merged (max score per concept); lexical is the fallback.

    Returns (results, mode) where mode is "lexical" or "semantic+lexical" — additive
    explainability, no contract change for existing consumers.
    """
    lexical = lexical_search(conn, q, limit)
    semantic = semantic_search(conn, q, embedder, limit)
    if not semantic:
        return lexical, "lexical"
    merged: dict[str, dict[str, Any]] = {m["concept_id"]: dict(m) for m in lexical}
    for s in semantic:
        if s["concept_id"] in merged:
            m = merged[s["concept_id"]]
            m["matched_on"] = m["matched_on"] + ["semantic"]
            m["score"] = round(max(m["score"], s["score"]), 3)
        else:
            merged[s["concept_id"]] = s
    results = sorted(merged.values(), key=lambda x: (-x["score"], x["kind"], x["concept_id"]))
    return results[:limit], "semantic+lexical"


# ---- Phase 3 (WS2) + Phase 4 (WS2): AI Variance ----------------------------
_LOW_COMPLETENESS_THRESHOLD = 90.0
# Kinds expected to carry ownership; a blank owner on one of these is an anomaly. Nodes like
# Currency/System/BusinessLine/Entity/Domain legitimately may have no steward, so they are excluded
# (no false positives on clean new nodes — Phase 4 WS2 acceptance).
_OWNER_REQUIRED_KINDS = ("Attribute", "Document", "Desk")


def variance_flags(conn) -> list[dict[str, Any]]:
    """Metadata anomaly detection over the graph (all node kinds):
    STALE (data_quality), LOW_COMPLETENESS (attributes), MISSING_OWNER (owner-required kinds),
    ORPHAN_LINEAGE (a node whose domain reference does not resolve to a catalogued domain).
    Phase 4 (WS2) extends coverage to the enriched kinds (fx_feed / document / desk)."""
    domain_ids = {r["node_id"] for r in conn.execute(
        "SELECT node_id FROM nodes WHERE kind = 'Domain'").fetchall()}
    flags: list[dict[str, Any]] = []
    for r in conn.execute("SELECT * FROM nodes").fetchall():
        kind = r["kind"]
        if r["data_quality"] == "STALE":
            flags.append({"concept_id": r["node_id"], "name": r["name"], "flag": "STALE",
                          "detail": f"{kind} data quality is marked STALE."})
        if kind == "Attribute" and r["completeness_pct"] is not None \
                and r["completeness_pct"] < _LOW_COMPLETENESS_THRESHOLD:
            flags.append({"concept_id": r["node_id"], "name": r["name"], "flag": "LOW_COMPLETENESS",
                          "detail": f"Completeness {r['completeness_pct']}% is below "
                                    f"{_LOW_COMPLETENESS_THRESHOLD:g}%."})
        if kind in _OWNER_REQUIRED_KINDS and not r["owner"]:
            flags.append({"concept_id": r["node_id"], "name": r["name"], "flag": "MISSING_OWNER",
                          "detail": f"{kind} has no recorded owner."})
        if r["domain_id"] and r["domain_id"] not in domain_ids:
            flags.append({"concept_id": r["node_id"], "name": r["name"], "flag": "ORPHAN_LINEAGE",
                          "detail": f"Domain reference '{r['domain_id']}' does not resolve "
                                    "to a catalogued domain."})
    flags.sort(key=lambda f: (f["concept_id"], f["flag"]))
    return flags


def flags_for_concept(conn, concept_id: str) -> list[str]:
    return sorted({f["flag"] for f in variance_flags(conn) if f["concept_id"] == concept_id})


def resolve_entity(conn, name: str) -> dict[str, Any]:
    """Match ``name`` against each Entity's canonical lookup keys — its ID, its display name with
    and without the "(demo)" marker, and each alias (P79). The rule is the registry's own, so
    retrieval and the agents' ``resolve_counterparty`` tool cannot disagree about a name."""
    qn = normalize_name(name)
    matches: list[dict[str, Any]] = []
    for r in conn.execute("SELECT * FROM nodes WHERE kind='Entity'").fetchall():
        aliases = json.loads(r["aliases"]) if r["aliases"] else []
        if qn in lookup_keys(r["node_id"], r["name"], aliases):
            matches.append({"counterparty_id": r["node_id"], "display_name": r["name"]})
    matches.sort(key=lambda x: x["counterparty_id"])
    if not matches:
        return {"status": "NOT_FOUND", "entity": None, "candidates": []}
    if len(matches) == 1:
        return {"status": "RESOLVED", "entity": matches[0], "candidates": []}
    return {"status": "AMBIGUOUS", "entity": None, "candidates": matches}


def concept(conn, concept_id: str) -> Optional[dict[str, Any]]:
    r = conn.execute("SELECT * FROM nodes WHERE node_id = ?", (concept_id,)).fetchone()
    if r is None:
        return None
    domain_name = None
    if r["domain_id"]:
        d = conn.execute("SELECT name FROM nodes WHERE node_id = ?", (r["domain_id"],)).fetchone()
        domain_name = d["name"] if d else r["domain_id"]
    return {
        "concept_id": r["node_id"], "kind": r["kind"], "name": r["name"],
        "definition": r["definition"], "domain": domain_name, "owner": r["owner"],
        "data_quality": r["data_quality"],
        "physical_names": [r["physical_name"]] if r["physical_name"] else [],
        "source_ref": r["source_ref"],
    }


def lineage(conn, concept_id: str, direction: str, depth: int) -> list[dict[str, Any]]:
    """Depth-bounded traversal from a concept via a recursive CTE over edges.

    ``upstream`` follows stored edges forward (attribute → source system); ``downstream``
    follows them in reverse.
    """
    # Only follow true lineage relationships (exclude OWNED_BY / CONTAINS / OWNS structural edges).
    lineage_rels = "('SOURCED_FROM','DERIVED_FROM','USED_IN','REPORTED_IN')"
    if direction == "downstream":
        sql = f"""
        WITH RECURSIVE walk(src, dst, rel, transformation, seq, depth) AS (
            SELECT src, dst, rel, transformation, seq, 1 FROM edges WHERE dst = ? AND rel IN {lineage_rels}
            UNION ALL
            SELECT e.src, e.dst, e.rel, e.transformation, e.seq, w.depth + 1
            FROM edges e JOIN walk w ON e.dst = w.src WHERE w.depth < ? AND e.rel IN {lineage_rels}
        )
        SELECT dst AS from_node, src AS to_node, rel, transformation, depth FROM walk ORDER BY depth, seq
        """
    else:
        sql = f"""
        WITH RECURSIVE walk(src, dst, rel, transformation, seq, depth) AS (
            SELECT src, dst, rel, transformation, seq, 1 FROM edges WHERE src = ? AND rel IN {lineage_rels}
            UNION ALL
            SELECT e.src, e.dst, e.rel, e.transformation, e.seq, w.depth + 1
            FROM edges e JOIN walk w ON e.src = w.dst WHERE w.depth < ? AND e.rel IN {lineage_rels}
        )
        SELECT src AS from_node, dst AS to_node, rel, transformation, depth FROM walk ORDER BY depth, seq
        """
    rows = conn.execute(sql, (concept_id, depth)).fetchall()
    return [{"from_node": r["from_node"], "to_node": r["to_node"], "relationship": r["rel"],
             "transformation": r["transformation"] or "", "depth": r["depth"]} for r in rows]
