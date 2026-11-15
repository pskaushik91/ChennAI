"""``AgentResult`` → ``ChatResponse`` (refactor plan T6.2, BUG-7).

``as_of_date`` follows the rule ``severity`` already uses: the LATEST reporting date among the data
claims. Atlatica context claims (value-less meaning/lineage, root rule 5) never date the answer
while a data claim is present, so appending one cannot move it.
"""

from __future__ import annotations

from api_app.response import result_to_chat
from chennai_platform.contracts import AgentResult, AgentStatus, Claim, DataQuality


def _claim(as_of: str, source: str = "limmon", value: float | None = 50.0) -> Claim:
    return Claim(text=f"Utilization {value}% on {as_of}.", value=value, unit="%",
                 source_system=source, tool="limmon.get_limit_utilization", as_of_date=as_of,
                 data_quality=DataQuality.COMPLETE)


def _result(claims: list[Claim]) -> AgentResult:
    return AgentResult(agent="orchestrator", status=AgentStatus.OK, claims=claims, warnings=[],
                       limitations=[], correlation_id="cid", narrative="n")


def test_a_trend_turn_is_dated_by_its_latest_claim():
    chat = result_to_chat(_result([_claim("2026-04-30"), _claim("2026-07-01")]))
    assert chat.as_of_date == "2026-07-01"


def test_a_context_claim_never_dates_a_data_answer():
    context = Claim(text="Definitions from Atlatica.", value=None, unit=None,
                    source_system="atlatica", tool="atlatica.search", as_of_date="2026-08-01",
                    data_quality=DataQuality.COMPLETE)
    assert result_to_chat(_result([_claim("2026-07-01"), context])).as_of_date == "2026-07-01"


def test_a_context_only_answer_is_dated_by_its_context():
    context = Claim(text="Lineage from Atlatica.", value=None, unit=None,
                    source_system="atlatica", tool="atlatica.lineage", as_of_date="2026-07-01",
                    data_quality=DataQuality.COMPLETE)
    assert result_to_chat(_result([context])).as_of_date == "2026-07-01"


def test_no_claims_no_date():
    assert result_to_chat(_result([])).as_of_date is None
