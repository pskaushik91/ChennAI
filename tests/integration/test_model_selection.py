"""Deterministic proof that the model the user picks is the model actually requested (P50/P51/P85).

No network: a capturing LLM double records the kwargs of every ``chat.completions.create()`` call.
That is the only way to test this offline, because the thing under test *is* the outgoing request.
P50's ``gpt-5.6-luna`` rejected function tools unless ``reasoning_effort="none"`` was sent; no model
selectable today needs a quirk (P85), so the quirk mechanism is exercised against an INJECTED
``[selectable.call_kwargs]`` table rather than a fake entry in the committed config.

Live counterparts (they cover what a double cannot — that the provider still behaves this way):
``scripts/live_model_check.py`` (``make model-check``) and the non-default-model turn in
``scripts/live_smoke.py``.

Self-falsification: delete ``**model_call_kwargs(model)`` from the one call site,
``chennai_platform.shared.llm.chat_complete`` (P69), and
``test_every_quirked_call_sends_its_kwargs`` fails.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from chennai_platform.contracts import AgentResult, AgentStatus

from agents._runtime.resolver import RegistryResolver
from agents.load import load_agent_module
from agents.orchestrator import fanout
from tests._helpers import answer_via, orchestrate_via

pytestmark = pytest.mark.anyio

DEFAULT = "meta/muse-ember-1.1"
ALT = "openai/gpt-6-luna"
#: A test-only model name carrying a test-only quirk. Never a real model: a real name here would
#: read as a claim about that provider (P85).
QUIRKED = "quirked-test-model"
QUIRK = {"reasoning_effort": "none"}


@pytest.fixture()
def quirk_table(monkeypatch):
    """Inject a one-entry `[selectable.call_kwargs]` table for QUIRKED."""
    from chennai_platform.shared import llm as llm_module
    monkeypatch.setattr(llm_module, "model_call_kwargs_table", lambda: {QUIRKED: dict(QUIRK)})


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


async def test_every_quirked_call_sends_its_kwargs(quirk_table):
    llm = KwargCapturingLLM(_nse_script())
    result = await answer_via(load_agent_module("nse-stress"),
        question="Is our Goldman Sachs stress exposure within limits?",
        history=None, llm=llm, model=QUIRKED, correlation_id="quirk-cid-1",
    )
    assert result.status == AgentStatus.OK and result.claims, "the run must actually do work"

    assert llm.calls, "expected at least one model call"
    assert llm.models() == {QUIRKED}, f"a call used the wrong model: {llm.models()}"
    # The whole point: NOT just the first call, and specifically including the tool-bearing ones.
    assert llm.efforts() == {"none"}, f"a quirked call omitted reasoning_effort: {llm.calls}"
    assert any(c["has_tools"] for c in llm.calls), "expected tool-bearing calls in this flow"
    assert all(c["reasoning_effort"] == "none" for c in llm.calls if c["has_tools"])


@pytest.mark.parametrize("model", [DEFAULT, ALT])
async def test_unquirked_calls_are_left_completely_untouched(quirk_table, model):
    """Proves the shim is model-keyed rather than a blanket parameter on every request. The real
    selectable models are unquirked, and Muse Ember refuses reasoning_effort="none" outright."""
    llm = KwargCapturingLLM(_nse_script())
    result = await answer_via(load_agent_module("nse-stress"),
        question="Is our Goldman Sachs stress exposure within limits?",
        history=None, llm=llm, model=model, correlation_id="plain-cid-1",
    )
    assert result.status == AgentStatus.OK
    assert llm.models() == {model}
    assert llm.efforts() == {"<absent>"}, f"{model} must send no reasoning_effort: {llm.calls}"


# --- Tier 1b: per-agent fan-out through the orchestrator ----------------------------------------


@pytest.fixture()
def recording_specialists(monkeypatch):
    """Replace specialists with recorders so model threading is observable without a stack."""
    calls: list[tuple[str, str]] = []

    def fake_load(name):
        async def answer(request, ctx, guard=None):
            model, correlation_id = ctx.model_for(name, request), ctx.correlation_id
            calls.append((name, model))
            return AgentResult(agent=name, status=AgentStatus.OK, claims=[], warnings=[],
                               limitations=[], correlation_id=correlation_id,
                               narrative=f"{name} ok")
        return SimpleNamespace(answer=answer)

    monkeypatch.setattr(fanout, "load_agent_module", fake_load)
    return calls


async def _run_orchestrator(question, llm, agent_models=None, model="default-model"):
    return await orchestrate_via(
        question=question, history=None, llm=llm, model=model,
        correlation_id="model-orch", gateway=SimpleNamespace(), resolver=RegistryResolver(),
        retrieval=None, memory_context=None, agent_models=agent_models, progress=None,
    )


async def test_per_agent_selection_reaches_only_the_chosen_specialist(recording_specialists):
    llm = KwargCapturingLLM()
    await _run_orchestrator("Show NSE and limit status for Thames Energy", llm,
                            agent_models={"nse-stress": ALT})
    assert dict(recording_specialists) == {"nse-stress": ALT, "limmon": "default-model"}


async def test_orchestrators_own_calls_honour_a_quirked_selection(recording_specialists, quirk_table):
    """The router, the conversational reply and synthesis are separate call sites — cover them."""
    llm = KwargCapturingLLM()
    await _run_orchestrator("Hi there", llm, agent_models={"orchestrator": QUIRKED})
    assert llm.calls, "the conversational path must reach the model"
    assert llm.models() == {QUIRKED}
    assert llm.efforts() == {"none"}, f"an orchestrator call omitted the parameter: {llm.calls}"


async def test_orchestrator_defaults_are_untouched_when_nothing_is_selected(recording_specialists):
    llm = KwargCapturingLLM()
    await _run_orchestrator("Hi there", llm, agent_models=None, model=DEFAULT)
    assert llm.models() == {DEFAULT}
    assert llm.efforts() == {"<absent>"}
