"""The orchestrator attaches an audit to every turn, and never lets it change the answer (P58).

`run_orchestrator` is a thin wrapper over `_orchestrate` precisely because the latter has five
distinct return points (conversational, lineage, clarification, single-domain, cross-domain merge).
These tests drive the wrapper rather than the body, so a future exit point that skips the audit
shows up here.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
from chennai_platform.contracts import (  # noqa: E402
    AgentResult,
    AgentStatus,
    Claim,
    DataQuality,
    EvaluationStatus,
    ToolCallRecord,
)

import agents.orchestrator.orchestrator as orch  # noqa: E402

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _result(claims=(), tool_calls=(), status=AgentStatus.OK) -> AgentResult:
    return AgentResult(agent="orchestrator", status=status, correlation_id="c1", narrative="n",
                       claims=list(claims), tool_calls=list(tool_calls))


_CLAIM = Claim(text="x", source_system="madrisk-credit", tool="credit_risk.get_nse",
               as_of_date="2026-03-31", data_quality=DataQuality.COMPLETE)
_CALL = ToolCallRecord(agent="nse-stress", tool="credit_risk.get_nse",
                       arguments={"counterparty_id": "CP-1"}, ok=True)


class _VerdictLLM:
    def __init__(self):
        self.called = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.called += 1
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content='{"arguments_match_question":true,"detail":"d","reason":"ok"}'))])


async def _run(monkeypatch, inner: AgentResult, **kwargs):
    async def _fake(*a, **kw):
        return inner

    monkeypatch.setattr(orch, "_orchestrate", _fake)
    return await orch.run_orchestrator(question="q", history=None, llm=None, model="m",
                                       correlation_id="c1", **kwargs)


async def test_a_grounded_turn_is_evaluated(monkeypatch):
    llm = _VerdictLLM()
    out = await _run(monkeypatch, _result([_CLAIM], [_CALL]),
                     evaluator_llm=llm, evaluator_model="eval-model")
    assert llm.called == 1
    assert out.evaluation.status == EvaluationStatus.GROUNDED


async def test_a_conversational_turn_is_not_applicable_and_calls_no_model(monkeypatch):
    llm = _VerdictLLM()
    out = await _run(monkeypatch, _result(), evaluator_llm=llm, evaluator_model="eval-model")
    assert llm.called == 0
    assert out.evaluation.status == EvaluationStatus.NOT_APPLICABLE
    assert "required no tools" in out.evaluation.reason


async def test_a_failed_turn_with_no_ledger_is_not_called_conversational(monkeypatch):
    """A specialist that timed out leaves no tool calls, so it lands in the same skip branch as a
    greeting. Telling the user it "required no tools and was answered conversationally" would be a
    confident false statement about a turn that was a data question and did fail."""
    from chennai_platform.contracts import AgentConsulted

    inner = _result([], [], status=AgentStatus.FAILED)
    inner.limitations = ["The nse-stress specialist did not respond within 90s."]
    inner.agents_consulted = [AgentConsulted(agent="nse-stress", status=AgentStatus.FAILED)]
    out = await _run(monkeypatch, inner, evaluator_llm=_VerdictLLM(),
                     evaluator_model="eval-model")
    assert out.evaluation.status == EvaluationStatus.NOT_APPLICABLE
    assert "conversational" not in out.evaluation.reason.lower()
    assert "no grounded data" in out.evaluation.reason.lower()


async def test_a_FAILED_data_turn_is_still_evaluated(monkeypatch):
    """No claims, but tools ran — exactly the turn worth checking: did the system try, did the
    tool fail, is the limitation honest? A 'conversational route' test would have skipped it."""
    llm = _VerdictLLM()
    failed_call = ToolCallRecord(agent="nse-stress", tool="credit_risk.get_nse",
                                 arguments={"counterparty_id": "CP-1"}, ok=False,
                                 error_code="UPSTREAM_UNAVAILABLE")
    out = await _run(monkeypatch, _result([], [failed_call], status=AgentStatus.FAILED),
                     evaluator_llm=llm, evaluator_model="eval-model")
    assert llm.called == 1
    # A failed call with no limitation is a code check that fails, so the verdict cannot be
    # GROUNDED however cheerful the model is. The point is that it RAN.
    assert out.evaluation.status == EvaluationStatus.PARTIALLY_GROUNDED


async def test_an_unconfigured_evaluator_leaves_the_answer_untouched(monkeypatch):
    inner = _result([_CLAIM], [_CALL])
    out = await _run(monkeypatch, inner)
    assert out.evaluation is None
    assert out.narrative == "n" and out.claims == [_CLAIM] and out.status == AgentStatus.OK


async def test_a_broken_evaluator_never_alters_the_answer(monkeypatch):
    class _Boom:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._c))

        async def _c(self, **kw):
            raise RuntimeError("provider down")

    out = await _run(monkeypatch, _result([_CLAIM], [_CALL]),
                     evaluator_llm=_Boom(), evaluator_model="eval-model")
    # P60: the code checks needed no provider, so the audit survives; only the opinion is lost.
    assert out.evaluation.status == EvaluationStatus.GROUNDED
    assert "could not be obtained" in out.evaluation.reason
    assert out.status == AgentStatus.OK
    assert out.narrative == "n"
    assert out.limitations == []          # never appends a limitation
    assert out.claims == [_CLAIM]         # never drops a grounded claim


async def test_the_evaluating_progress_stage_fires_before_final(monkeypatch):
    stages: list[str] = []
    await _run(monkeypatch, _result([_CLAIM], [_CALL]), evaluator_llm=_VerdictLLM(),
               evaluator_model="eval-model",
               progress=lambda stage, agent, status: stages.append(stage))
    assert stages == ["evaluating"]


async def test_a_raising_progress_callback_does_not_break_the_turn(monkeypatch):
    def _boom(stage, agent, status):
        raise RuntimeError("telemetry down")

    out = await _run(monkeypatch, _result([_CLAIM], [_CALL]), evaluator_llm=_VerdictLLM(),
                     evaluator_model="eval-model", progress=_boom)
    assert out.evaluation.status == EvaluationStatus.GROUNDED


async def test_unconfigured_evaluator_leaves_evaluation_null_on_EVERY_turn(monkeypatch):
    """Switching the feature off must be uniform. Checking `not_applicable` first would have left
    conversational turns with a stray NOT_APPLICABLE while data turns got null — a difference the
    README explicitly promises does not exist."""
    conversational = await _run(monkeypatch, _result())
    data = await _run(monkeypatch, _result([_CLAIM], [_CALL]))
    assert conversational.evaluation is None
    assert data.evaluation is None
