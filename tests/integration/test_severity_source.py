"""Severity is computed by the agent layer, beside the thresholds (refactor plan T7.2, P73).

The API used to classify the answer itself; now ``AgentResult.severity`` is set where the claims are
built — by every specialist through its spec, and by ``merge`` over the merged claims — and the API
only passes it through.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from api_app.response import result_to_chat
from chennai_platform.contracts import AgentResult, AgentStatus, Claim, DataQuality

from agents.load import load_agent_module
from agents.orchestrator import synthesis
from agents.roster import ROSTER
from tests._helpers import make_ctx, make_request

pytestmark = pytest.mark.anyio


def _pct(value: float, as_of: str, tool: str = "t") -> Claim:
    return Claim(text=f"Utilization is {value}%.", value=value, unit="%", source_system="s",
                 tool=tool, as_of_date=as_of, data_quality=DataQuality.COMPLETE)


def _result(agent: str, claims: list[Claim]) -> AgentResult:
    return AgentResult(agent=agent, status=AgentStatus.OK, claims=claims, correlation_id="c",
                       narrative=f"{agent} section")


def test_every_specialist_spec_computes_severity():
    for info in ROSTER:
        spec = load_agent_module(info.name).build_spec()
        assert spec.severity is not None, info.name
        assert spec.severity([_pct(101.0, "2026-07-01")]) == "BREACH"
        assert spec.severity([]) is None


class _FailingLLM:
    """Synthesis fails, so merge falls back to the sectioned narrative — severity must not care."""

    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **_: object) -> object:
        raise RuntimeError("no model in this test")


async def test_merge_uses_the_merged_latest_date_not_the_worst_agent():
    # nse-stress's latest date is older than limmon's: its BREACH is history, not the current state.
    results = [_result("nse-stress", [_pct(103.0, "2026-06-30")]),
               _result("limmon", [_pct(60.0, "2026-07-01")])]
    merged = await synthesis.merge(results, ["nse-stress", "limmon"], make_request("q"),
                                   make_ctx(llm=_FailingLLM(), model="m", gateway=SimpleNamespace()), "m")
    assert merged.severity == "OK"


async def test_merge_without_utilization_claims_has_no_severity():
    claim = Claim(text="x", source_system="s", tool="t", as_of_date="2026-07-01",
                  data_quality=DataQuality.COMPLETE)
    merged = await synthesis.merge([_result("jira", [claim]), _result("release-notes", [claim])],
                                   ["jira", "release-notes"], make_request("q"),
                                   make_ctx(llm=_FailingLLM(), model="m", gateway=SimpleNamespace()), "m")
    assert merged.severity is None


def test_api_passes_severity_through_without_reclassifying():
    # A result whose producer said WARNING keeps WARNING even though its claims alone say BREACH:
    # the API no longer owns the classification.
    result = _result("orchestrator", [_pct(101.0, "2026-07-01")])
    result.severity = "WARNING"
    assert result_to_chat(result).severity == "WARNING"
    assert result_to_chat(_result("orchestrator", [])).severity is None
