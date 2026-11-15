"""Runtime behaviour that multi-date answers depend on (decision P41). Hermetic — no stack, no LLM.

Two defects made trend questions unanswerable even with multi-date data seeded, and these are the
regression tests for both:

1. ``ToolFirstGuard`` keyed results by tool name alone, so calling one tool once per date kept
   only the last date — every earlier date was silently discarded before claims were built.
2. Severity was the max across ALL grounded utilization claims, so a limit that breached months
   ago kept flying a red badge even after it was remediated.
"""

from __future__ import annotations

from chennai_platform.contracts import AgentResult, AgentStatus, Claim, DataQuality

from agents._runtime.guard import ToolFirstGuard
from agents._runtime.spec import DEFAULT_ROW_LIST_KEYS
from agents._runtime.tools import extract_rows
from agents.domain.thresholds import severity_of_claims


def _extract_rows(grounded):
    return extract_rows(grounded, DEFAULT_ROW_LIST_KEYS)

TOOL = "credit_risk.get_nse"


def _claim(pct: float, as_of: str) -> Claim:
    return Claim(text=f"Utilization is {pct}%.", value=pct, unit="%", source_system="madrisk-credit",
                 tool=TOOL, as_of_date=as_of, data_quality=DataQuality.COMPLETE)


def _result(claims: list[Claim]) -> AgentResult:
    return AgentResult(agent="nse-stress", status=AgentStatus.OK, claims=claims,
                       warnings=[], limitations=[], correlation_id="trend-runtime")


# ---- guard retains every dated call -----------------------------------------
def test_guard_retains_every_call_to_the_same_tool():
    guard = ToolFirstGuard()
    for d in ("2026-04-30", "2026-05-31", "2026-06-30"):
        guard.record_success(TOOL, {"as_of_date": d})
    assert [r["as_of_date"] for r in guard.get_all(TOOL)] == [
        "2026-04-30", "2026-05-31", "2026-06-30"
    ]


def test_guard_get_returns_the_most_recent_result():
    """The single-answer path is unchanged: `get` is still the latest call."""
    guard = ToolFirstGuard()
    guard.record_success(TOOL, {"as_of_date": "2026-04-30"})
    guard.record_success(TOOL, {"as_of_date": "2026-07-01"})
    assert guard.get(TOOL)["as_of_date"] == "2026-07-01"
    assert guard.has_result(TOOL) and guard.any_grounding()


def test_all_successes_keeps_single_call_shape_and_lists_repeats():
    """The LLM's grounded dataset: one call stays a dict, repeats become a list of dicts."""
    guard = ToolFirstGuard()
    guard.record_success("limits.get_status", {"as_of_date": "2026-07-01"})
    guard.record_success(TOOL, {"as_of_date": "2026-06-30"})
    guard.record_success(TOOL, {"as_of_date": "2026-07-01"})
    grounded = guard.all_successes()
    assert isinstance(grounded["limits.get_status"], dict)
    assert isinstance(grounded[TOOL], list) and len(grounded[TOOL]) == 2


# ---- severity reflects the CURRENT date -------------------------------------
def test_severity_uses_only_the_latest_date_on_a_trend_answer():
    """A breach in April must not make today look breached."""
    res = _result([_claim(103.0, "2026-04-30"), _claim(94.0, "2026-05-31"), _claim(72.0, "2026-07-01")])
    assert severity_of_claims(res.claims) == "OK"


def test_severity_still_flags_a_current_breach_across_dates():
    res = _result([_claim(72.0, "2026-04-30"), _claim(94.0, "2026-05-31"), _claim(103.0, "2026-07-01")])
    assert severity_of_claims(res.claims) == "BREACH"


def test_severity_unchanged_for_a_single_date_answer():
    assert severity_of_claims(_result([_claim(87.0, "2026-07-01")]).claims) == "WARNING"
    assert severity_of_claims(_result([_claim(40.0, "2026-07-01")]).claims) == "OK"
    assert severity_of_claims(_result([]).claims) is None


# ---- the calculator's `rows` must see every fetched record ---------------------
def test_extract_rows_flattens_repeated_dated_calls():
    """Without this the LLM's `calculate` tool saw an empty `rows` on a trend turn."""
    grounded = {TOOL: [
        {"as_of_date": "2026-04-30", "utilization_pct": 78.0, "products": [{"exposure_usd": 1}]},
        {"as_of_date": "2026-07-01", "utilization_pct": 87.0, "products": [{"exposure_usd": 2}]},
    ]}
    rows = _extract_rows(grounded)
    assert [(r["as_of_date"], r["utilization_pct"]) for r in rows] == [
        ("2026-04-30", 78.0), ("2026-07-01", 87.0)
    ]


def test_extract_rows_includes_flat_single_record_responses():
    """`credit_risk.get_nse` returns a flat record with no `items` — it IS the row."""
    rows = _extract_rows({TOOL: {"as_of_date": "2026-07-01", "utilization_pct": 87.0, "products": []}})
    assert rows == [{"as_of_date": "2026-07-01", "utilization_pct": 87.0}]


def test_extract_rows_prefers_the_primary_collection_and_stamps_the_date():
    rows = _extract_rows({"t": {"as_of_date": "2026-07-01", "items": [{"counterparty_id": "A"}]}})
    assert rows == [{"as_of_date": "2026-07-01", "counterparty_id": "A"}]
    snaps = _extract_rows({"t": {"as_of_date": "2026-07-01", "snapshots": [{"t": 1}, {"t": 2}]}})
    assert len(snaps) == 2 and all(r["as_of_date"] == "2026-07-01" for r in snaps)
