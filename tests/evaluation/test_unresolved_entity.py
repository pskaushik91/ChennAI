"""A specialist that cannot identify the entity must SAY so (P52 follow-up).

The evaluation suite surfaced this on its first live run. Asked "What is <X>'s NSE utilization,
and what is its limit status?" with a name the resolver does not know, `limmon` returned
``AgentStatus.OK`` with **zero claims and zero limitations** — while `nse-stress`, which can fall
back to ``credit_risk.list_counterparties``, answered normally. The orchestrator then produced a
confident answer with a "Limit status" section derived entirely from MadRisk's utilization
threshold, and nothing anywhere told the reader that the limits system had never been consulted.

Root rule 3 requires the limitation be reported. The cause was narrow: a failed
``resolve_counterparty`` returned early in ``_execute_tool_call`` without recording an invocation,
so ``build_standard_result`` could not distinguish "tried and could not identify the entity" from
"was never asked a data question" and returned the greeting-shaped ``OK, [], [], []``.

**Dependency-free** — no seeds, no stack, no model. Part of the `make eval-fast` scope.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "evaluation"))

from doubles import EvalLLM, FakeGateway, envelope  # noqa: E402
from recording import EvalTrace  # noqa: E402

from agents._runtime import RegistryResolver  # noqa: E402
from agents.load import load_agent_module  # noqa: E402
from agents.orchestrator.orchestrator import run_orchestrator  # noqa: E402

pytestmark = pytest.mark.anyio

# The display name, NOT the alias. Per D10 the seeds are fictional entities whose aliases are the
# familiar business names, and only the alias resolves: "Goldman Sachs" -> GS_001_NYC, while
# "Golden State Securities" is NOT_FOUND. That asymmetry is what exposed the defect.
UNRESOLVABLE = "Golden State Securities"

_CANNED = {
    "credit_risk.get_nse": envelope(
        "madrisk-credit", counterparty_id="GS_001_NYC",
        display_name="Golden State Securities (demo)", nse_usd=2373000000.0,
        limit_usd=2728000000.0, utilization_pct=86.9868, collateral_usd=350000000.0,
        currency="USD",
    ),
    "limits.get_status": envelope(
        "lms", counterparty_id="GS_001_NYC",
        limits=[{"limit_id": "LMS-GS_001_NYC-ENT", "limit_level": "ENTITY",
                 "limit_usd": 2728000000.0, "utilized_usd": 2373000000.0,
                 "utilization_pct": 86.9868, "breach_status": "WARNING", "limit_type": "HARD"}],
    ),
}


def test_the_fixture_name_really_is_unresolvable():
    """Guards the premise. If the seeds ever gain this alias, the tests below prove nothing."""
    assert RegistryResolver().resolve(UNRESOLVABLE).counterparty_id is None


async def _answer_with_failed_resolution(agent_name: str, tool_plan):
    """Run one specialist whose only tool call is a resolution that cannot succeed."""
    module = load_agent_module(agent_name)
    return await module.answer(
        question=f"What is {UNRESOLVABLE}'s limit status?",
        history=None,
        llm=EvalLLM(tool_plan={agent_name: tool_plan}),
        model="none", correlation_id="unresolved", gateway=FakeGateway(_CANNED),
        resolver=RegistryResolver(), memory_context=None,
    )


async def test_specialist_reports_a_limitation_when_the_entity_never_resolves():
    result = await _answer_with_failed_resolution(
        "limmon", [("resolve_counterparty", {"name": UNRESOLVABLE})],
    )
    assert result.claims == [], "nothing was grounded, so there must be no claims"
    assert result.status.value == "FAILED", (
        f"a specialist that identified nothing must not report OK (got {result.status.value})"
    )
    assert result.limitations, "the turn grounded nothing and said nothing about it"
    text = " ".join(result.limitations)
    assert UNRESOLVABLE in text, f"the limitation does not name what failed to resolve: {text!r}"
    assert "LimMon" in text, f"the limitation does not name the system with no data: {text!r}"


async def test_the_limitation_stays_friendly_and_actionable():
    """Rule 9: never a blunt refusal. It must tell the user how to get an answer."""
    result = await _answer_with_failed_resolution(
        "limmon", [("resolve_counterparty", {"name": UNRESOLVABLE})],
    )
    text = " ".join(result.limitations).lower()
    assert "counterparty id" in text or "alias" in text, (
        f"limitation gives the user no way forward: {text!r}"
    )


async def test_recovery_after_a_failed_resolution_still_succeeds():
    """The fix must not punish an agent that recovers.

    ``nse-stress`` answers an unresolvable display name by listing counterparties and continuing.
    That path grounds data, so it must still be OK with claims — the new branch runs only when
    nothing was grounded at all.
    """
    result = await _answer_with_failed_resolution(
        "nse-stress",
        [("resolve_counterparty", {"name": UNRESOLVABLE}),
         ("credit_risk.get_nse", {"counterparty_id": "GS_001_NYC"})],
    )
    assert result.status.value == "OK", f"recovery was penalised: {result.limitations}"
    assert result.claims, "the recovered tool call grounded nothing"


async def test_an_off_topic_turn_is_still_a_plain_ok():
    """The greeting/off-topic path must be untouched: no tool attempted, no limitation invented."""
    module = load_agent_module("limmon")
    result = await module.answer(
        question="hello, what can you do?", history=None, llm=EvalLLM(), model="none",
        correlation_id="offtopic", gateway=FakeGateway(_CANNED), resolver=RegistryResolver(),
        memory_context=None,
    )
    assert result.status.value == "OK"
    assert result.claims == [] and result.limitations == []


async def test_cross_domain_turn_degrades_to_partial_instead_of_looking_complete():
    """The end-to-end symptom: the orchestrator must not present a whole answer as sound.

    This is the behaviour that actually misled a reader — a "Limit status" section assembled from
    MadRisk alone, with LimMon silently absent.
    """
    trace = EvalTrace()
    result = await run_orchestrator(
        question=f"What is {UNRESOLVABLE}'s NSE utilization, and what is its limit status?",
        history=None,
        llm=EvalLLM(
            route_agents=["nse-stress", "limmon"],
            tool_plan={
                "nse-stress": [("credit_risk.get_nse", {"counterparty_id": "GS_001_NYC"})],
                "limmon": [("resolve_counterparty", {"name": UNRESOLVABLE})],
            },
        ),
        model="none", correlation_id="unresolved-xd", gateway=FakeGateway(_CANNED),
        resolver=RegistryResolver(), retrieval=None, memory_context=None,
        progress=trace.progress, guard_factory=trace.guard_factory,
    )

    assert trace.tools_for("limmon") == [], "limmon grounded nothing, by construction"
    assert result.status.value == "PARTIAL", (
        f"a turn missing a whole domain reported {result.status.value}; the reader cannot tell "
        f"LimMon was never consulted"
    )
    assert any("LimMon" in lim for lim in result.limitations), (
        f"nothing tells the reader the limits system contributed nothing: {result.limitations}"
    )
