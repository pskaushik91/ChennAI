"""Deterministic proof that the model the user picks is the model actually requested (P50/P51).

No network: a capturing LLM double records the kwargs of every ``chat.completions.create()`` call.
That is the only way to test this offline, because the thing under test *is* the outgoing request —
gpt-5.6-luna rejects function tools on /v1/chat/completions unless ``reasoning_effort="none"`` is
sent explicitly, and every other suite here uses a double that happily accepts anything.

Live counterparts (they cover what a double cannot — that the provider still behaves this way):
``scripts/live_model_check.py`` (``make model-check``) and the Luna turn in ``scripts/live_smoke.py``.

Self-falsification: delete ``**model_call_kwargs(model)`` from any single call site in
``agents/_runtime/loop.py`` and ``test_every_luna_call_sends_reasoning_effort_none`` fails. Verified
by hand against loop.py:428 before this was committed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from chennai_platform.contracts import AgentResult, AgentStatus  # noqa: E402

from agents._runtime.resolver import RegistryResolver  # noqa: E402
from agents.load import load_agent_module  # noqa: E402
from agents.orchestrator import orchestrator as orch  # noqa: E402

pytestmark = pytest.mark.anyio

LUNA = "gpt-5.6-luna"
NANO = "gpt-5.4-nano"


def _tool_call(call_id: str, name: str, arguments: dict):
    return SimpleNamespace(
        id=call_id, type="function",
        function=SimpleNamespace(name=name, arguments=json.dumps(arguments)),
    )


def _message(content=None, tool_calls=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls)


class KwargCapturingLLM:
    """Scripted like the other doubles, but records what each call actually asked for."""

    def __init__(self, script=None, content="Grounded narrative from verified facts."):
        self._script = list(script or [])
        self._default = content
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.calls.append({
            "model": kwargs.get("model"),
            # `absent` is distinct from None: we assert the parameter is not sent at all for nano.
            "reasoning_effort": kwargs.get("reasoning_effort", "<absent>"),
            "has_tools": "tools" in kwargs,
        })
        if self._script:
            return SimpleNamespace(choices=[SimpleNamespace(message=self._script.pop(0))])
        return SimpleNamespace(choices=[SimpleNamespace(message=_message(content=self._default))])

    def efforts(self) -> set:
        return {c["reasoning_effort"] for c in self.calls}

    def models(self) -> set:
        return {c["model"] for c in self.calls}


def _nse_script():
    """Resolve an entity, fetch NSE, then narrate — enough to exercise the tool-bearing calls."""
    return [
        _message(tool_calls=[_tool_call("c1", "resolve_counterparty", {"name": "Goldman"})]),
        _message(tool_calls=[_tool_call("c2", "credit_risk.get_nse",
                                        {"counterparty_id": "GS_001_NYC",
                                         "as_of_date": "2026-07-01"})]),
        _message(content="I have the data."),
    ]


# --- Tier 1a: the specialist runtime -----------------------------------------------------------


async def test_every_luna_call_sends_reasoning_effort_none():
    llm = KwargCapturingLLM(_nse_script())
    result = await load_agent_module("nse-stress").answer(
        question="Is our Goldman Sachs stress exposure within limits?",
        history=None, llm=llm, model=LUNA, correlation_id="luna-cid-1",
    )
    assert result.status == AgentStatus.OK and result.claims, "the run must actually do work"

    assert llm.calls, "expected at least one model call"
    assert llm.models() == {LUNA}, f"a call used the wrong model: {llm.models()}"
    # The whole point: NOT just the first call, and specifically including the tool-bearing ones.
    assert llm.efforts() == {"none"}, f"a Luna call omitted reasoning_effort: {llm.calls}"
    assert any(c["has_tools"] for c in llm.calls), "expected tool-bearing calls in this flow"
    assert all(c["reasoning_effort"] == "none" for c in llm.calls if c["has_tools"])


async def test_nano_calls_are_left_completely_untouched():
    """Proves the shim is model-keyed rather than a blanket parameter on every request."""
    llm = KwargCapturingLLM(_nse_script())
    result = await load_agent_module("nse-stress").answer(
        question="Is our Goldman Sachs stress exposure within limits?",
        history=None, llm=llm, model=NANO, correlation_id="nano-cid-1",
    )
    assert result.status == AgentStatus.OK
    assert llm.models() == {NANO}
    assert llm.efforts() == {"<absent>"}, f"nano must send no reasoning_effort: {llm.calls}"


# --- Tier 1b: per-agent fan-out through the orchestrator ----------------------------------------


@pytest.fixture()
def recording_specialists(monkeypatch):
    """Replace specialists with recorders so model threading is observable without a stack."""
    calls: list[tuple[str, str]] = []

    def fake_load(name):
        async def answer(question, history, llm, model, correlation_id, gateway=None,
                         resolver=None, memory_context=None, **kw):
            calls.append((name, model))
            return AgentResult(agent=name, status=AgentStatus.OK, claims=[], warnings=[],
                               limitations=[], correlation_id=correlation_id,
                               narrative=f"{name} ok")
        return SimpleNamespace(answer=answer)

    monkeypatch.setattr(orch, "load_agent_module", fake_load)
    return calls


async def _run_orchestrator(question, llm, agent_models=None, model="default-model"):
    return await orch.run_orchestrator(
        question=question, history=None, llm=llm, model=model,
        correlation_id="luna-orch", gateway=SimpleNamespace(), resolver=RegistryResolver(),
        retrieval=None, memory_context=None, agent_models=agent_models, progress=None,
    )


async def test_per_agent_selection_reaches_only_the_chosen_specialist(recording_specialists):
    llm = KwargCapturingLLM()
    await _run_orchestrator("Show NSE and limit status for Thames Energy", llm,
                            agent_models={"nse-stress": LUNA})
    assert dict(recording_specialists) == {"nse-stress": LUNA, "limmon": "default-model"}


async def test_orchestrators_own_calls_honour_a_luna_selection(recording_specialists):
    """The router, the conversational reply and synthesis are separate call sites — cover them."""
    llm = KwargCapturingLLM()
    await _run_orchestrator("Hi there", llm, agent_models={"orchestrator": LUNA})
    assert llm.calls, "the conversational path must reach the model"
    assert llm.models() == {LUNA}
    assert llm.efforts() == {"none"}, f"an orchestrator call omitted the parameter: {llm.calls}"


async def test_orchestrator_defaults_are_untouched_when_nothing_is_selected(recording_specialists):
    llm = KwargCapturingLLM()
    await _run_orchestrator("Hi there", llm, agent_models=None, model=NANO)
    assert llm.models() == {NANO}
    assert llm.efforts() == {"<absent>"}
