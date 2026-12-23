"""The lineage-context path states only what the retrieved chain contains (BUG-6, refactor plan T5.3).

Before T5.3 the lineage claim always ended with a sentence about the FX Conversion step and the FX
Rates Feed, whatever Atlatica returned — an ungrounded assertion (root rule 3). It is now emitted
only when both nodes are in the returned edges.

It also states only the lineage of the metric that was asked about (P88): a metric Atlatica does not
recognise is a limitation or a normal data turn, never the default metric's chain.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from chennai_platform.contracts import AgentResult, AgentStatus, ToolCallRecord

from agents.domain.tool_names import KnowledgeTool
from agents.orchestrator import fanout, lineage
from data.canonical import default_lineage_anchor
from tests._helpers import orchestrate_via, retrieval_models

pytestmark = pytest.mark.anyio

_QUESTION = "Where does the NSE figure come from?"
_FX_SENTENCE = "The FX rate is applied at the FX Conversion step and sourced from the FX Rates Feed."


_NSE_MATCH = {"concept_id": "ATTR-NSE", "kind": "Attribute", "name": "NSE", "definition": "d"}


class _Retrieval:
    """Finds the NSE attribute exactly when the question names it, as the real search does."""

    def __init__(self, edges):
        self._edges = edges
        self.lineage_calls: list[str] = []

    async def search_concepts(self, query):
        if "nse" in query.lower().split():
            return retrieval_models.search([_NSE_MATCH], query=query)
        return retrieval_models.search([], status="NOT_FOUND", query=query)

    async def lineage(self, concept_id, direction="upstream"):
        self.lineage_calls.append(concept_id)
        return retrieval_models.lineage(concept_id, self._edges, direction=direction)


def _edge(a, b):
    return {"from_node": a, "to_node": b, "relationship": "DERIVED_FROM", "transformation": "t"}


_NO_FX = [_edge("ATTR-NSE", "MadRisk Credit"), _edge("MadRisk Credit", "Netting Engine"),
          _edge("Netting Engine", "SLAM Feed")]
_WITH_FX = _NO_FX + [_edge("Netting Engine", "FX Conversion"), _edge("FX Conversion", "FX Rates Feed")]


async def test_no_fx_sentence_when_the_chain_has_no_fx_nodes():
    r = await lineage.lineage_context_reply(_QUESTION, _Retrieval(_NO_FX), "c")
    assert r is not None
    assert "SLAM Feed" in r.claims[0].text
    assert "FX" not in r.claims[0].text


async def test_fx_sentence_when_the_chain_contains_both_nodes():
    r = await lineage.lineage_context_reply(_QUESTION, _Retrieval(_WITH_FX), "c")
    assert r is not None
    assert r.claims[0].text.endswith(_FX_SENTENCE)


@pytest.mark.parametrize("question", [
    "Where does the FX rate come from?",
    "Trace where the exchange rates are sourced",
    "Which desk covers the FX conversion?",
])
async def test_an_fx_question_uses_the_canonical_anchor_because_its_chain_holds_the_fx_steps(question):
    retrieval = _Retrieval(_WITH_FX)
    r = await lineage.lineage_context_reply(question, retrieval, "c")
    assert retrieval.lineage_calls == [default_lineage_anchor()]
    assert r is not None and r.claims[0].text.endswith(_FX_SENTENCE)


# ---- a metric Atlatica does not recognise (P88) ------------------------------------------------

async def test_an_unrecognised_metric_is_a_limitation_not_another_metrics_lineage():
    retrieval = _Retrieval(_WITH_FX)
    r = await lineage.lineage_context_reply("Trace where the leverage ratio is sourced", retrieval, "c")
    assert retrieval.lineage_calls == []
    assert r is not None and r.status is AgentStatus.FAILED and r.claims == []
    assert len(r.limitations) == 1 and "Atlatica" in r.limitations[0]
    assert [(t.tool, t.ok) for t in r.tool_calls] == [(KnowledgeTool.SEARCH, False)]


@pytest.mark.parametrize("question", [
    "Where did the limit breach come from?",             # a specialist's keyword: its data answers it
    "Which desk is the largest?",                        # asks for a desk, not for an origin
    "Which document describes the release process?",
])
async def test_an_unrecognised_subject_a_specialist_can_answer_falls_through(question):
    retrieval, ledger = _Retrieval(_WITH_FX), []
    assert await lineage.lineage_context_reply(question, retrieval, "c", ledger) is None
    assert retrieval.lineage_calls == []
    assert [(t.tool, t.ok) for t in ledger] == [(KnowledgeTool.SEARCH, False)]


async def test_an_unreachable_atlatica_is_not_reported_as_an_unknown_metric():
    class _Down(_Retrieval):
        async def search_concepts(self, query):
            return None

    r = await lineage.lineage_context_reply("Trace where the leverage ratio is sourced", _Down([]), "c")
    assert r is None


# ---- the prelude ledger survives a fall-through to the specialists (P58, P70 follow-up) --------

class _FallThroughRetrieval(_Retrieval):
    """No lineage edges, and an alias that retrieval resolves itself."""

    def __init__(self):
        super().__init__([])

    async def resolve_entity(self, alias):
        return retrieval_models.resolve(alias, "RESOLVED",
                                        entity={"counterparty_id": "MGM_011_LON",
                                                "display_name": "Meridian Global Markets (demo)"})


_SPECIALIST_CALL = ToolCallRecord(agent="nse-stress", tool="credit_risk.get_nse",
                                  arguments={"counterparty_id": "GS_001_NYC"}, ok=True)


def _fake_specialist(monkeypatch):
    def fake_load(name):
        async def answer(request, ctx, guard=None):
            return AgentResult(agent=name, status=AgentStatus.OK, claims=[], warnings=[],
                               limitations=[], correlation_id=ctx.correlation_id, narrative="n",
                               tool_calls=[_SPECIALIST_CALL])
        return SimpleNamespace(answer=answer)

    monkeypatch.setattr(fanout, "load_agent_module", fake_load)


async def test_lineage_lookups_that_found_nothing_stay_in_the_ledger(monkeypatch):
    _fake_specialist(monkeypatch)
    r = await orchestrate_via(question="Where does Goldman's NSE come from?", llm=SimpleNamespace(),
                              model="m", correlation_id="c", gateway=SimpleNamespace(),
                              retrieval=_FallThroughRetrieval())
    assert [(t.tool, t.ok) for t in r.tool_calls] == [
        (KnowledgeTool.SEARCH, True), (KnowledgeTool.LINEAGE, False),
        # T7.3 (P74): the orchestrator resolves "Goldman" in code before fan-out, and records it.
        ("resolve_counterparty", True), ("credit_risk.get_nse", True)]


async def test_a_resolved_alias_lookup_stays_in_the_ledger(monkeypatch):
    _fake_specialist(monkeypatch)
    r = await orchestrate_via(question="What is Meridian's NSE?", llm=SimpleNamespace(),
                              model="m", correlation_id="c", gateway=SimpleNamespace(),
                              retrieval=_FallThroughRetrieval())
    assert [(t.tool, t.ok) for t in r.tool_calls] == [
        (KnowledgeTool.RESOLVE_ENTITY, True), ("credit_risk.get_nse", True)]
