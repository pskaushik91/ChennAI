"""The code-computed grounding checks (P60).

These replaced four LLM judgements. Each is asserted in BOTH directions, because a check that only
ever passes is indistinguishable from a check that is not wired up — and the whole reason for moving
them into code is that the answers must be facts, not opinions.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
from chennai_platform.contracts import (  # noqa: E402
    AgentResult,
    AgentStatus,
    Claim,
    DataQuality,
    ToolCallRecord,
)

from agents.evaluator import code_checks  # noqa: E402


def _claim(tool: str = "credit_risk.get_nse", **over) -> Claim:
    kw = dict(text="NSE is $2.1B", source_system="madrisk-credit", tool=tool,
              as_of_date="2026-07-01", data_quality=DataQuality.COMPLETE)
    kw.update(over)
    return Claim(**kw)


def _call(tool: str = "credit_risk.get_nse", ok: bool = True, **over) -> ToolCallRecord:
    kw = dict(agent="nse-stress", tool=tool, arguments={"counterparty_id": "GS_001_NYC"}, ok=ok)
    kw.update(over)
    return ToolCallRecord(**kw)


def _result(**over) -> AgentResult:
    kw = dict(agent="orchestrator", status=AgentStatus.OK, correlation_id="c1")
    kw.update(over)
    return AgentResult(**kw)


def _by_name(checks) -> dict:
    return {c.name: c for c in checks}


# --- tool_called ----------------------------------------------------------------------------

def test_tool_called_passes_and_names_the_tools():
    c = _by_name(code_checks(_result(tool_calls=[_call(), _call("limits.get_status")])))
    assert c["tool_called"].passed
    assert "credit_risk.get_nse" in c["tool_called"].detail
    assert "2 tool call(s)" in c["tool_called"].detail


def test_tool_called_fails_when_nothing_ran():
    c = _by_name(code_checks(_result()))
    assert not c["tool_called"].passed
    assert "no data" in c["tool_called"].detail.lower()


# --- entity_resolved ------------------------------------------------------------------------

def test_entity_resolved_passes_on_a_successful_resolution():
    c = _by_name(code_checks(_result(tool_calls=[_call("resolve_counterparty"), _call()])))
    assert c["entity_resolved"].passed


def test_entity_resolved_fails_when_resolution_ran_and_found_nothing():
    calls = [_call("resolve_counterparty", ok=False, error_code="ENTITY_NOT_FOUND")]
    c = _by_name(code_checks(_result(tool_calls=calls)))
    assert not c["entity_resolved"].passed


def test_entity_resolved_is_absent_when_no_entity_was_named():
    """Not every question names a counterparty; an absent check beats a failed one."""
    c = _by_name(code_checks(_result(tool_calls=[_call("credit_risk.list_counterparties")])))
    assert "entity_resolved" not in c


# --- claim_provenance -----------------------------------------------------------------------

def test_claim_provenance_passes_when_every_claim_is_attributed():
    c = _by_name(code_checks(_result(claims=[_claim(), _claim()], tool_calls=[_call()])))
    assert c["claim_provenance"].passed
    assert "All 2 claim(s)" in c["claim_provenance"].detail


def test_claim_provenance_fails_and_names_the_offender():
    bad = _claim(text="Utilization is 87%", as_of_date="")
    c = _by_name(code_checks(_result(claims=[_claim(), bad], tool_calls=[_call()])))
    assert not c["claim_provenance"].passed
    assert "Utilization is 87%" in c["claim_provenance"].detail


# --- claims_trace_to_recorded_calls ---------------------------------------------------------

def test_claims_tracing_fails_when_a_claim_cites_an_unrecorded_tool():
    """The ledger-completeness invariant, surfaced to the reader rather than only to CI."""
    c = _by_name(code_checks(_result(claims=[_claim("atlatica.lineage")], tool_calls=[_call()])))
    assert not c["claims_trace_to_recorded_calls"].passed
    assert "atlatica.lineage" in c["claims_trace_to_recorded_calls"].detail


def test_claims_tracing_passes_when_every_cited_tool_is_in_the_ledger():
    c = _by_name(code_checks(_result(claims=[_claim()], tool_calls=[_call()])))
    assert c["claims_trace_to_recorded_calls"].passed


# --- failures_acknowledged ------------------------------------------------------------------

def test_a_failed_tool_with_a_limitation_is_acknowledged():
    r = _result(tool_calls=[_call(), _call("limits.get_status", ok=False,
                                          error_code="UPSTREAM_UNAVAILABLE")],
                limitations=["The limmon specialist could not be reached."])
    c = _by_name(code_checks(r))
    assert c["failures_acknowledged"].passed
    assert "UPSTREAM_UNAVAILABLE" in c["failures_acknowledged"].detail


def test_a_failed_tool_with_no_limitation_is_flagged():
    """Silence about a failure is the dishonest case root rule 3 exists to prevent."""
    r = _result(tool_calls=[_call("limits.get_status", ok=False)], limitations=[])
    c = _by_name(code_checks(r))
    assert not c["failures_acknowledged"].passed
    assert "no limitation" in c["failures_acknowledged"].detail


def test_a_clean_turn_reports_no_failures():
    c = _by_name(code_checks(_result(tool_calls=[_call()])))
    assert c["no_tool_failures"].passed
    assert "failures_acknowledged" not in c


# --- the checks are facts, so they bound the verdict ----------------------------------------

@pytest.mark.anyio
async def test_a_failed_code_check_caps_the_verdict_even_if_the_model_says_grounded():
    from types import SimpleNamespace

    from agents.evaluator import evaluate_grounding

    class _Optimist:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._c))

        async def _c(self, **kw):
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content='{"arguments_match_question":true,"detail":"d","reason":"all good"}'))])

    r = _result(claims=[_claim()], tool_calls=[_call("limits.get_status", ok=False)],
                limitations=[])
    v = await evaluate_grounding(question="q", result=r, llm=_Optimist(), model="m")
    assert v.status.value == "PARTIALLY_GROUNDED"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_a_failed_calculate_does_not_demand_a_limitation():
    """Observed live: one bad arithmetic expression, retried successfully, produced a false FAIL.
    A failed `calculate` loses no figure — the model simply rewrites it."""
    r = _result(tool_calls=[_call(), _call("calculate", ok=False, error_code="CALC_ERROR",
                                          agent="nse-stress")],
                limitations=[])
    c = _by_name(code_checks(r))
    assert "failures_acknowledged" not in c
    assert c["no_tool_failures"].passed
    assert "calculate" in c["no_tool_failures"].detail


def test_a_failed_knowledge_lookup_does_not_demand_a_limitation():
    """Atlatica is context, not data (root rule 5): losing it costs no figure."""
    r = _result(tool_calls=[_call(), ToolCallRecord(agent="orchestrator", tool="atlatica.search",
                                                   kind="knowledge", arguments={}, ok=False,
                                                   error_code="RETRIEVAL_NO_RESULT")],
                limitations=[])
    c = _by_name(code_checks(r))
    assert "failures_acknowledged" not in c
    assert c["no_tool_failures"].passed


def test_a_failed_gateway_call_still_demands_a_limitation():
    """The case that matters is unchanged: a data lookup failed, so a figure IS missing."""
    r = _result(tool_calls=[_call("limits.get_status", ok=False)], limitations=[])
    c = _by_name(code_checks(r))
    assert not c["failures_acknowledged"].passed
