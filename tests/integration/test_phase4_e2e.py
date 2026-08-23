"""Phase 4 overall end-to-end acceptance (handoff §8a). Needs the full stack (`make dev-up`).

Ties the four workstreams together through the real running stack — the gateway tools (both
transports), the retrieval API, and the seed manifest — with no LLM. Skips cleanly if the stack
is down.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agents._runtime.gateway import StdioGatewayToolClient  # noqa: E402

GATEWAY = "http://127.0.0.1:8300"
RETRIEVAL = "http://127.0.0.1:8200"
MANIFEST = json.loads((ROOT / "data" / "seeds" / "_out" / "manifest.json").read_text())["scenarios"]


def _up() -> bool:
    try:
        return (httpx.get(f"{GATEWAY}/health", timeout=2).status_code == 200
                and httpx.get(f"{RETRIEVAL}/ready", timeout=2).status_code == 200)
    except httpx.HTTPError:
        return False


pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not _up(), reason="full stack not running; run `make dev-up`."),
]


def _invoke(tool: str, args: dict, agent: str | None = None) -> dict:
    r = httpx.post(f"{GATEWAY}/tools/{tool}/invoke",
                   json={"agent": agent, "arguments": args}, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_s15_cross_currency_through_gateway_reconciles():
    s15 = MANIFEST["S15"]["expected"]
    data = _invoke("credit_risk.get_nse",
                   {"counterparty_id": MANIFEST["S15"]["counterparty_id"], "as_of_date": "2026-07-01"})
    assert data["currency"] == s15["currency"] != "USD"
    assert data["nse_native"] == s15["nse_native"] and data["nse_usd"] == s15["nse_usd"]
    assert data["fx_rate_used"] == s15["fx_rate_used"]
    assert round(data["nse_native"] * data["fx_rate_used"], 2) == data["nse_usd"]  # exact


def test_s16_fx_driven_breach_flips_via_usd():
    s16 = MANIFEST["S16"]["expected"]
    cp = MANIFEST["S16"]["counterparty_id"]
    a = _invoke("credit_risk.get_nse", {"counterparty_id": cp, "as_of_date": s16["date_a"]["as_of_date"]})
    b = _invoke("credit_risk.get_nse", {"counterparty_id": cp, "as_of_date": s16["date_b"]["as_of_date"]})
    # Same native exposure both dates; USD utilization crosses 100% purely via the FX move.
    assert a["nse_native"] == b["nse_native"]
    assert a["utilization_pct"] < 100.0 < b["utilization_pct"]
    # Severity is code-derived from the USD figure (warn>85, breach>100).
    def flag(u): return "BREACH" if u > 100 else ("WARNING" if u > 85 else "NONE")
    assert flag(a["utilization_pct"]) == "WARNING" and flag(b["utilization_pct"]) == "BREACH"


def test_s17_lineage_chain_through_retrieval_api():
    s17 = MANIFEST["S17"]["expected"]
    r = httpx.get(f"{RETRIEVAL}/api/v1/lineage/ATTR-NSE",
                  params={"direction": "upstream", "depth": 8}, timeout=10)
    assert r.status_code == 200
    by_node = {e["to_node"]: e for e in r.json()["edges"]}
    for node in s17["fx_chain"]:
        assert node in by_node, f"missing FX chain node {node}"
    assert by_node[s17["fx_feed_node"]]["depth"] >= s17["min_depth"]
    # The owning desk + related document resolve through the same retrieval API.
    desk = httpx.get(f"{RETRIEVAL}/api/v1/concepts/{s17['owning_desk']['desk_id']}", timeout=10).json()
    assert desk["kind"] == "Desk"
    doc = httpx.get(f"{RETRIEVAL}/api/v1/concepts/{s17['related_document']['doc_id']}", timeout=10).json()
    assert doc["kind"] == "Document"


# One new-tool round-trip per domain, over BOTH transports, byte-identical payloads + same cid.
_PARITY_CASES = {
    "credit_risk.get_intraday": {"counterparty_id": "GS_001_NYC", "as_of_date": "2026-07-01"},
    "limits.get_limit_audit": {"counterparty_id": "GS_001_NYC"},
    "marina.get_desk_rwa": {"period": "2026-Q2"},
    "work.get_document": {"doc_id": "DOC-001"},
}


@pytest.mark.parametrize("tool,args", sorted(_PARITY_CASES.items()))
async def test_new_tool_http_stdio_parity(tool, args):
    cid = f"phase4-{tool}"
    stdio = StdioGatewayToolClient()
    stdio_inv = await stdio.invoke(tool, args, agent=None, correlation_id=cid)
    assert stdio_inv.ok, f"stdio {tool}: {stdio_inv.error_code}"
    async with httpx.AsyncClient(timeout=15) as client:
        http = await client.post(f"{GATEWAY}/tools/{tool}/invoke",
                                 json={"agent": None, "arguments": args, "correlation_id": cid})
    assert http.status_code == 200, http.text
    assert json.dumps(stdio_inv.data, sort_keys=True) == json.dumps(http.json()["data"], sort_keys=True)


async def test_s17_orchestrator_lineage_context_no_llm():
    """The orchestrator answers an S17 lineage question from Atlatica (chain + desk + document),
    with no LLM call and provenance tagged to atlatica."""
    from agents._runtime import make_gateway_client
    from agents._runtime.retrieval_client import RetrievalClient
    from agents.orchestrator.orchestrator import run_orchestrator

    class _NoLLM:
        class chat:
            class completions:
                @staticmethod
                def create(**k):
                    raise AssertionError("lineage-context path must not call the LLM")

    s17 = MANIFEST["S17"]["expected"]
    r = await run_orchestrator(
        question="Where does the FX rate used in NSE reporting come from, and which desk and "
                 "document cover it?",
        history=None, llm=_NoLLM(), model="scripted", correlation_id="t-s17-orch",
        gateway=make_gateway_client(), retrieval=RetrievalClient(),
    )
    assert r.status.value == "OK"
    assert {c.source_system for c in r.claims} == {"atlatica"}
    text = "\n".join(c.text for c in r.claims)
    assert s17["fx_feed_node"] in text and "FX Conversion" in text
    assert s17["owning_desk"]["desk_id"] in text
    assert s17["related_document"]["doc_id"] in text


def test_desk_rwa_rollups_sum_to_marina_totals_no_llm():
    """Grounding spot-check: desk RWA rows sum to the business-line totals and the period total."""
    data = _invoke("marina.get_desk_rwa", {"period": "2026-Q2"})
    assert round(sum(d["rwa_usd"] for d in data["items"]), 2) == data["total_rwa_usd"]
    assert round(sum(t["rwa_usd"] for t in data["business_line_totals"]), 2) == data["total_rwa_usd"]
    # And it reconciles to the marina RWA total for the same period.
    rwa = _invoke("marina.get_rwa", {"period": "2026-Q2"})
    assert data["total_rwa_usd"] == rwa["total_rwa_usd"]
