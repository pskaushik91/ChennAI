"""Atlatica ingestion round-trip + retrieval behaviour, self-contained via TestClient.

Ingests the atlas-lineage REST export into a temp libSQL graph (P25), then exercises
retrieval: concept search (S5), the three resolution outcomes (F2), the NSE lineage chain,
incremental≡full ingestion (P27), RAGi semantic search with a deterministic stub embedder
and the lexical fallback (P26), and AI-variance detection (V1). No running stack, no LLM,
no network embeddings (use_default_embedder=False everywhere).
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

import atlas_app.main as atlas_main  # noqa: E402
from atlas_app import db as atlas_db  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from data.canonical import load_registry  # noqa: E402
from knowledge.atlatica.graph_store import NODE_COLUMNS, connect  # noqa: E402
from knowledge.atlatica.ingestion import ingest as ing  # noqa: E402
from knowledge.atlatica.retrieval import store as ret_store  # noqa: E402

pytestmark = pytest.mark.skipif(not atlas_db.db_ready(), reason="atlas-lineage not seeded; run `make seeds`.")


def _fetch():
    atlas = TestClient(atlas_main.app)

    def fetch(path, params):
        r = atlas.get(path, params=params)
        r.raise_for_status()
        return r.json()

    return fetch


def _graph_dump(path: Path) -> tuple[list, list]:
    conn = connect(path)
    try:
        nodes = sorted(tuple(r[c] for c in NODE_COLUMNS)
                       for r in conn.execute(f"SELECT {', '.join(NODE_COLUMNS)} FROM nodes").fetchall())
        edges = sorted(tuple(r[c] for c in ("src", "dst", "rel", "transformation", "seq"))
                       for r in conn.execute("SELECT src, dst, rel, transformation, seq FROM edges").fetchall())
        return nodes, edges
    finally:
        conn.close()


@pytest.fixture(scope="module")
def retrieval_client(tmp_path_factory):
    graph = tmp_path_factory.mktemp("atlatica") / "graph.db"
    import os
    os.environ["ATLATICA_GRAPH_DB"] = str(graph)
    fetch = _fetch()

    counts_full = ing.ingest(fetch=fetch, db_path=graph, full=True, use_default_embedder=False)
    counts_delta = ing.ingest(fetch=fetch, db_path=graph, use_default_embedder=False)
    # Idempotent delta re-run is a no-op with identical logical counts (P27).
    assert counts_delta["nodes"] == counts_full["nodes"]
    assert counts_delta["edges"] == counts_full["edges"]
    assert counts_delta["upserted"] == 0 and counts_delta["deleted"] == 0
    assert counts_delta["edges_added"] == 0 and counts_delta["edges_removed"] == 0

    # The graph path is read per connection (P66), so the app module needs no re-import.
    ret_main = importlib.import_module("knowledge.atlatica.retrieval.main")
    app = ret_main.create_app(use_default_embedder=False)
    return TestClient(app), counts_full, graph


def test_ingest_counts_nonzero(retrieval_client):
    _, counts, _ = retrieval_client
    assert counts["nodes"] > 0 and counts["edges"] > 0


def test_incremental_equivalent_to_full_rebuild(retrieval_client, tmp_path):
    """P27: a delta-updated graph is content-identical to a from-scratch full rebuild."""
    _, _, graph = retrieval_client
    fetch = _fetch()
    fresh = tmp_path / "fresh.db"
    ing.ingest(fetch=fetch, db_path=fresh, full=True, use_default_embedder=False)
    assert _graph_dump(graph) == _graph_dump(fresh)


def test_ready_true(retrieval_client):
    client, _, _ = retrieval_client
    assert client.get("/ready").json()["ready"] is True


def test_search_nse_returns_definition(retrieval_client):
    client, _, _ = retrieval_client
    body = client.get("/api/v1/concepts/search", params={"q": "NSE"}).json()
    assert body["status"] == "OK"
    assert body["search_mode"] == "lexical"  # deterministic fallback when embeddings are off
    top = body["items"][0]
    assert top["concept_id"] == "ATTR-NSE" and "name" in top["matched_on"]
    assert body["provenance"]["ingested_at"]


def _top_attribute(client, q: str) -> str | None:
    items = client.get("/api/v1/concepts/search", params={"q": q}).json()["items"]
    return next((m["concept_id"] for m in items if m["kind"] == "Attribute"), None)


@pytest.mark.parametrize("q,expected", [
    ("risk-weighted assets", "ATTR-RWA"),
    ("Where do risk weighted assets come from?", "ATTR-RWA"),
    ("Where does potential future exposure come from?", "ATTR-PFE"),
    ("Where does the value at risk figure come from?", "ATTR-HVAR"),
    ("Where does VaR come from?", "ATTR-HVAR"),
    ("Where does net stress exposure come from?", "ATTR-NSE"),
])
def test_a_metric_is_found_by_its_synonym(retrieval_client, q, expected):
    """P88: synonyms are seeded in atlas-lineage and matched lexically, with embeddings off."""
    client, _, _ = retrieval_client
    assert _top_attribute(client, q) == expected


@pytest.mark.parametrize("q", [
    "Where does the expense figure come from?",        # contains the letters "nse"
    "Where does the variance come from?",              # contains the letters "var"
    "Trace where the leverage ratio is sourced",
])
def test_a_metric_name_inside_another_word_is_not_a_match(retrieval_client, q):
    client, _, _ = retrieval_client
    assert _top_attribute(client, q) is None


@pytest.mark.parametrize("q,expected", [
    ("Where does Stressed NSE come from?", "ATTR-STRESSED-NSE"),
    ("Where does stressed net stress exposure come from?", "ATTR-STRESSED-NSE"),
    ("Where does desk RWA come from?", "ATTR-DESK-RWA"),
    ("Where do the credit limits come from?", "ATTR-LIMIT"),
])
def test_the_most_specific_metric_named_wins(retrieval_client, q, expected):
    client, _, _ = retrieval_client
    assert _top_attribute(client, q) == expected


def test_resolve_outcomes(retrieval_client):
    client, _, _ = retrieval_client
    r = client.get("/api/v1/entities/resolve", params={"name": "Goldman"}).json()
    assert r["status"] == "RESOLVED" and r["entity"]["counterparty_id"] == "GS_001_NYC"
    a = client.get("/api/v1/entities/resolve", params={"name": "Meridian"}).json()
    assert a["status"] == "AMBIGUOUS" and len(a["candidates"]) >= 2
    n = client.get("/api/v1/entities/resolve", params={"name": "Nonesuch Bank"}).json()
    assert n["status"] == "NOT_FOUND"


def test_a_printed_name_resolves_without_its_demo_marker(retrieval_client):
    """P79: the name the app prints, with or without "(demo)", is the entity."""
    client, _, _ = retrieval_client
    for name in ("Golden State Securities", "Golden State Securities (demo)",
                 "Northwind Manufacturing", "northwind manufacturing (DEMO)"):
        r = client.get("/api/v1/entities/resolve", params={"name": name}).json()
        assert r["status"] == "RESOLVED", f"{name!r} -> {r['status']}"
    shared = client.get("/api/v1/entities/resolve", params={"name": "Acme Holdings"}).json()
    assert shared["status"] == "AMBIGUOUS" and len(shared["candidates"]) == 2


def test_retrieval_and_the_registry_resolver_agree_on_every_name(retrieval_client):
    """P21 says the two resolution paths agree; P79 makes that true and this keeps it true.

    Every string that can identify a counterparty — its ID in either case, its display name and
    each alias, with and without the "(demo)" marker — must get the same outcome from the registry
    resolver (the ``resolve_counterparty`` runtime tool) and from Atlatica retrieval.
    """
    client, _, _ = retrieval_client
    registry = load_registry()
    disagreements = []
    for cp in registry.counterparties:
        cid, display = cp["counterparty_id"], cp["display_name"]
        named = (display, *cp["aliases"])
        for name in (cid, cid.lower(), *named, *(n.removesuffix(" (demo)") for n in named)):
            ours = registry.resolve(name)
            theirs = client.get("/api/v1/entities/resolve", params={"name": name}).json()
            their_id = (theirs["entity"] or {}).get("counterparty_id")
            their_candidates = sorted(c["counterparty_id"] for c in theirs["candidates"])
            if (ours.status.upper(), ours.counterparty_id, sorted(ours.candidates or [])) != (
                    theirs["status"], their_id, their_candidates):
                disagreements.append((name, ours.status, theirs["status"]))
    assert not disagreements, f"registry vs Atlatica: {disagreements[:10]}"


def test_nse_lineage_chain(retrieval_client):
    client, _, _ = retrieval_client
    body = client.get("/api/v1/lineage/ATTR-NSE", params={"direction": "upstream"}).json()
    chain = [e["to_node"] for e in body["edges"]]
    # The classic exposure chain is intact; Phase 4 (WS2) adds the FX conversion branch off Netting.
    for node in ("MadRisk Credit", "Netting Engine", "Risk Engine", "SLAM Feed"):
        assert node in chain
    assert chain.index("MadRisk Credit") < chain.index("Netting Engine") < chain.index("Risk Engine")


def test_concept_detail_and_notfound(retrieval_client):
    client, _, _ = retrieval_client
    d = client.get("/api/v1/concepts/ATTR-NSE").json()
    assert d["name"] == "NSE" and d["owner"]
    assert d["variance_flags"] == []  # clean concept carries no flags
    assert client.get("/api/v1/concepts/DOES-NOT-EXIST").status_code == 404


# ---- Phase 3 (WS2): AI Variance --------------------------------------------

def test_variance_surfaces_seeded_anomalies(retrieval_client):
    client, _, _ = retrieval_client
    body = client.get("/api/v1/variance").json()
    flags = {(f["concept_id"], f["flag"]) for f in body["items"]}
    assert ("ATTR-HVAR", "STALE") in flags                 # F3 stale attribute
    assert ("ATTR-MTM", "LOW_COMPLETENESS") in flags        # V1 low-completeness seed
    assert ("ATTR-DESK-RWA", "MISSING_OWNER") in flags      # V1 missing-owner seed
    assert ("ATTR-XVA", "ORPHAN_LINEAGE") in flags          # V1 orphan-domain seed
    assert body["total"] == len(body["items"]) >= 4


def test_variance_flags_on_concept_detail(retrieval_client):
    client, _, _ = retrieval_client
    d = client.get("/api/v1/concepts/ATTR-HVAR").json()
    assert "STALE" in d["variance_flags"]


# ---- Phase 4 (WS2): enriched universe + S17 + V2 ---------------------------
import json as _json  # noqa: E402

ROOT_MANIFEST = ROOT / "data" / "seeds" / "_out" / "manifest.json"


def _man(sid: str) -> dict:
    return _json.loads(ROOT_MANIFEST.read_text())["scenarios"][sid]


def test_enriched_node_kinds_present(retrieval_client):
    """Every WS2 node kind is ingested and searchable through the unchanged retrieval API."""
    client, _, graph = retrieval_client
    conn = connect(graph)
    try:
        kinds = {r["kind"] for r in conn.execute("SELECT DISTINCT kind FROM nodes").fetchall()}
    finally:
        conn.close()
    assert {"Desk", "Document", "Currency", "FxFeed", "BusinessLine", "Concept"} <= kinds


def test_search_new_types_via_alias_and_title(retrieval_client):
    client, _, _ = retrieval_client
    # Currency by code, desk by short code, document by title — all through lexical search.
    eur = client.get("/api/v1/concepts/search", params={"q": "EUR"}).json()
    assert any(m["concept_id"] == "CCY-EUR" for m in eur["items"])
    desk = client.get("/api/v1/concepts/search", params={"q": "FX Rates Feed"}).json()
    assert any(m["kind"] == "FxFeed" for m in desk["items"])


def test_s17_fx_lineage_chain_and_context(retrieval_client):
    """S17: NSE upstream lineage reaches the FX Rates Feed (≥4 hops); desk + document cover it."""
    client, _, _ = retrieval_client
    s17 = _man("S17")["expected"]
    body = client.get("/api/v1/lineage/ATTR-NSE", params={"direction": "upstream", "depth": 8}).json()
    by_node = {e["to_node"]: e for e in body["edges"]}
    for node in s17["fx_chain"]:
        assert node in by_node, f"missing FX chain node {node}"
    assert by_node[s17["fx_feed_node"]]["depth"] >= s17["min_depth"]
    # The owning desk resolves and is linked to FX Conversion; the runbook document exists.
    desk = client.get(f"/api/v1/concepts/{s17['owning_desk']['desk_id']}").json()
    assert desk["kind"] == "Desk" and desk["name"] == s17["owning_desk"]["name"]
    doc = client.get(f"/api/v1/concepts/{s17['related_document']['doc_id']}").json()
    assert doc["kind"] == "Document" and doc["name"] == s17["related_document"]["title"]


def test_variance_v2_over_new_types(retrieval_client):
    """V2: anomalies over fx_feed / document / desk are surfaced; V1 stays intact; clean nodes clean."""
    client, _, _ = retrieval_client
    body = client.get("/api/v1/variance").json()
    flags = {(f["concept_id"], f["flag"]) for f in body["items"]}
    for a in _man("V2")["expected"]["anomalies"]:
        assert (a["concept_id"], a["kind"]) in flags, f"missing V2 anomaly {a}"
    # V1 still present.
    assert ("ATTR-HVAR", "STALE") in flags and ("ATTR-XVA", "ORPHAN_LINEAGE") in flags
    # No false positive on a clean new node (a currency has an owner + resolves).
    assert not any(c == "CCY-USD" for c, _ in flags)


def test_semantic_recall_over_new_concepts(retrieval_client, tmp_path_factory):
    """P26 over WS2: a paraphrase with no shared tokens ranks the FX-feed concept via embeddings."""
    graph = tmp_path_factory.mktemp("atlatica-ws2sem") / "graph.db"
    fetch = _fetch()
    fx_text = ("FX Rates Feed. Daily FX mid-rate feed (USD per quote currency) used to convert "
               "booking-currency exposures to USD for reporting.")
    vectors = {fx_text: [0.0, 0.0, 1.0], "which system supplies the exchange rates": [0.05, 0.0, 0.97]}

    def emb(texts):
        return [vectors.get(t, [0.0, 0.9, 0.0]) for t in texts]

    ing.ingest(fetch=fetch, db_path=graph, full=True, embedder=emb, use_default_embedder=False)
    import os
    old = os.environ.get("ATLATICA_GRAPH_DB")
    os.environ["ATLATICA_GRAPH_DB"] = str(graph)
    try:
        ret_main = importlib.import_module("knowledge.atlatica.retrieval.main")
        app = ret_main.create_app(embedder=emb, use_default_embedder=False)
        body = TestClient(app).get("/api/v1/concepts/search",
                                   params={"q": "which system supplies the exchange rates"}).json()
        assert body["search_mode"] == "semantic+lexical"
        assert body["items"][0]["concept_id"] == "FX Rates Feed"
    finally:
        if old is not None:
            os.environ["ATLATICA_GRAPH_DB"] = old


# ---- Phase 3 (WS2): RAGi semantic search (deterministic stub embedder) ------

# A tiny deterministic "embedding space": each known phrase maps to a fixed vector, so
# paraphrases land near their concept while sharing no tokens with it (lexical misses).
_VECTORS = {
    "RWA. Risk-Weighted Assets by category (credit, market, operational) under Basel III.": [1.0, 0.0, 0.0],
    "how risky is our weighted asset base": [0.96, 0.1, 0.0],
    "NSE. Net Stress Exposure: counterparty exposure after netting agreements and posted collateral, under stress.": [0.0, 1.0, 0.0],
    "what do we stand to lose to a trading partner": [0.05, 0.94, 0.1],
}


def _stub_embedder(texts: list[str]) -> list[list[float]]:
    out = []
    for t in texts:
        if t in _VECTORS:
            out.append(_VECTORS[t])
        else:
            # Unknown texts land far from every concept (orthogonal-ish deterministic hash).
            h = abs(hash(t)) % 97 / 97.0
            out.append([0.0, 0.0, 0.1 + h])
    return out


@pytest.fixture(scope="module")
def semantic_client(retrieval_client, tmp_path_factory):
    """A second graph ingested WITH the stub embedder + an app that queries with it."""
    _, _, _ = retrieval_client
    graph = tmp_path_factory.mktemp("atlatica-sem") / "graph.db"
    fetch = _fetch()
    ing.ingest(fetch=fetch, db_path=graph, full=True, embedder=_stub_embedder,
               use_default_embedder=False)
    import os
    old = os.environ.get("ATLATICA_GRAPH_DB")
    os.environ["ATLATICA_GRAPH_DB"] = str(graph)
    ret_main = importlib.import_module("knowledge.atlatica.retrieval.main")
    app = ret_main.create_app(embedder=_stub_embedder, use_default_embedder=False)
    yield TestClient(app)
    if old is not None:
        os.environ["ATLATICA_GRAPH_DB"] = old


def test_semantic_beats_lexical_on_paraphrase(semantic_client):
    """P26: a paraphrase sharing no tokens with the concept ranks it #1 semantically,
    while the lexical baseline alone cannot find it."""
    q = "how risky is our weighted asset base"
    body = semantic_client.get("/api/v1/concepts/search", params={"q": q}).json()
    assert body["search_mode"] == "semantic+lexical"
    assert body["items"], "semantic search returned nothing"
    assert body["items"][0]["concept_id"] == "ATTR-RWA"
    assert "semantic" in body["items"][0]["matched_on"]
    # Lexical alone misses ATTR-RWA for this paraphrase (proves semantic added recall).
    conn = ret_store.connect()
    try:
        lexical_only = ret_store.lexical_search(conn, q)
    finally:
        conn.close()
    assert all(m["concept_id"] != "ATTR-RWA" for m in lexical_only)


def test_semantic_counterparty_paraphrase(semantic_client):
    q = "what do we stand to lose to a trading partner"
    body = semantic_client.get("/api/v1/concepts/search", params={"q": q}).json()
    assert body["items"][0]["concept_id"] == "ATTR-NSE"


def test_lexical_fallback_when_embedder_errors(semantic_client, retrieval_client):
    """P26: an erroring embedder at query time falls back to deterministic lexical."""
    def broken(texts):
        raise RuntimeError("embedding endpoint down")

    conn = ret_store.connect()
    try:
        results, mode = ret_store.search_concepts(conn, "NSE", embedder=broken)
    finally:
        conn.close()
    assert mode == "lexical"
    assert results and results[0]["concept_id"] == "ATTR-NSE"
