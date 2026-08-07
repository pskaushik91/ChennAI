"""Sub-agent routing and tool-selection evaluation (P52).

**Dependency-free by design** — no seeds, no stack, no model, no ``skipif``. This is the other
half of what the Stop hook runs.

What it can and cannot prove is worth stating plainly. With a scripted LLM the *model's* choices
are dictated by the test, so nothing here measures routing or tool-selection *quality*. What it
does measure is everything around that choice: that the deterministic keyword table sends a
cross-domain question to the right specialists, that the fan-out actually runs them, that each
one's recorded grounding is attributed to it, and that no agent can reach a tool outside its
registry scope. Measuring the model's own choices is ``scripts/eval_live.py``'s job.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "evaluation"))

from doubles import EvalLLM, FakeGateway, envelope  # noqa: E402
from grading import assert_routing, assert_tools_in_scope, assert_tools_used  # noqa: E402
from recording import EvalTrace  # noqa: E402
from scenarios import SCENARIOS  # noqa: E402

from agents._runtime import RegistryResolver  # noqa: E402
from agents.load import load_agent_module  # noqa: E402
from agents.orchestrator.orchestrator import classify, run_orchestrator  # noqa: E402

pytestmark = pytest.mark.anyio

_ALL_AGENTS = ["nse-stress", "limmon", "jira", "capital-rwa", "gsst-hvar", "release-notes"]

# Canned upstream results for every tool the three cross-domain scenarios touch. Values are
# plausible but arbitrary: this tier grades routing, attribution and scope, not figures. Grading
# figures needs REAL tool output and lives in test_cross_domain.py.
_CANNED: dict[str, dict] = {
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
    "marina.get_rwa": envelope("marina", period="2026-Q2", total_rwa_usd=41000000000.0,
                               categories=[{"category": "CREDIT", "rwa_usd": 30000000000.0}]),
    "marina.get_gsst": envelope("marina", period="2026-Q2", scenario_id="SCN-RATE-300BP",
                                stressed_pnl_usd=-1250000000.0),
    "work.get_releases": envelope("work-management",
                                  releases=[{"release_id": "REL-2026.05", "issues": ["CHEN-700"]}]),
    "work.get_issues": envelope("work-management",
                                issues=[{"key": "CHEN-741", "is_blocker": True,
                                         "blocker_reason": "awaiting upstream feed"}]),
}

# One tool call per specialist, matching each scenario's expected_tools.
_PLANS: dict[str, dict[str, list[tuple[str, dict]]]] = {
    "S7": {
        "nse-stress": [("credit_risk.get_nse", {"counterparty_id": "GS_001_NYC"})],
        "limmon": [("limits.get_status", {"counterparty_id": "GS_001_NYC"})],
    },
    "S8": {
        "capital-rwa": [("marina.get_rwa", {"period": "2026-Q2"})],
        "gsst-hvar": [("marina.get_gsst", {"period": "2026-Q2"})],
    },
    "S9": {
        "release-notes": [("work.get_releases", {})],
        "jira": [("work.get_issues", {})],
    },
}


# ---------------------------------------------------------------------------
# Deterministic routing (no model involved at all)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
def test_keyword_routing_selects_the_expected_specialists(scenario_id):
    """The keyword table alone sends each cross-domain question to exactly the right agents.

    Worth asserting on its own: `classify` is the fast path, and when it returns a single agent
    the LLM router is never consulted at all (P15/P28), so this table IS the routing decision for
    most turns.
    """
    scenario = SCENARIOS[scenario_id]
    assert_routing(classify(scenario.question), scenario.expected_agents)


# ---------------------------------------------------------------------------
# Scope conformance — agent spec vs. the gateway registry
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("agent_name", _ALL_AGENTS)
def test_agent_requests_only_tools_its_registry_scope_grants(agent_name):
    """Every tool in ``build_spec()`` is one the gateway would actually let this agent call.

    The two sides are maintained separately — the agent asks, the gateway decides — so they can
    drift. `make gen` publishes both into the tool catalogue but does not assert they agree at
    the level of an individual grant.
    """
    spec = load_agent_module(agent_name).build_spec()
    assert_tools_in_scope([(agent_name, tool) for tool in spec.gateway_tool_names])


async def test_gateway_denies_a_tool_outside_the_agents_scope():
    """The scope guard is real, not decorative — proven against the actual registry."""
    gateway = FakeGateway(_CANNED)
    denied = await gateway.invoke("credit_risk.get_nse", {"counterparty_id": "GS_001_NYC"},
                                  agent="jira", correlation_id="scope")
    assert denied.ok is False and denied.error_code == "SCOPE_DENIED"
    allowed = await gateway.invoke("credit_risk.get_nse", {"counterparty_id": "GS_001_NYC"},
                                   agent="nse-stress", correlation_id="scope")
    assert allowed.ok is True


# ---------------------------------------------------------------------------
# Fan-out: the specialists really run, and their grounding is attributed
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
async def test_cross_domain_fan_out_runs_and_attributes_each_specialist(scenario_id):
    scenario = SCENARIOS[scenario_id]
    plan = _PLANS[scenario_id]
    trace = EvalTrace()
    gateway = FakeGateway(_CANNED)

    await run_orchestrator(
        question=scenario.question, history=None,
        llm=EvalLLM(route_agents=list(scenario.expected_agents), tool_plan=plan),
        model="none", correlation_id=f"eval-{scenario_id}", gateway=gateway,
        resolver=RegistryResolver(), retrieval=None, memory_context=None,
        progress=trace.progress, guard_factory=trace.guard_factory,
    )

    assert_routing(trace.agents_run, scenario.expected_agents)
    assert_tools_used(trace.tools_used, scenario.expected_tools)
    assert_tools_in_scope(trace.agent_tool_pairs)

    # Attribution: each specialist's grounding is recorded against THAT specialist, not pooled.
    # This is what `ChatResponse` cannot tell you — `tools_used` there is a flat set with the
    # agent already erased.
    for agent, tools in plan.items():
        assert trace.tools_for(agent) == [name for name, _args in tools], (
            f"{agent}'s grounded tools were mis-attributed: {trace.tools_for(agent)}"
        )

    # Every specialist finished; a silent timeout or exception would surface here as a status.
    assert {a for a, _s in trace.finished} == set(scenario.expected_agents)


async def test_a_failing_specialist_does_not_discard_the_others_grounding():
    """P45 isolation, graded: one dead tool must not erase the other specialist's evidence."""
    scenario = SCENARIOS["S7"]
    trace = EvalTrace()
    # limits.get_status is absent from the canned set → UPSTREAM_UNAVAILABLE for limmon only.
    gateway = FakeGateway({"credit_risk.get_nse": _CANNED["credit_risk.get_nse"]})

    await run_orchestrator(
        question=scenario.question, history=None,
        llm=EvalLLM(route_agents=list(scenario.expected_agents), tool_plan=_PLANS["S7"]),
        model="none", correlation_id="eval-S7-partial", gateway=gateway,
        resolver=RegistryResolver(), retrieval=None, memory_context=None,
        progress=trace.progress, guard_factory=trace.guard_factory,
    )

    assert trace.tools_for("nse-stress") == ["credit_risk.get_nse"]
    assert trace.tools_for("limmon") == []  # nothing grounded, and nothing invented
