"""The grounding evaluator (P58) — its verdict, and above all its failure behaviour.

The evaluator is advisory. Every one of these tests exists to prove it cannot damage an answer:
a provider outage, a timeout, or a reply that is not JSON must all degrade to UNAVAILABLE with the
response otherwise untouched. No live model: a scripted client stands in.
"""

from __future__ import annotations

import asyncio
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

from agents.evaluator import evaluate_grounding, not_applicable_verdict  # noqa: E402

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


class _ScriptedLLM:
    """Returns one canned completion, or raises/hangs on demand."""

    def __init__(self, content: str = "", exc: Exception | None = None, hang: bool = False):
        self._content, self._exc, self._hang = content, exc, hang
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self._exc:
            raise self._exc
        if self._hang:
            await asyncio.sleep(60)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self._content))]
        )


def _grounded_result() -> AgentResult:
    return AgentResult(
        agent="orchestrator", status=AgentStatus.OK, correlation_id="c1", narrative="NSE is $2.1B.",
        claims=[Claim(text="NSE is $2.1B", value=2.1e9, unit="USD", source_system="madrisk-credit",
                      tool="credit_risk.get_nse", as_of_date="2026-03-31",
                      data_quality=DataQuality.COMPLETE)],
        tool_calls=[ToolCallRecord(agent="nse-stress", tool="credit_risk.get_nse",
                                   arguments={"counterparty_id": "CP-0001"}, ok=True)],
    )


async def test_valid_json_becomes_a_verdict():
    llm = _ScriptedLLM(
        '{"arguments_match_question":true,"detail":"CP-0001 matches the counterparty asked about.",'
        '"reason":"Tools were called with the counterparty from the question.",'
        '"clarification_suggested":null}'
    )
    v = await evaluate_grounding(question="NSE for CP-0001?", result=_grounded_result(),
                                 llm=llm, model="test-model")
    assert v.status == EvaluationStatus.GROUNDED
    assert v.tool_call_made is True
    # Code checks first, the model's one judgement last.
    assert v.checks[0].name == "tool_called"
    assert v.checks[-1].name == "arguments_match_question"
    assert v.clarification_suggested is None
    assert llm.calls[0]["response_format"] == {"type": "json_object"}


async def test_tool_call_made_comes_from_the_ledger_not_the_model():
    """The model may claim tools ran; the recorded ledger is what decides."""
    llm = _ScriptedLLM('{"arguments_match_question":true,"detail":"d","reason":"r"}')
    result = _grounded_result()
    result.tool_calls = []
    v = await evaluate_grounding(question="q", result=result, llm=llm, model="m")
    assert v.tool_call_made is False
    # An answer with claims but no recorded call cannot be reported as grounded.
    assert v.status == EvaluationStatus.UNGROUNDED


async def test_malformed_json_still_returns_the_code_computed_checks():
    """P60: the checks are code-computed, so a broken model costs the opinion, not the audit."""
    v = await evaluate_grounding(question="q", result=_grounded_result(),
                                 llm=_ScriptedLLM("not json at all"), model="m")
    assert v.status == EvaluationStatus.GROUNDED  # every code check still passed
    assert [c.name for c in v.checks] == ["tool_called", "claim_provenance",
                                          "claims_trace_to_recorded_calls", "no_tool_failures"]
    assert "JSONDecodeError" in v.reason
    assert "answer itself is unaffected" in v.reason


async def test_provider_error_leaks_only_the_exception_type():
    secret = "Bearer sk-or-v1-supersecret leaked in the provider body"
    v = await evaluate_grounding(question="q", result=_grounded_result(),
                                 llm=_ScriptedLLM(exc=RuntimeError(secret)), model="m")
    assert "RuntimeError" in v.reason
    assert "sk-or-v1" not in v.reason and secret not in v.reason
    assert v.checks, "code checks must survive a provider outage"


async def test_timeout_keeps_the_code_checks(monkeypatch):
    import agents.evaluator.evaluator as ev

    monkeypatch.setattr(ev, "EVALUATOR_TIMEOUT_SECONDS", 0.05)
    v = await ev.evaluate_grounding(question="q", result=_grounded_result(),
                                    llm=_ScriptedLLM(hang=True), model="m")
    assert "TimeoutError" in v.reason
    assert any(c.name == "tool_called" and c.passed for c in v.checks)


async def test_cancellation_is_reraised_never_turned_into_a_verdict():
    """A client hanging up must not be reported to anyone as a completed check."""
    llm = _ScriptedLLM(exc=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        await evaluate_grounding(question="q", result=_grounded_result(), llm=llm, model="m")


async def test_prompt_carries_context_and_arguments_but_no_tool_results():
    llm = _ScriptedLLM('{"arguments_match_question":true,"detail":"d","reason":"r"}')
    await evaluate_grounding(
        question="and last month?", result=_grounded_result(), llm=llm, model="m",
        history=[{"role": "user", "content": "NSE for Zenith Capital?"}],
        memory_context="user is watching Zenith Capital",
    )
    sent = llm.calls[0]["messages"][1]["content"]
    assert "CP-0001" in sent                    # arguments are shown
    assert "Zenith Capital" in sent             # earlier turn + memory, so follow-ups aren't
    assert "user is watching Zenith" in sent    # mistaken for ungrounded guesses
    assert "2100000000" not in sent             # raw tool payloads are not


def test_not_applicable_is_code_filled_and_makes_no_call():
    v = not_applicable_verdict()
    assert v.status == EvaluationStatus.NOT_APPLICABLE
    assert v.tool_call_made is False
    assert "required no tools" in v.reason


def test_not_applicable_reason_is_derived_from_the_turn():
    """The same skip branch catches a greeting, an F2 clarification and a timed-out specialist.
    One fixed sentence cannot honestly describe all three."""
    failed = AgentResult(agent="orchestrator", status=AgentStatus.FAILED, correlation_id="c1",
                         limitations=["The nse-stress specialist did not respond."])
    assert "conversational" not in not_applicable_verdict(failed).reason.lower()

    refused = AgentResult(agent="orchestrator", status=AgentStatus.REFUSED, correlation_id="c1")
    assert "conversational" not in not_applicable_verdict(refused).reason.lower()

    greeting = AgentResult(agent="orchestrator", status=AgentStatus.OK, correlation_id="c1")
    assert "required no tools" in not_applicable_verdict(greeting).reason


async def test_tool_call_made_reads_from_the_ledger_on_the_failure_path():
    """It used to hard-code True, contradicting the rule stated elsewhere in the same file:
    the ledger is the authority on whether a tool ran."""
    result = _grounded_result()
    result.tool_calls = []
    v = await evaluate_grounding(question="q", result=result,
                                 llm=_ScriptedLLM(exc=RuntimeError("down")), model="m")
    assert v.tool_call_made is False



async def test_a_broken_prompt_build_still_fails_soft():
    """Prompt construction used to sit outside the try, so a malformed roster raised straight
    through the orchestrator into the API's blanket handler — replacing a correct, already-computed
    answer with INTERNAL_ERROR. The advisory check must never be able to destroy the answer."""
    class _Exploding(dict):
        def get(self, *a, **kw):
            raise ValueError("roster is corrupt")

    # Must be non-empty: `render()` returns early on a falsy roster and never calls .get().
    corrupt = _Exploding(agents={"nse-stress": "x"})
    v = await evaluate_grounding(
        question="q", result=_grounded_result(),
        llm=_ScriptedLLM('{"arguments_match_question":true,"detail":"d","reason":"r"}'),
        model="m", roster=corrupt,
    )
    # P60: the code checks needed no prompt, so they survive. Only the opinion is lost.
    assert "ValueError" in v.reason
    assert v.status == EvaluationStatus.GROUNDED
    assert any(c.name == "tool_called" and c.passed for c in v.checks)
    assert not any(c.name == "arguments_match_question" for c in v.checks)


async def test_the_prompt_carries_the_ledger_and_roster_but_not_the_answer():
    """P60's whole point: the model sees the arguments and who could have been asked, and nothing
    it does not need. The narrative, the claim list and 28 tool descriptions are all gone."""
    from agents.evaluator import build_roster

    llm = _ScriptedLLM('{"arguments_match_question":true,"detail":"d","reason":"r"}')
    result = _grounded_result()
    result.narrative = "SENTINEL_NARRATIVE " * 50
    await evaluate_grounding(question="NSE for CP-0001?", result=result, llm=llm, model="m",
                             roster=build_roster())
    sent = llm.calls[0]["messages"][1]["content"]

    assert "CP-0001" in sent                       # the arguments, which are the point
    assert "credit_risk.get_nse" in sent           # the ledger
    assert "nse-stress" in sent                    # the roster, for "who wasn't asked"
    assert "SENTINEL_NARRATIVE" not in sent        # the answer text is not sent
    assert "Use for:" not in sent                  # no tool descriptions


async def test_the_prompt_stays_small_enough_to_be_fast():
    """A guard on the regression that caused this rewrite: at 13.7k characters a live evaluation
    took 96s and timed out inline. Measured at ~1.5k it is a few seconds."""
    import agents.evaluator.evaluator as ev
    from agents.evaluator import build_roster

    # Shaped like a real cross-domain turn: a long answer, many claims, a full ledger. The
    # earlier version of this test used a bare fixture and would have passed at any prompt size.
    result = _grounded_result()
    result.narrative = "x" * 20000
    result.claims = list(result.claims) * 25
    result.tool_calls = [
        ToolCallRecord(agent=a, tool=t, arguments={"counterparty_id": "GS_001_NYC",
                                                   "as_of_date": "2026-07-01"}, ok=True)
        for a, t in [("nse-stress", "resolve_counterparty"), ("nse-stress", "credit_risk.get_nse"),
                     ("nse-stress", "calculate"), ("limmon", "resolve_counterparty"),
                     ("limmon", "limits.get_status"), ("limmon", "limits.get_breaches"),
                     ("limmon", "lineage.get_metadata"), ("limmon", "calculate"),
                     ("orchestrator", "atlatica.search"), ("orchestrator", "atlatica.concept")]
    ]
    msg = ev._build_user_message("Compare NSE with limit breaches", result, build_roster(),
                                 [{"role": "user", "content": "y" * 500}], "z" * 500)
    total = len(ev._SYSTEM) + len(msg)
    assert total < ev.MAX_PROMPT_CHARS, f"evaluator prompt grew to {total} chars"
