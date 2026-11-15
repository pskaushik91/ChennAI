"""Entities are resolved in code, once, before fan-out (refactor plan T7.3, R-41, P74).

The orchestrator resolves every unambiguous counterparty named in the question, records each as a
``resolve_counterparty`` ledger entry, and hands the canonical IDs to the specialists on
``TurnRequest.resolved_entities``. A resolution is identity, never grounded data: it must not satisfy
the tool-first guard.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from chennai_platform.contracts import AgentResult, AgentStatus
from chennai_platform.contracts.retrieval import ResolvedEntity

from agents._runtime import RegistryResolver, ToolFirstGuard
from agents._runtime.gateway import ToolInvocation
from agents.load import load_agent_module
from agents.orchestrator import fanout
from tests._helpers import make_ctx, make_request, orchestrate_via

pytestmark = pytest.mark.anyio

_GS = ResolvedEntity(counterparty_id="GS_001_NYC", display_name="Golden State Securities (demo)")


def test_find_resolved_matches_whole_words_only():
    r = RegistryResolver()
    assert r.find_resolved("What did the GSST scenario show?") == []
    assert r.find_resolved("Is our Goldman Sachs exposure within limits?") == [("Goldman Sachs", "GS_001_NYC")]
    assert r.find_resolved("Compare GS and Deutsche Bank") == [("GS", "GS_001_NYC"),
                                                               ("Deutsche Bank", "DB_002_FRA")]
    assert r.find_resolved("NSE for BNP_008_PAR?") == [("BNP_008_PAR", "BNP_008_PAR")]


def test_ambiguous_aliases_are_never_pre_resolved():
    r = RegistryResolver()
    ambiguous = [alias for alias, _ in r.find_ambiguous("morgan meridian")]
    assert ambiguous, "fixture: the registry has ambiguous aliases"
    assert r.find_resolved(" ".join(ambiguous)) == []


async def test_specialists_receive_canonical_ids_and_the_ledger_records_them(monkeypatch):
    seen: list = []

    def fake_load(name):
        async def answer(request, ctx, guard=None):
            seen.append(dict(request.resolved_entities))
            return AgentResult(agent=name, status=AgentStatus.OK, correlation_id=ctx.correlation_id,
                               narrative="n")
        return SimpleNamespace(answer=answer)

    monkeypatch.setattr(fanout, "load_agent_module", fake_load)
    r = await orchestrate_via(question="What is Goldman Sachs's NSE utilization?", llm=SimpleNamespace(),
                              model="m", correlation_id="c", gateway=SimpleNamespace())
    assert seen == [{"Goldman Sachs": _GS}]
    assert [(t.agent, t.tool, t.kind, t.arguments, t.ok) for t in r.tool_calls] == [
        ("orchestrator", "resolve_counterparty", "runtime", {"name": "Goldman Sachs"}, True)]


class _CapturingLLM:
    """Answers without a tool call and records the messages it was sent."""

    def __init__(self) -> None:
        self.messages: list[list[dict]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kw):
        self.messages.append(kw["messages"])
        msg = SimpleNamespace(content="Utilization is 87%.", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


class _NoTools:
    async def list_tools(self, agent=None):
        return []

    async def invoke(self, *a, **k):
        return ToolInvocation(tool="x", ok=False, error_code="UPSTREAM_UNAVAILABLE")


async def test_the_specialist_is_told_and_the_guard_is_not_satisfied():
    llm = _CapturingLLM()
    request = make_request("What is Goldman Sachs's utilization?").with_resolved({"Goldman Sachs": _GS})
    guard = ToolFirstGuard()
    result = await load_agent_module("nse-stress").answer(
        request, make_ctx(llm=llm, model="m", gateway=_NoTools()), guard)
    system = llm.messages[0][0]["content"]
    assert "RESOLVED ENTITIES" in system and "'Goldman Sachs' = GS_001_NYC" in system
    # No data tool ran, so nothing is grounded — a seeded resolution is not a tool result.
    assert result.claims == [] and guard.all_successes() == {}
    assert result.tool_calls == []  # the specialist itself called nothing


# ---- grounding-review regressions (P74) -------------------------------------------------------

def test_a_code_resolution_alone_does_not_pass_tool_called():
    """A specialist that answered in prose after only the orchestrator's code resolution fetched
    nothing: the audit must not call that grounded."""
    from chennai_platform.contracts import ToolCallRecord

    from agents.evaluator.checks import code_checks

    seed = ToolCallRecord(agent="orchestrator", tool="resolve_counterparty", kind="runtime",
                          arguments={"name": "Goldman Sachs"}, ok=True)
    only_seed = AgentResult(agent="orchestrator", status=AgentStatus.OK, correlation_id="c",
                            narrative="Utilization is 87%.", tool_calls=[seed])
    check = next(c for c in code_checks(only_seed) if c.name == "tool_called")
    assert not check.passed
    fetched = ToolCallRecord(agent="nse-stress", tool="credit_risk.get_nse", ok=True)
    with_data = only_seed.model_copy(update={"tool_calls": [seed, fetched]})
    assert next(c for c in code_checks(with_data) if c.name == "tool_called").passed


def test_narration_names_only_entities_whose_rows_were_fetched():
    from agents._runtime.narration import Grounding, _messages

    barc = ResolvedEntity(counterparty_id="BARC_003_LON", display_name="Barrow Capital (demo)")
    spec = load_agent_module("nse-stress").build_spec()
    grounding = Grounding(data={"credit_risk.get_nse": {"counterparty_id": "GS_001_NYC"}},
                          resolutions={"Goldman Sachs": _GS, "Barclays": barc}, warnings=[])
    user = _messages(spec, make_request("Goldman or Barclays?"), grounding)[1]["content"]
    assert "GS_001_NYC" in user.split("Complete grounded data")[0]
    assert "BARC_003_LON" not in user


def test_short_aliases_match_their_exact_case_only():
    r = RegistryResolver()
    assert r.find_resolved("which db does the rwa figure come from?") == []
    assert r.find_resolved("pim data quality") == []
    assert r.find_resolved("PIM exposure?") == [("PIM", "PIM_014_LAX")]
