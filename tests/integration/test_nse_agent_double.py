"""Deterministic integration test for the NSE/Stress agent with a doubled LLM.

Requires the gateway (8300) + madrisk-credit (8101) running with seeds loaded.
No live LLM: a fake client scripts the tool loop. Proves (a) the tool-first loop resolves
an entity, calls credit_risk.get_nse, and produces grounded warning-flagged claims, and
(b) the runtime refuses to synthesize when no tool result exists.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import json as _json  # noqa: E402

import pytest  # noqa: E402
from chennai_platform.contracts import AgentStatus  # noqa: E402

from agents.load import load_agent_module  # noqa: E402

pytestmark = pytest.mark.anyio
_REGISTRY = __import__("pathlib").Path(__file__).resolve().parents[2] / "data" / "canonical" / "registry.json"
CP_TOTAL = len(_json.loads(_REGISTRY.read_text())["counterparties"]) if _REGISTRY.exists() else 0


nse_agent = load_agent_module("nse-stress")


def _tool_call(call_id: str, name: str, arguments: dict):
    return SimpleNamespace(
        id=call_id, type="function",
        function=SimpleNamespace(name=name, arguments=json.dumps(arguments)),
    )


def _message(content=None, tool_calls=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls)


class _Choice:
    def __init__(self, message):
        self.message = message


class _Resp:
    def __init__(self, message):
        self.choices = [_Choice(message)]


class ScriptedLLM:
    """Returns pre-scripted responses for the loop, then a narration string."""

    def __init__(self, script):
        self._script = list(script)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        # Scripted messages drive the main loop; once exhausted, any further call (e.g. the
        # narration/calculator loop) returns a plain final answer with no tool calls.
        if not self._script:
            return _Resp(_message(content="Grounded narrative from verified facts."))
        return _Resp(self._script.pop(0))


async def test_nse_agent_warning_flow_grounded():
    llm = ScriptedLLM([
        _message(tool_calls=[_tool_call("c1", "resolve_counterparty", {"name": "Goldman"})]),
        _message(tool_calls=[_tool_call("c2", "credit_risk.get_nse",
                                        {"counterparty_id": "GS_001_NYC", "as_of_date": "2026-07-01"})]),
        _message(content="I have the data."),
    ])
    result = await nse_agent.answer(
        question="Is our Goldman Sachs stress exposure within limits?",
        history=None, llm=llm, model="scripted", correlation_id="test-cid-1",
    )
    assert result.status == AgentStatus.OK
    assert result.agent == "nse-stress"
    # Every claim carries provenance and comes from the gateway tool.
    assert result.claims, "expected grounded claims"
    util_claims = [c for c in result.claims if c.unit == "%"]
    assert util_claims and 85 < util_claims[0].value <= 100
    assert all(c.source_system == "madrisk-credit" for c in result.claims)
    assert any("WARNING" in w for w in result.warnings)
    assert result.narrative


async def test_nse_agent_lists_counterparties_grounded():
    # "which counterparties do you have?" -> list tool -> grounded OK (not a refusal).
    llm = ScriptedLLM([
        _message(tool_calls=[_tool_call("c1", "credit_risk.list_counterparties", {"limit": 100})]),
        _message(content="Here is the list."),
    ])
    result = await nse_agent.answer(
        question="Can you list the counterparties you have data about?",
        history=None, llm=llm, model="scripted", correlation_id="test-cid-list",
    )
    assert result.status == AgentStatus.OK
    assert result.claims
    claim = result.claims[0]
    assert claim.tool == "credit_risk.list_counterparties"
    assert claim.source_system == "madrisk-credit"
    assert "GS_001_NYC" in claim.text
    assert not result.limitations


async def test_nse_agent_utilization_overview_grounds_full_table():
    # "table of all counterparties' utilization" -> single bulk tool -> one grounded claim per counterparty.
    llm = ScriptedLLM([
        _message(tool_calls=[_tool_call("c1", "credit_risk.get_utilization_overview",
                                        {"as_of_date": "2026-07-01"})]),
        _message(content="Here is the table."),
    ])
    result = await nse_agent.answer(
        question="Give me all counterparties with their utilization as a table.",
        history=None, llm=llm, model="scripted", correlation_id="test-cid-overview",
    )
    assert result.status == AgentStatus.OK
    assert len(result.claims) == CP_TOTAL  # complete grounded dataset, one claim per counterparty
    assert all(c.tool == "credit_risk.get_utilization_overview" for c in result.claims)
    assert all(c.source_system == "madrisk-credit" for c in result.claims)
    # Each claim carries the entity type (enables segment analysis like "average NSE of banks").
    assert any("BANK" in c.text or "FUND" in c.text or "CORPORATE" in c.text or "SOVEREIGN" in c.text
               for c in result.claims)


async def test_nse_agent_conversational_reply_makes_no_data_claims():
    # A greeting: the model replies naturally with no tool calls. Grounding is preserved because
    # NO data claims / provenance are produced — the runtime never fabricates figures.
    llm = ScriptedLLM([_message(content="Hi! I can help with NSE utilization, limits, and more.")])
    result = await nse_agent.answer(
        question="Hi", history=None, llm=llm, model="scripted", correlation_id="test-cid-hi",
    )
    assert result.status == AgentStatus.OK
    assert result.claims == []  # no fabricated grounded data
    assert result.narrative and "Hi!" in result.narrative


async def test_nse_agent_failed_tool_gives_friendly_nudge():
    # LLM calls the NSE tool for an unknown counterparty -> tool fails -> friendly nudge,
    # never a fabricated figure. Requires gateway + madrisk running.
    llm = ScriptedLLM([
        _message(tool_calls=[_tool_call("c1", "credit_risk.get_nse", {"counterparty_id": "NOPE_000_XXX"})]),
        _message(content="Let me check."),
    ])
    result = await nse_agent.answer(
        question="What is NOPE_000_XXX utilization?", history=None, llm=llm, model="scripted",
        correlation_id="test-cid-nudge",
    )
    assert result.status == AgentStatus.FAILED
    assert result.claims == []
    assert result.limitations
    assert "list the counterparties" in result.limitations[0].lower()
