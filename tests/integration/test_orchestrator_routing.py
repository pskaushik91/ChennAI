"""Deterministic orchestrator routing + F2 clarification (no live model, no stack).

Proves keyword routing (P15) is testable without an LLM and that an ambiguous alias produces a
clarification with candidates rather than an auto-picked answer.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.anyio

from agents._runtime import RegistryResolver  # noqa: E402
from agents.orchestrator.entities import detect_ambiguous  # noqa: E402
from agents.orchestrator.routing import classify  # noqa: E402
from tests._helpers import orchestrate_via  # noqa: E402


@pytest.mark.parametrize("q,expected", [
    ("What is Goldman Sachs NSE utilization?", ["nse-stress"]),
    ("Has Deutsche Bank breached any trading limits?", ["limmon"]),
    ("Why did our RWA increase last quarter?", ["capital-rwa"]),
    ("What is our 10-day HVAR for fixed income?", ["gsst-hvar"]),
    ("What tickets are blocking the current sprint?", ["jira"]),
    ("What's in the latest release?", ["release-notes"]),
])
def test_single_domain_routing(q, expected):
    assert classify(q) == expected


def test_cross_domain_routing_multiple_specialists():
    agents = classify("Show NSE and limit status for Thames Energy")
    assert "nse-stress" in agents and "limmon" in agents


def test_greeting_has_no_keyword_match():
    # A greeting matches no domain keyword; the orchestrator (not a specialist) then handles it.
    assert classify("hello, what can you do?") == []


class _ConversationalLLM:
    """Router says 'conversational'; the conversational call returns a natural greeting."""

    def __init__(self):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, messages=None, **kwargs):
        system = messages[0]["content"] if messages else ""
        content = ('{"kind": "conversational"}' if "triage" in system
                   else "Hi! I'm ChennAI — I can help with exposure, limits, capital, and more.")
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content=content, tool_calls=None))])


async def test_greeting_yields_single_orchestrator_reply(monkeypatch):
    """A greeting produces ONE orchestrator reply and never loads/runs a specialist."""
    def _boom_load(name):
        raise AssertionError(f"a greeting must not invoke specialist '{name}'")

    monkeypatch.setattr("agents.orchestrator.fanout.load_agent_module", _boom_load)
    result = await orchestrate_via(
        question="Hi", history=None, llm=_ConversationalLLM(), model="none",
        correlation_id="cid-greet", gateway=SimpleNamespace(), resolver=RegistryResolver(),
        retrieval=None, memory_context=None,
    )
    assert result.agent == "orchestrator"
    assert result.status.value == "OK"
    assert result.claims == []  # no data claims, no provenance on a greeting
    assert "ChennAI" in (result.narrative or "")


async def test_ambiguous_alias_detected():
    resolver = RegistryResolver()
    amb = await detect_ambiguous("What is Meridian's exposure?", resolver, retrieval=None)
    assert amb is not None
    alias, candidates = amb
    assert alias == "meridian" and len(candidates) >= 2


async def test_ambiguous_clarification_short_circuits_llm():
    """A blowing-up LLM proves clarification returns before any model/gateway call."""
    class Boom:
        def __getattr__(self, _):
            raise AssertionError("LLM must not be called for an ambiguous entity")

    result = await orchestrate_via(
        question="What is Meridian's NSE utilization?", history=None, llm=Boom(),
        model="none", correlation_id="cid-1", gateway=None,
        resolver=RegistryResolver(), retrieval=None, memory_context=None,
    )
    assert result.status.value == "OK"
    assert not result.claims  # no fabricated figures
    assert "Meridian".lower() in (result.narrative or "").lower()
    assert "MGM_011_LON" in (result.narrative or "") or "Meridian Global" in (result.narrative or "")
