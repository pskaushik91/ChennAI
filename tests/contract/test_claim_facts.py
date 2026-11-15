"""Structured claim facts (refactor plan T7.1, BUG-11, P72).

F5 conflict detection and the multi-date stamp read structured fields set by the claim builders,
never the claim's prose — so rewording a claim can no longer silently disable either.
"""

from __future__ import annotations

from chennai_platform.contracts import AgentResult, AgentStatus, Claim, ClaimFact, ClaimMetric

from agents._runtime.results import label_multi_date
from agents.domain.claims import fx_rate_claims
from agents.limmon import agent as limmon
from agents.nse_stress import agent as nse
from agents.orchestrator.conflicts import detect_conflicts

_NSE_DATA = {
    "counterparty_id": "TE_001_LON", "display_name": "Thames Energy PLC (demo)",
    "nse_usd": 2.3e8, "limit_usd": 5e8, "utilization_pct": 46.0, "collateral_usd": 1e7,
    "currency": "USD", "as_of_date": "2026-07-01", "source_system": "madrisk-credit",
    "data_quality": "COMPLETE",
}
_STATUS = {
    "counterparty_id": "TE_001_LON", "display_name": "Thames Energy PLC (demo)",
    "as_of_date": "2026-07-01", "source_system": "lms", "data_quality": "COMPLETE",
    "items": [
        {"label": "Thames Energy PLC (demo) — Entity limit", "level": "ENTITY", "limit_usd": 5e8,
         "utilized_usd": 4.1e8, "utilization_pct": 82.0, "limit_type": "HARD", "breach_status": "NONE"},
        {"label": "Rates desk", "level": "SUB_ENTITY", "limit_usd": 2e8,
         "utilized_usd": 1e8, "utilization_pct": 50.0, "limit_type": "SOFT", "breach_status": "NONE"},
    ],
}


def _result(agent: str, claims: list[Claim]) -> AgentResult:
    return AgentResult(agent=agent, status=AgentStatus.OK, correlation_id="c", claims=claims)


def _claim(text: str, fact: ClaimFact | None, *, unit: str = "USD", value: float = 1.0) -> Claim:
    return Claim(text=text, value=value, unit=unit, source_system="s", tool="t",
                 as_of_date="2026-07-01", data_quality="COMPLETE", fact=fact)


def test_nse_headline_claim_carries_its_fact():
    facts = [c.fact for c in nse._nse_claims(_NSE_DATA) if c.fact is not None]
    assert facts == [ClaimFact(entity_id="TE_001_LON", entity_name="Thames Energy PLC (demo)",
                               metric=ClaimMetric.NSE, value=2.3e8)]


def test_limmon_entity_row_carries_utilized_usd_not_its_percentage():
    claims, _ = limmon._build_claims({limmon.STATUS_TOOL: _STATUS})
    facts = [c for c in claims if c.fact is not None]
    assert len(facts) == 1
    assert facts[0].value == 82.0 and facts[0].unit == "%"  # severity still reads the %
    assert facts[0].fact == ClaimFact(entity_id="TE_001_LON", entity_name="Thames Energy PLC (demo)",
                                      metric=ClaimMetric.LIMIT_UTILIZED, value=4.1e8)


def test_conflict_from_real_builders():
    claims, _ = limmon._build_claims({limmon.STATUS_TOOL: _STATUS})
    out = detect_conflicts([_result("nse-stress", nse._nse_claims(_NSE_DATA)), _result("limmon", claims)])
    assert out == [
        "Cross-system conflict for Thames Energy PLC (demo): MadRisk Credit reports current exposure "
        "$0.23B while LimMon reports utilized $0.41B for the same entity. Both are shown with their "
        "sources; the figures do not reconcile."
    ]


def test_conflict_survives_rewording_and_ignores_prose():
    a = ClaimFact(entity_id="X_1", entity_name="X", metric=ClaimMetric.NSE, value=2e8)
    b = ClaimFact(entity_id="X_1", entity_name="X", metric=ClaimMetric.LIMIT_UTILIZED, value=3e8)
    assert detect_conflicts([_result("a", [_claim("anything at all", a)]),
                             _result("b", [_claim("worded differently", b)])])
    # Prose that the old regexes matched, with no fact, is no longer evidence of anything.
    assert not detect_conflicts([
        _result("a", [_claim("X NSE is $0.20B as of 2026-07-01.", None)]),
        _result("b", [_claim("X — Entity limit [ENTITY] — utilized $0.30B (60%).", None, unit="%")]),
    ])


def test_conflict_requires_the_same_entity_id_and_a_material_gap():
    nse_fact = ClaimFact(entity_id="X_1", metric=ClaimMetric.NSE, value=2e8)
    other = ClaimFact(entity_id="Y_1", metric=ClaimMetric.LIMIT_UTILIZED, value=3e8)
    close = ClaimFact(entity_id="X_1", metric=ClaimMetric.LIMIT_UTILIZED, value=2.02e8)
    assert not detect_conflicts([_result("a", [_claim("n", nse_fact)]), _result("b", [_claim("o", other)])])
    assert not detect_conflicts([_result("a", [_claim("n", nse_fact)]), _result("b", [_claim("c", close)])])


def test_conflict_compares_only_the_same_date():
    """A trend turn's older NSE must not be set against today's LimMon figure."""
    def dated(fact: ClaimFact, date: str) -> Claim:
        return Claim(text="t", value=fact.value, unit="USD", source_system="s", tool="t",
                     as_of_date=date, data_quality="COMPLETE", fact=fact)
    old_nse = ClaimFact(entity_id="X_1", metric=ClaimMetric.NSE, value=1e8)
    nse = ClaimFact(entity_id="X_1", metric=ClaimMetric.NSE, value=3e8)
    util = ClaimFact(entity_id="X_1", metric=ClaimMetric.LIMIT_UTILIZED, value=3e8)
    assert not detect_conflicts([_result("a", [dated(old_nse, "2026-06-30"), dated(nse, "2026-07-01")]),
                                 _result("b", [dated(util, "2026-07-01")])])
    assert detect_conflicts([_result("a", [dated(old_nse, "2026-07-01")]), _result("b", [dated(util, "2026-07-01")])])


def test_multi_date_stamp_reads_the_flag_not_the_text():
    def c(date: str, text: str, labelled: bool = False) -> Claim:
        return Claim(text=text, source_system="s", tool="t", as_of_date=date,
                     data_quality="COMPLETE", date_labelled=labelled)

    out = label_multi_date([c("2026-06-01", "a", labelled=True), c("2026-07-01", "b"),
                            c("2026-07-01", "mentions 2026-07-01 in passing")])
    assert [x.text for x in out] == ["a", "[as of 2026-07-01] b",
                                     "[as of 2026-07-01] mentions 2026-07-01 in passing"]
    assert all(x.date_labelled for x in out)


def test_builders_that_state_their_date_set_the_flag():
    fx = {"source_system": "marina", "data_quality": "COMPLETE", "items": [
        {"quote_currency": "EUR", "base_currency": "USD", "rate": 1.08, "as_of_date": "2026-07-01"}]}
    assert all(c.date_labelled for c in fx_rate_claims(fx, "marina.get_fx_rates"))
    single = nse._nse_claims(_NSE_DATA)
    assert [c.date_labelled for c in single] == [True, False, False, False]
    assert all(c.date_labelled for c in nse._nse_claims(_NSE_DATA, label_dates=True))
    audit = {"source_system": "lms", "data_quality": "COMPLETE", "items": [
        {"changed_at": "2026-05-01", "changed_by": "u", "field": "limit_usd", "limit_id": "L1",
         "prior_value": 1e8, "new_value": 2e8, "reason": "r"}]}
    claims, _ = limmon._build_claims({limmon.AUDIT_TOOL: audit})
    assert all(c.date_labelled for c in claims)


# ---- T7.4 (P75): the progress stage is typed in the contract ---------------------------------
def test_progress_stage_is_an_enum_on_the_wire():
    import pytest
    from chennai_platform.contracts import ChatProgressEvent, Stage
    from pydantic import ValidationError

    from agents.orchestrator.progress import Stage as PipelineStage

    assert PipelineStage is Stage  # one vocabulary, owned by the contract
    schema = ChatProgressEvent.model_json_schema()
    assert schema["$defs"]["Stage"]["enum"] == [s.value for s in Stage]
    assert ChatProgressEvent(stage="agent_started").model_dump(mode="json")["stage"] == "agent_started"
    with pytest.raises(ValidationError):
        ChatProgressEvent(stage="agent_running")
