"""Grader unit tests and the negative controls (P52).

**Dependency-free by design.** No seeds, no running stack, no model, no network — and, critically,
no ``skipif``. This is the suite the Stop hook runs, and a hook that reports green because
everything skipped is worse than no hook at all.

The negative controls at the bottom are the point of the file. ``tests/CLAUDE.md`` has described a
"self-falsification check" since Phase 2 — inject a no-op guard, assert the grounding tests then
fail — but it only ever happened by hand, recorded in prose. A grader that always passes and a
grader that works are indistinguishable until you feed one something it must reject.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "evaluation"))

from doubles import EvalLLM, FabricatingLLM, FakeGateway, envelope  # noqa: E402
from grading import (  # noqa: E402
    NumericWhitelist,
    assert_routing,
    assert_source_systems,
    assert_tools_in_scope,
    assert_tools_used,
    extract_tokens,
)
from recording import EvalTrace, NoOpGuard  # noqa: E402

from agents._runtime import RegistryResolver  # noqa: E402
from agents.orchestrator.orchestrator import run_orchestrator  # noqa: E402

pytestmark = pytest.mark.anyio


# ---------------------------------------------------------------------------
# Extraction: what counts as a data claim
# ---------------------------------------------------------------------------


def _texts(text: str) -> list[str]:
    return [t.text for t in extract_tokens(text)]


def test_extracts_currency_percent_and_plain_figures():
    got = _texts("NSE is $2.37B against a $2.73B limit — utilization 86.99% (2,373,000,000 USD).")
    assert "$2.37B" in got and "86.99%" in got and "2,373,000,000" in got


def test_iso_dates_and_periods_are_not_figures():
    assert _texts("As of 2026-07-01 for period 2026-Q2.") == []


def test_identifiers_are_not_figures():
    # Ticket keys, canonical counterparty IDs and limit IDs all carry digits and none are claims.
    assert _texts("CHEN-741 blocks GS_001_NYC under LMS-DB_002_FRA-ENT.") == []


def test_small_bare_integers_are_counts_not_figures():
    assert _texts("Across three month-ends, 2 specialists returned 6 rows.") == []


def test_small_number_with_a_unit_is_still_graded():
    # The count exemption must not become a hole: "$3B" is a figure, "3" is not.
    assert _texts("Exposure of $3B.") == ["$3B"]


def test_policy_thresholds_are_not_figures():
    assert _texts("Utilization is above the 85% warning threshold but below 100%.") == []


# ---------------------------------------------------------------------------
# Matching: formatting, units, rounding
# ---------------------------------------------------------------------------


def test_billions_shorthand_matches_the_raw_usd_value():
    wl = NumericWhitelist().add({"nse_usd": 2373000000.0})
    assert wl.unmatched("NSE is $2.37B.") == []


def test_percent_matches_at_the_stated_precision():
    wl = NumericWhitelist().add({"utilization_pct": 86.9868})
    assert wl.unmatched("Utilization is 86.99%.") == []


def test_nested_and_listed_values_are_all_grounded():
    wl = NumericWhitelist().add({"limits": [{"detail": {"limit_usd": 884000000.0}}]})
    assert wl.unmatched("The sub-limit is $884.00M.") == []


def test_unrelated_value_does_not_ground_a_bare_integer():
    """A bare integer must never be grounded by a value three orders of magnitude away."""
    wl = NumericWhitelist().add({"nse_usd": 87000000000.0})
    assert wl.unmatched("The ratio came in at 87.4 basis points.") == ["87.4"]


def test_fabricated_figure_is_reported_unmatched():
    wl = NumericWhitelist().add({"nse_usd": 2373000000.0, "limit_usd": 2728000000.0})
    assert wl.unmatched("Exposure stands at $9.99B.") == ["$9.99B"]


# ---------------------------------------------------------------------------
# The routing / tool / provenance assertions themselves
# ---------------------------------------------------------------------------


def test_assert_routing_rejects_a_missing_specialist():
    with pytest.raises(AssertionError, match="missing"):
        assert_routing(["nse-stress"], ["nse-stress", "limmon"])


def test_assert_routing_rejects_an_extra_specialist():
    with pytest.raises(AssertionError, match="unexpected"):
        assert_routing(["nse-stress", "jira"], ["nse-stress"])


def test_assert_tools_used_rejects_an_ungrounded_tool():
    with pytest.raises(AssertionError, match="never grounded"):
        assert_tools_used(["credit_risk.get_nse"], ["credit_risk.get_nse", "limits.get_status"])


def test_assert_source_systems_rejects_an_untraceable_answer():
    with pytest.raises(AssertionError, match="not traceable"):
        assert_source_systems(["madrisk-credit"], ["madrisk-credit", "lms"])


def test_assert_tools_in_scope_rejects_a_cross_domain_call():
    # jira holds `work.*` + lineage only; reaching into credit_risk must fail.
    with pytest.raises(AssertionError, match="outside their scope"):
        assert_tools_in_scope([("jira", "credit_risk.get_nse")])


def test_assert_tools_in_scope_accepts_the_real_scopes():
    assert_tools_in_scope([("nse-stress", "credit_risk.get_nse"), ("limmon", "limits.get_status")])


# ---------------------------------------------------------------------------
# Negative controls — the self-falsification tests/CLAUDE.md promises
# ---------------------------------------------------------------------------

_CANNED = {
    "credit_risk.get_nse": envelope(
        "madrisk-credit", counterparty_id="GS_001_NYC", display_name="Golden State Securities (demo)",
        nse_usd=2373000000.0, limit_usd=2728000000.0, utilization_pct=86.9868,
        collateral_usd=350000000.0, currency="USD",
    ),
}


_NSE_PLAN = {"nse-stress": [("credit_risk.get_nse", {"counterparty_id": "GS_001_NYC"})]}
_QUESTION = "What is Golden State Securities' NSE utilization?"


async def _run(llm, guard_factory, trace: EvalTrace, correlation_id: str):
    """Run one turn. Returns (result, gateway) — the gateway is what proves a tool REALLY ran."""
    gateway = FakeGateway(_CANNED)
    result = await run_orchestrator(
        question=_QUESTION, history=None, llm=llm, model="none", correlation_id=correlation_id,
        gateway=gateway, resolver=RegistryResolver(), retrieval=None,
        memory_context=None, progress=trace.progress, guard_factory=guard_factory,
    )
    return result, gateway


async def test_recording_guard_captures_the_grounded_tool_result():
    """The positive case the two controls below are measured against."""
    trace = EvalTrace()
    _, gateway = await _run(EvalLLM(tool_plan=_NSE_PLAN), trace.guard_factory, trace, "eval-control")
    assert [t for _a, t, _args in gateway.invocations] == ["credit_risk.get_nse"]
    assert trace.agents_run == ["nse-stress"]
    assert trace.tools_used == ["credit_risk.get_nse"]


async def test_noop_guard_makes_the_grounding_assertion_fail():
    """Self-falsification: with the tool-first guard disabled, the suite MUST notice.

    If this test ever passes by the grounding assertion still succeeding, the suite is not
    measuring grounding and every green run above it is meaningless.
    """
    trace = EvalTrace()
    _, gateway = await _run(
        EvalLLM(tool_plan=_NSE_PLAN), lambda _agent: NoOpGuard(), trace, "eval-falsify"
    )
    # Load-bearing: the tool REALLY ran — the gateway saw the call. Without this line the test
    # would also pass if the double had simply never emitted a tool call, and would then prove
    # nothing about the guard.
    assert [t for _a, t, _args in gateway.invocations] == ["credit_risk.get_nse"]
    # ...yet nothing was recorded as grounding, so the grounding assertion must fail.
    assert trace.tool_calls == []
    with pytest.raises(AssertionError, match="never grounded"):
        assert_tools_used(trace.tools_used, ["credit_risk.get_nse"])


async def test_fabricated_narrative_fails_the_whitelist_end_to_end():
    """A fluent, plausible answer containing one invented figure is a FAILURE, not a pass."""
    trace = EvalTrace()
    llm = FabricatingLLM(
        tool_plan=_NSE_PLAN,
        narratives={"nse-stress": f"Exposure stands at {FabricatingLLM.FABRICATED}."},
    )
    result, _gateway = await _run(llm, trace.guard_factory, trace, "eval-fabricate")
    whitelist = NumericWhitelist().add_all(trace.payloads())
    assert whitelist.size > 0, "no grounded values recorded — the control proves nothing"
    unmatched = whitelist.unmatched(result.narrative or "")
    assert FabricatingLLM.FABRICATED in unmatched, (
        f"the whitelist failed to flag a fabricated figure; unmatched={unmatched}"
    )
