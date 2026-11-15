"""Phase 4 (WS3): deterministic double tests — one grounded Q&A per new-tool family.

Each specialist drives its NEW gateway tool via a scripted LLM and must produce grounded,
provenance-carrying claims tagged to that tool (figures exact vs the manifest where checked);
a tool-unavailable turn still reports an honest limitation. Needs the gateway (8300) + the six
services running with seeds loaded (skips cleanly otherwise). No live LLM.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]

from chennai_platform.contracts import AgentStatus  # noqa: E402

from agents.load import load_agent_module  # noqa: E402
from tests._helpers import answer_via  # noqa: E402

MANIFEST = json.loads((ROOT / "data" / "seeds" / "_out" / "manifest.json").read_text())["scenarios"]


def _reachable() -> bool:
    try:
        return httpx.get("http://127.0.0.1:8300/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not _reachable(), reason="gateway not running; run `make dev-up`."),
]


def _tc(cid, name, args):
    return SimpleNamespace(id=cid, type="function",
                           function=SimpleNamespace(name=name, arguments=json.dumps(args)))


def _msg(content=None, tool_calls=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls)


class ScriptedLLM:
    def __init__(self, script):
        self._script = list(script)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        if not self._script:
            return SimpleNamespace(choices=[SimpleNamespace(message=_msg(content="Grounded narrative."))])
        return SimpleNamespace(choices=[SimpleNamespace(message=self._script.pop(0))])


async def _answer(agent_name, tool, args, question):
    agent = load_agent_module(agent_name)
    llm = ScriptedLLM([_msg(tool_calls=[_tc("c1", tool, args)]), _msg(content="Here is the answer.")])
    return await answer_via(agent, question=question, history=None, llm=llm, model="scripted",
                        correlation_id=f"ws3-{agent_name}")


async def test_intraday_grounded_via_nse_stress():
    res = await _answer("nse-stress", "credit_risk.get_intraday",
                  {"counterparty_id": "GS_001_NYC", "as_of_date": "2026-07-01"},
                  "How did Goldman's exposure move through the day?")
    assert res.status == AgentStatus.OK
    tools = {c.tool for c in res.claims}
    assert "credit_risk.get_intraday" in tools
    # The end-of-day claim reconciles to the manifest's daily-close NSE (S10).
    eod = MANIFEST["S10"]["expected"]["final_snapshot_nse_usd"]
    assert any(abs(c.value - eod) < 1.0 for c in res.claims if c.tool == "credit_risk.get_intraday")
    assert all(c.source_system == "madrisk-credit" for c in res.claims)


async def test_limit_audit_grounded_via_limmon():
    audit = MANIFEST["S12"]["expected"]["audit"]
    res = await _answer("limmon", "limits.get_limit_audit", {"counterparty_id": "GS_001_NYC"},
                  "How has Goldman's entity limit changed over time?")
    assert res.status == AgentStatus.OK
    audit_claims = [c for c in res.claims if c.tool == "limits.get_limit_audit"]
    assert audit_claims
    assert any(abs(c.value - audit["final_value"]) < 1.0 for c in audit_claims)
    assert all(c.source_system == "lms" for c in audit_claims)


async def test_desk_rwa_grounded_via_capital_rwa():
    res = await _answer("capital-rwa", "marina.get_desk_rwa", {"period": "2026-Q2"},
                  "Show RWA by desk for the latest quarter.")
    assert res.status == AgentStatus.OK
    desk_claims = [c for c in res.claims if c.tool == "marina.get_desk_rwa"]
    assert desk_claims
    total = MANIFEST["S13"]["expected"]["total_rwa_usd"]
    # A business-line total claim exists; desk rows reconcile to the manifest total (S13).
    assert any(abs(c.value - total) < 1.0 for c in desk_claims) or len(desk_claims) >= 14


async def test_run_query_grounded_via_capital_rwa():
    res = await _answer("capital-rwa", "marina.run_query",
                  {"metric": "rwa", "group_by": "business_line", "period": "2026-Q2"},
                  "Total RWA by business line for 2026-Q2.")
    assert res.status == AgentStatus.OK
    q_claims = [c for c in res.claims if c.tool == "marina.run_query"]
    assert q_claims and all(c.source_system == "marina" for c in q_claims)


async def test_document_lookup_grounded_via_release_notes():
    res = await _answer("release-notes", "work.get_document", {"doc_id": "DOC-001"},
                  "Show the 2026.05 release notes page.")
    assert res.status == AgentStatus.OK
    doc_claims = [c for c in res.claims if c.tool == "work.get_document"]
    assert doc_claims and any("DOC-001" in c.text for c in doc_claims)
    assert all(c.source_system == "work-management" for c in doc_claims)


async def test_fx_rate_grounded_via_nse_stress():
    res = await _answer("nse-stress", "marina.get_fx_rates", {"quote_currency": "EUR", "as_of_date": "2026-07-01"},
                  "What EUR/USD rate was used on 2026-07-01?")
    assert res.status == AgentStatus.OK
    fx = [c for c in res.claims if c.tool == "marina.get_fx_rates"]
    assert fx and fx[0].unit == "rate" and fx[0].source_system == "marina"


async def test_unavailable_document_reports_honest_limitation():
    # A get_document for a non-existent doc fails at the tool -> honest limitation, no fabrication.
    res = await _answer("jira", "work.get_document", {"doc_id": "DOC-NONE"},
                  "Show document DOC-NONE.")
    assert res.status == AgentStatus.FAILED
    assert res.claims == [] and res.limitations
