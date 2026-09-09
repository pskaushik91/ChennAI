"""S7–S9 cross-domain evaluation against REAL tool output (P52).

``docs/scenarios.md`` has defined S7, S8 and S9 since Phase 2, the seed generator emits a manifest
entry for each, and ``agents/CLAUDE.md`` claimed "orchestrator end-to-end tests (S7–S9 cross-domain
traceability)". No test referenced any of them. This is that test.

Unlike ``test_routing.py``, this tier calls the **real gateway** and grades the figures: the
whitelist corpus is the actual tool payloads recorded through the P52 guard seam, plus the
scenario's manifest entry — never a value hard-coded here (``tests/CLAUDE.md``).

Needs seeds + a running stack, so it uses the established ``needs_stack`` skipif and is NOT part
of ``make eval-fast`` / the Stop hook: a suite that can silently skip must never be the thing
guarding a commit.
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "evaluation"))

from doubles import EvalLLM  # noqa: E402
from grading import (  # noqa: E402
    NumericWhitelist,
    assert_routing,
    assert_source_systems,
    assert_tools_in_scope,
    assert_tools_used,
)
from recording import EvalTrace  # noqa: E402
from scenarios import (  # noqa: E402
    SCENARIOS,
    manifest_available,
    manifest_entry,
    manifest_source_systems,
)

from agents._runtime import RegistryResolver  # noqa: E402
from agents._runtime.gateway import GatewayToolClient  # noqa: E402
from agents.orchestrator.orchestrator import run_orchestrator  # noqa: E402


def _stack_up() -> bool:
    try:
        return (httpx.get("http://127.0.0.1:8101/health", timeout=2.0).status_code == 200
                and httpx.get("http://127.0.0.1:8300/health", timeout=2.0).status_code == 200)
    except httpx.HTTPError:
        return False


pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not manifest_available(), reason="seeds not generated; run `make seeds`."),
    pytest.mark.skipif(not _stack_up(), reason="stack not running; run `make dev-up`."),
]


def _counterparty() -> str:
    return manifest_entry("S7")["counterparty_id"]


def _period() -> str:
    return manifest_entry("S8")["to_period"]


def _plans() -> dict[str, dict[str, list[tuple[str, dict]]]]:
    """Tool calls per scenario, with arguments taken from the manifest, never literals."""
    cp, period = _counterparty(), _period()
    return {
        "S7": {
            "nse-stress": [("credit_risk.get_nse", {"counterparty_id": cp})],
            "limmon": [("limits.get_status", {"counterparty_id": cp})],
        },
        "S8": {
            "capital-rwa": [("marina.get_rwa", {"period": period})],
            "gsst-hvar": [("marina.get_gsst", {"period": period})],
        },
        "S9": {
            "release-notes": [("work.get_releases", {})],
            "jira": [("work.get_issues", {})],
        },
    }


async def _run(scenario_id: str) -> tuple[EvalTrace, object]:
    scenario = SCENARIOS[scenario_id]
    trace = EvalTrace()
    result = await run_orchestrator(
        question=scenario.question, history=None,
        llm=EvalLLM(route_agents=list(scenario.expected_agents),
                    tool_plan=_plans()[scenario_id]),
        model="none", correlation_id=f"eval-xd-{scenario_id}",
        gateway=GatewayToolClient(), resolver=RegistryResolver(), retrieval=None,
        memory_context=None, progress=trace.progress, guard_factory=trace.guard_factory,
    )
    return trace, result


# ---------------------------------------------------------------------------
# The scenario table must not drift from the manifest
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
def test_scenarios_agree_with_manifest(scenario_id):
    """Where the manifest declares ``source_systems``, the scenario table must match it exactly.

    S7 and S8 declare it; S9 does not, and the table fills that gap. Without this check the two
    could disagree silently — which is precisely how the docs came to claim coverage that did not
    exist.
    """
    declared = manifest_source_systems(scenario_id)
    if declared is None:
        pytest.skip(f"{scenario_id} carries no source_systems in the manifest")
    assert sorted(declared) == sorted(SCENARIOS[scenario_id].expected_source_systems)


# ---------------------------------------------------------------------------
# Routing, tools, source systems, and the numeric whitelist — on real data
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
async def test_cross_domain_routes_calls_and_grounds(scenario_id):
    scenario = SCENARIOS[scenario_id]
    trace, result = await _run(scenario_id)

    assert_routing(trace.agents_run, scenario.expected_agents)
    assert_tools_used(trace.tools_used, scenario.expected_tools)
    assert_tools_in_scope(trace.agent_tool_pairs)

    # Real payloads came back from the real systems, and carry the right provenance.
    assert trace.payloads(), "no tool payloads recorded — nothing was grounded"
    returned = {p.get("source_system") for p in trace.payloads()}
    assert_source_systems(returned, scenario.expected_source_systems)


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
async def test_every_claim_is_traceable_to_its_source_system(scenario_id):
    """S7–S9's stated invariant: every claim traceable to its source system."""
    scenario = SCENARIOS[scenario_id]
    _trace, result = await _run(scenario_id)

    assert result.claims, f"{scenario_id} produced no grounded claims"
    for claim in result.claims:
        assert claim.source_system, f"claim without a source system: {claim.text!r}"
        assert claim.tool, f"claim without tool provenance: {claim.text!r}"
        assert claim.as_of_date, f"claim without an as-of date: {claim.text!r}"
    assert_source_systems({c.source_system for c in result.claims},
                          scenario.expected_source_systems)


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
async def test_no_claim_states_an_ungrounded_figure(scenario_id):
    """The numeric-claim whitelist, applied to the code-built claims.

    Claims are assembled in code from tool payloads (P14), so every figure in them must trace
    back. Grading them separately from the narrative matters: a whitelist failure here means the
    *claim builder* invented something, which would be a far deeper defect than a model
    embellishing prose.
    """
    trace, result = await _run(scenario_id)

    whitelist = NumericWhitelist().add_all(trace.payloads())
    whitelist.add(manifest_entry(scenario_id).get("expected", {}))
    assert whitelist.size > 0, "empty whitelist — the check would pass vacuously"

    offenders: dict[str, list[str]] = {}
    for claim in result.claims:
        unmatched = whitelist.unmatched(claim.text)
        if unmatched:
            offenders[claim.text] = unmatched
    assert not offenders, f"{scenario_id} claims contain ungrounded figures: {offenders}"


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
async def test_whitelist_is_not_vacuous_on_real_data(scenario_id):
    """Negative control on a REAL corpus — the one that actually matters.

    A real turn grounds hundreds of values and every string the systems returned, so the whitelist
    is far more permissive here than against the canned payloads in ``test_grading_unit.py``. If
    a large corpus grounds anything at all, the check above passes vacuously and proves nothing.
    Feed it figures nobody returned and require it to still say no.
    """
    trace, _result = await _run(scenario_id)
    whitelist = NumericWhitelist().add_all(trace.payloads())
    whitelist.add(manifest_entry(scenario_id).get("expected", {}))

    fabricated = "Exposure is $947.31B against a limit of $8,123.77M, i.e. 61.83% utilization."
    unmatched = whitelist.unmatched(fabricated)
    assert {"$947.31B", "$8,123.77M", "61.83%"} <= set(unmatched), (
        f"{scenario_id}'s real corpus grounded figures nobody returned — the whitelist is "
        f"vacuous here. unmatched={unmatched}"
    )


# ---------------------------------------------------------------------------
# The grounding audit, over real orchestrator output (P58)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
async def test_every_claim_tool_appears_in_the_recorded_ledger(scenario_id):
    """The audit's core invariant, executed against the REAL merge path.

    `tests/contract/test_grounding_audit.py` states this over hand-built results, which cannot
    catch a claim source that bypasses the ledger — the shape it checks is the shape it was given.
    Here it runs over `_merge`'s actual output on real data, so a future tool that mints a claim
    without recording its call fails at the point the audit would start under-reporting.
    """
    _trace, result = await _run(scenario_id)

    assert result.tool_calls, f"{scenario_id} recorded no tool calls at all"
    recorded = {tc.tool for tc in result.tool_calls}
    missing = {c.tool for c in result.claims} - recorded
    assert not missing, (
        f"{scenario_id}: claims cite tools with no ledger entry: {sorted(missing)}. Every tool "
        "that grounds a claim must be recorded, or the grounding audit under-reports what ran."
    )


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
async def test_the_ledger_keeps_per_specialist_attribution_through_the_merge(scenario_id):
    """`_merge` flattens claims and relabels the result `agent="orchestrator"`, so attribution
    survives only on the ledger and `agents_consulted`."""
    scenario = SCENARIOS[scenario_id]
    _trace, result = await _run(scenario_id)

    assert result.agent == "orchestrator"  # the relabel that loses it everywhere else
    assert {a.agent for a in result.agents_consulted} == set(scenario.expected_agents)

    attributed = {tc.agent for tc in result.tool_calls if tc.kind == "gateway"}
    assert attributed <= set(scenario.expected_agents), (
        f"gateway calls attributed to unexpected agents: {sorted(attributed)}"
    )
    assert attributed, "no gateway call carried a specialist name"


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
async def test_the_ledger_records_arguments_the_old_tools_used_never_showed(scenario_id):
    """`tools_used` is claim-derived, so a call that grounds nothing is invisible in it."""
    _trace, result = await _run(scenario_id)

    for tc in result.tool_calls:
        assert isinstance(tc.arguments, dict), f"{tc.tool} recorded no arguments mapping"
    claim_tools = {c.tool for c in result.claims}
    assert claim_tools, "no grounded claims to compare against"
    # Nothing to assert about the size of the difference — only that the ledger is a superset,
    # which is what makes it the honest record rather than a second copy of `tools_used`.
    assert claim_tools <= {tc.tool for tc in result.tool_calls}
