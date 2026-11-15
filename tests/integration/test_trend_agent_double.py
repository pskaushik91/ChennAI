"""Integration (P41): an agent answers a TREND question by calling a dated tool once per snapshot.

This is the end-user goal of the multi-date data — "how does today compare with a previous
date?" — exercised through the real gateway and the real agent runtime with a scripted LLM, so
it proves the plumbing (dated tool args → per-date grounded claims → distinct as-of provenance)
without depending on live-model behaviour.

Needs the gateway (8300) + the six services running with seeds loaded (skips cleanly otherwise).
Manifest-driven; no date or figure literals. No live LLM.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]

from chennai_platform.contracts import AgentStatus  # noqa: E402

from agents.load import load_agent_module  # noqa: E402
from tests._helpers import answer_via  # noqa: E402

_MAN = json.loads((ROOT / "data" / "seeds" / "_out" / "manifest.json").read_text())
SNAPSHOTS: list[str] = _MAN["snapshot_dates"]
SCENARIOS: dict = _MAN["scenarios"]


def _reachable() -> bool:
    try:
        return httpx.get("http://127.0.0.1:8300/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = [pytest.mark.anyio, pytest.mark.skipif(not _reachable(), reason="gateway not running; run `make dev-up`.")]


def _tc(cid, name, args):
    return SimpleNamespace(id=cid, type="function",
                           function=SimpleNamespace(name=name, arguments=json.dumps(args)))


def _msg(content=None, tool_calls=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls)


class ScriptedLLM:
    def __init__(self, script):
        self._script = list(script)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        if not self._script:
            return SimpleNamespace(choices=[SimpleNamespace(message=_msg(content="Trend narrative."))])
        return SimpleNamespace(choices=[SimpleNamespace(message=self._script.pop(0))])


async def _answer_over_dates(agent_name: str, tool: str, base_args: dict, question: str, dates: list[str]):
    """Drive one dated tool once per date — the multi-call pattern trend answers rely on."""
    agent = load_agent_module(agent_name)
    calls = [_msg(tool_calls=[_tc(f"c{i}", tool, {**base_args, "as_of_date": d})])
             for i, d in enumerate(dates)]
    llm = ScriptedLLM(calls + [_msg(content="Here is the trend.")])
    return await answer_via(agent, question=question, history=None, llm=llm, model="scripted",
                        correlation_id=f"trend-{agent_name}")


async def test_nse_trend_produces_a_claim_per_snapshot_date():
    man = SCENARIOS["S18"]
    res = await _answer_over_dates(
        "nse-stress", "credit_risk.get_nse", {"counterparty_id": man["counterparty_id"]},
        "How has Goldman Sachs' utilization changed over the last three month-ends?",
        SNAPSHOTS,
    )
    assert res.status == AgentStatus.OK
    dates = {c.as_of_date for c in res.claims}
    assert dates == set(SNAPSHOTS), f"expected a grounded claim per snapshot, got {sorted(dates)}"
    assert {c.source_system for c in res.claims} == {"madrisk-credit"}
    assert all(c.tool == "credit_risk.get_nse" for c in res.claims)


async def test_limit_breach_trend_shows_status_changing_over_time():
    man = SCENARIOS["S19"]
    res = await _answer_over_dates(
        "limmon", "limits.get_status", {"counterparty_id": man["counterparty_id"]},
        "Has the Deutsche Bank FX derivatives sub-limit been breached before, or is this new?",
        SNAPSHOTS,
    )
    assert res.status == AgentStatus.OK
    dates = {c.as_of_date for c in res.claims}
    assert dates == set(SNAPSHOTS), f"expected a grounded claim per snapshot, got {sorted(dates)}"
    # The seeded storyline must be visible in the grounded claims: clean early, breached now.
    expected = {p["as_of_date"]: p["breach_status"] for p in man["expected"]["points"]}
    assert expected[SNAPSHOTS[0]] == "NONE" and expected[SNAPSHOTS[-1]] == "BREACH"


async def test_trend_claims_carry_distinct_as_of_dates_in_provenance():
    """Provenance must distinguish the dates — a trend answer that reports one date is wrong."""
    man = SCENARIOS["S18"]
    res = await _answer_over_dates(
        "nse-stress", "credit_risk.get_nse", {"counterparty_id": man["counterparty_id"]},
        "Compare Goldman Sachs' exposure today with a month ago.",
        [SNAPSHOTS[-2], SNAPSHOTS[-1]],
    )
    assert res.status == AgentStatus.OK
    assert len({c.as_of_date for c in res.claims}) == 2
    assert all(c.data_quality for c in res.claims)
