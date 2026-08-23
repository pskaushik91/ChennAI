"""Atlatica knowledge enrichment in the orchestrator (LLM-callable knowledge tools, orchestrator-only).

Proves, with deterministic LLM doubles and a fake retrieval client (no stack, no live model):
  - the knowledge-tool dispatch is None-safe and trims retrieval payloads;
  - single-domain answers weave in Atlatica context while preserving the specialist's figures, and
    credit Atlatica in provenance;
  - cross-domain synthesis enriches likewise;
  - the data-quality anomaly tool is available but only exercised when the model chooses it;
  - with retrieval absent, both paths behave exactly as before (no enrichment, no extra provenance).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from chennai_platform.contracts import AgentResult, AgentStatus, Claim, DataQuality  # noqa: E402

from agents._runtime import RegistryResolver  # noqa: E402
from agents.orchestrator import knowledge_tools  # noqa: E402
from agents.orchestrator import orchestrator as orch  # noqa: E402

pytestmark = pytest.mark.anyio


# ---- Fakes ------------------------------------------------------------------

class FakeRetrieval:
    """Stands in for RetrievalClient: canned, deterministic knowledge-graph responses."""

    async def resolve_entity(self, name):
        return None  # no alias resolution needed in these tests

    async def search_concepts(self, q):
        return {"status": "OK", "as_of_date": "2026-07-01", "items": [
            {"concept_id": "ATTR-NSE", "kind": "Attribute", "name": "NSE",
             "definition": "Net Settlement Exposure — netted counterparty exposure."}]}

    async def concept_detail(self, concept_id):
        return {"concept_id": concept_id, "name": "NSE", "kind": "Attribute",
                "definition": "Net Settlement Exposure.", "domain": "Credit Risk",
                "owner": "Credit Risk Steward", "attribute_data_quality": "COMPLETE",
                "physical_names": ["nse_usd"], "as_of_date": "2026-07-01"}

    async def lineage(self, concept_id, direction="upstream"):
        return {"concept_id": concept_id, "direction": direction, "as_of_date": "2026-07-01",
                "edges": [
                    {"from_node": "ATTR-NSE", "to_node": "SYS-NETTING", "relationship": "DERIVED_FROM",
                     "transformation": "netting", "depth": 1},
                    {"from_node": "SYS-NETTING", "to_node": "FEED-SLAM", "relationship": "SOURCED_FROM",
                     "transformation": "feed", "depth": 2}]}

    async def variance(self):
        return {"total": 1, "as_of_date": "2026-07-01", "items": [
            {"concept_id": "ATTR-HVAR", "name": "HVAR", "flag": "STALE",
             "detail": "Last refreshed beyond the freshness window."}]}


def _tc(cid, name, args):
    return SimpleNamespace(id=cid, type="function",
                           function=SimpleNamespace(name=name, arguments=json.dumps(args)))


def _msg(content=None, tool_calls=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls)


class ScriptedLLM:
    """Pops one scripted assistant message per create() call."""

    def __init__(self, script):
        self._script = list(script)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self.calls = 0

    async def _create(self, **kwargs):
        self.calls += 1
        msg = self._script.pop(0) if self._script else _msg(content="fallback")
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _nse_result():
    return AgentResult(
        agent="nse-stress", status=AgentStatus.OK,
        claims=[Claim(text="Goldman NSE is $2.37B (utilization 88.4%) as of 2026-07-01.",
                      value=2.37, unit="USD", source_system="madrisk-credit",
                      tool="credit_risk.get_nse", as_of_date="2026-07-01",
                      data_quality=DataQuality.COMPLETE)],
        warnings=[], limitations=[], correlation_id="c",
        narrative="Goldman NSE is $2.37B (utilization 88.4%) as of 2026-07-01 — WARNING band.")


# ---- dispatch (None-safe + trimming) ----------------------------------------

async def test_dispatch_none_safe_without_retrieval():
    out = await knowledge_tools.dispatch("atlatica_search_concepts", {"query": "NSE"}, None)
    assert out["available"] is False and "note" in out


async def test_dispatch_none_safe_when_retrieval_returns_none():
    class Down(FakeRetrieval):
        async def search_concepts(self, q):
            return None
    out = await knowledge_tools.dispatch("atlatica_search_concepts", {"query": "NSE"}, Down())
    assert out["available"] is False


async def test_dispatch_trims_search_and_lineage():
    s = await knowledge_tools.dispatch("atlatica_search_concepts", {"query": "NSE"}, FakeRetrieval())
    assert s["available"] and s["items"][0]["concept_id"] == "ATTR-NSE"
    lin = await knowledge_tools.dispatch("atlatica_get_lineage", {"concept_id": "ATTR-NSE"}, FakeRetrieval())
    assert lin["available"] and len(lin["edges"]) == 2 and lin["edges"][0]["from"] == "ATTR-NSE"


# ---- single-domain enrichment -----------------------------------------------

async def test_enrich_single_preserves_figures_and_credits_atlatica():
    """Model calls the search tool, then returns an answer that keeps the figure verbatim."""
    llm = ScriptedLLM([
        _msg(tool_calls=[_tc("c1", "atlatica_search_concepts", {"query": "NSE"})]),
        _msg(content="Goldman NSE is $2.37B (utilization 88.4%) as of 2026-07-01 — WARNING band. "
                     "NSE is Net Settlement Exposure (netted counterparty exposure)."),
    ])
    narrative, prov = await orch._enrich_single(llm, "m", "Goldman NSE utilization?", _nse_result(),
                                          FakeRetrieval())
    assert "$2.37B" in narrative and "Net Settlement Exposure" in narrative
    assert len(prov) == 1
    assert prov[0].source_system == "atlatica" and prov[0].tool == "atlatica.search"
    assert prov[0].value is None  # context, never a live figure


async def test_enrich_single_noop_when_model_adds_nothing():
    llm = ScriptedLLM([_msg(content="Goldman NSE is $2.37B — WARNING band.")])
    narrative, prov = await orch._enrich_single(llm, "m", "Goldman NSE?", _nse_result(), FakeRetrieval())
    assert narrative == "Goldman NSE is $2.37B — WARNING band."
    assert prov == []
    assert llm.calls == 1  # no tool round-trip


async def test_single_domain_flow_enriches_through_run_orchestrator():
    """End-to-end (fake specialist + fake retrieval): the single answer gains an Atlatica claim."""
    def fake_load(name):
        async def answer(question, history, llm, model, correlation_id, gateway=None, resolver=None,
                   memory_context=None, **kw):
            return _nse_result()
        return SimpleNamespace(answer=answer)

    llm = ScriptedLLM([
        _msg(tool_calls=[_tc("c1", "atlatica_get_lineage", {"concept_id": "ATTR-NSE"})]),
        _msg(content="Goldman NSE is $2.37B — WARNING band. It derives from the SLAM feed via netting."),
    ])
    import pytest as _pytest
    monkeypatch = _pytest.MonkeyPatch()
    monkeypatch.setattr(orch, "load_agent_module", fake_load)
    try:
        r = await orch.run_orchestrator(
            question="Why is our aggregate NSE utilization elevated?", history=None, llm=llm,
            model="m", correlation_id="c", gateway=SimpleNamespace(), resolver=RegistryResolver(),
            retrieval=FakeRetrieval(),
        )
    finally:
        monkeypatch.undo()
    assert r.agent == "orchestrator"
    assert "$2.37B" in (r.narrative or "")
    atlatica = [c for c in r.claims if c.source_system == "atlatica"]
    assert len(atlatica) == 1 and atlatica[0].tool == "atlatica.lineage"
    # The original grounded figure claim is still present, untouched.
    assert any(c.source_system == "madrisk-credit" and c.value == 2.37 for c in r.claims)


async def test_single_domain_unchanged_when_retrieval_absent():
    """retrieval=None → pure pass-through: specialist narrative kept, no Atlatica provenance, no
    extra LLM call for enrichment."""
    def fake_load(name):
        async def answer(**kw):
            return _nse_result()
        return SimpleNamespace(answer=answer)

    class Boom:  # would raise if enrichment tried to call the model
        def __getattr__(self, _):
            raise AssertionError("no LLM call expected when retrieval is absent")

    import pytest as _pytest
    monkeypatch = _pytest.MonkeyPatch()
    monkeypatch.setattr(orch, "load_agent_module", fake_load)
    try:
        r = await orch.run_orchestrator(
            question="Why is our aggregate NSE utilization elevated?", history=None, llm=Boom(),
            model="m", correlation_id="c", gateway=SimpleNamespace(), resolver=RegistryResolver(),
            retrieval=None,
        )
    finally:
        monkeypatch.undo()
    assert r.agent == "orchestrator"
    assert r.narrative == _nse_result().narrative
    assert all(c.source_system != "atlatica" for c in r.claims)


# ---- cross-domain synthesis enrichment --------------------------------------

def _cross_results():
    return [
        AgentResult(agent="nse-stress", status=AgentStatus.OK,
                    claims=[Claim(text="NSE is $2.37B as of 2026-07-01.", value=2.37, unit="USD",
                                  source_system="madrisk-credit", tool="credit_risk.get_nse",
                                  as_of_date="2026-07-01", data_quality=DataQuality.COMPLETE)],
                    warnings=[], limitations=[], correlation_id="c", narrative="nse section"),
        AgentResult(agent="limmon", status=AgentStatus.OK,
                    claims=[Claim(text="Sub-limit at 92% as of 2026-07-01.", value=92.0, unit="%",
                                  source_system="lms", tool="limits.get_status",
                                  as_of_date="2026-07-01", data_quality=DataQuality.COMPLETE)],
                    warnings=[], limitations=[], correlation_id="c", narrative="lms section"),
    ]


async def test_synthesize_cross_domain_enriches_with_atlatica():
    llm = ScriptedLLM([
        _msg(tool_calls=[_tc("c1", "atlatica_search_concepts", {"query": "NSE"})]),
        _msg(content="NSE is $2.37B and the sub-limit is at 92%. NSE = Net Settlement Exposure."),
    ])
    narrative, prov = await orch._synthesize(llm, "m", "NSE and limits?", _cross_results(), FakeRetrieval())
    assert "$2.37B" in narrative and "92%" in narrative
    assert len(prov) == 1 and prov[0].source_system == "atlatica"


async def test_synthesize_no_tools_when_retrieval_absent():
    """retrieval=None → single completion, no tools offered (unchanged cross-domain behaviour)."""
    llm = ScriptedLLM([_msg(content="NSE is $2.37B and the sub-limit is at 92%.")])
    narrative, prov = await orch._synthesize(llm, "m", "NSE and limits?", _cross_results(), None)
    assert narrative == "NSE is $2.37B and the sub-limit is at 92%."
    assert prov == [] and llm.calls == 1


async def test_anomaly_tool_available_and_reports_flags():
    """When the model chooses the anomaly tool (user asked about data quality), variance flags
    surface in provenance."""
    llm = ScriptedLLM([
        _msg(tool_calls=[_tc("c1", "atlatica_data_quality_anomalies", {})]),
        _msg(content="Goldman NSE is $2.37B. Note: HVAR metadata is flagged STALE."),
    ])
    narrative, prov = await orch._enrich_single(
        llm, "m", "Any data-quality anomalies with these figures?", _nse_result(), FakeRetrieval())
    assert "STALE" in narrative
    assert len(prov) == 1 and prov[0].tool == "atlatica.variance"
    assert "HVAR" in prov[0].text
