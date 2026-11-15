"""The independent grounding evaluator (P58, narrowed by P60).

A second opinion on one turn, from a different provider than the one that answered so no model
audits itself. Its verdict is display-only: it never edits the narrative, `data_quality`, `severity`
or `limitations`, and it never blocks a response. Grounding is enforced by runtime code (the
tool-first guard) and computed in code; this exists so a user can *see* the check, not so it becomes
the check.

**What P60 changed.** P58 asked the model six questions against a 6-14k-character prompt carrying
every tool description, every claim and the whole answer. Four of those six were facts code already
held — `checks.py` now computes them, instantly and infallibly. The model is left the one question
code genuinely cannot answer: whether the arguments passed to those tools reflect what the user
actually asked about. Code can see `credit_risk.get_nse` received `counterparty_id=GS_001_NYC`; it
cannot judge whether that has anything to do with "Goldman Sachs". That is a language question.

The prompt fell to ~1.5k characters as a result, and the call from ~25s (with timeouts) to a few
seconds — but the reason to do it is that a code-computed fact restated by a model is weaker than
the fact (root rule 11, P46), not that it is slower.

Every failure path is soft: a timeout, a provider error or an unparseable reply yields the
code-computed checks with an `UNAVAILABLE` status, and the answer ships exactly as it was.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any, Optional

from chennai_platform.contracts import (
    AgentResult,
    AgentStatus,
    EvaluationCheck,
    EvaluationStatus,
    EvaluationVerdict,
)
from chennai_platform.observability import get_logger
from chennai_platform.shared.llm import CallOptions, chat_complete, parse_json_reply
from pydantic import BaseModel

from agents._runtime.context import ChatLLM, TurnRequest

from .checks import code_checks
from .roster import Roster, render

logger = get_logger("evaluator")

#: Guard against the 14k regression creeping back. Real turns measure ~4.0-4.6k (the system prompt
#: is ~2.8k of that, the roster ~1.3k), and 13.7k is what took 96s and timed out. Asserted in tests,
#: not enforced at runtime — a slightly long prompt should still be sent, not silently dropped.
MAX_PROMPT_CHARS = 8000

_SYSTEM = (
    "You audit ONE narrow aspect of an enterprise credit-risk assistant's answer: whether the "
    "ARGUMENTS it passed to its tools reflect what the user actually asked about.\n\n"
    "Everything else has already been checked in code and is not your job — whether a tool ran, "
    "whether claims carry provenance, whether failures were acknowledged. Do not re-judge those, "
    "and do not comment on whether the numbers are correct: you cannot see the tool results, and "
    "you must never speculate about the data.\n\n"
    "You are given the user's question, the recent conversation, the exact tool calls the runtime "
    "recorded with their arguments, and the specialists available. Judge:\n"
    "1. Do the arguments carry the entities, dates, scenarios and other specifics from the "
    "question (or from an earlier turn — a follow-up like 'and last month?' legitimately relies on "
    "a counterparty named earlier)?\n"
    "2. Did the question cover a domain that no specialist was consulted for? For example, a "
    "question about limit breaches answered without limmon.\n\n"
    "ENTITY ALIASES — read before judging. The counterparties here are fictional demo entities that "
    "carry real-world business names as ALIASES. Asking about 'Goldman Sachs' and receiving figures "
    "for 'Golden State Securities (demo)' is the resolver working correctly, not a mismatch: a "
    "resolution call in the ledger IS the system mapping the typed name onto its canonical entity. "
    "Treat a differing display name as CORRECT whenever a resolution call succeeded. A genuine "
    "problem looks different: no resolution at all, a resolution that failed, or arguments for "
    "something unrelated to what was asked.\n\n"
    "Reply with STRICT JSON and nothing else:\n"
    '{"arguments_match_question": true | false,\n'
    ' "detail": "one sentence on whether the arguments track the question",\n'
    ' "reason": "one or two plain sentences a business user would understand",\n'
    ' "clarification_suggested": "a question to ask the user, or null"}\n\n'
    "Suggest a clarification only when the question was genuinely under-specified."
)


def not_applicable_verdict(result: Optional[AgentResult] = None) -> EvaluationVerdict:
    """Code-filled verdict for a turn with no ledger and no claims. No model call is made.

    The reason is DERIVED from the turn, never a fixed sentence. A turn can reach here without
    having been conversational at all: an F2 ambiguity clarification asked the user to choose
    between candidates, and a specialist that timed out or refused left a real limitation behind.
    Telling a user that such a turn "required no tools and was answered conversationally" is a
    confident false statement about the system's own behaviour.
    """
    status = result.status if result is not None else None
    limitations = list(result.limitations) if result is not None else []
    consulted = list(result.agents_consulted) if result is not None else []

    if status in (AgentStatus.FAILED, AgentStatus.REFUSED) or limitations:
        reason = ("No grounded data was produced for this turn, so there is nothing to check. The "
                  "answer states that limitation rather than a figure.")
    elif consulted:
        reason = ("The specialists consulted returned no grounded claims and recorded no tool "
                  "calls, so there is nothing to check.")
    else:
        reason = ("This turn made no data claims and required no tools, so there is nothing to "
                  "ground.")
    return EvaluationVerdict(
        status=EvaluationStatus.NOT_APPLICABLE, tool_call_made=False, reason=reason,
    )


def _status_from(checks: list[EvaluationCheck]) -> EvaluationStatus:
    """Any failed check caps the verdict. Code checks are facts, so they bound the model's opinion."""
    if not checks:
        return EvaluationStatus.UNGROUNDED
    if all(c.passed for c in checks):
        return EvaluationStatus.GROUNDED
    if any(c.name == "tool_called" and not c.passed for c in checks):
        return EvaluationStatus.UNGROUNDED
    return EvaluationStatus.PARTIALLY_GROUNDED


@dataclass(frozen=True)
class EvaluatorDeps:
    """What one evaluation needs. ``timeout`` comes from ``Settings.timeouts.evaluator`` (P66) —
    the prompt is ~1.5k characters and a few seconds; a longer bound would only delay a hung call."""

    llm: ChatLLM
    model: str
    timeout: float
    roster: Roster | None = None
    reasoning_effort: str | None = None


class ArgumentsVerdict(BaseModel):
    """The model's JSON reply. Permissive: a missing field is defaulted below, not rejected here."""

    arguments_match_question: Any = None
    detail: Any = None
    reason: Any = None
    clarification_suggested: Any = None


def _build_user_message(request: TurnRequest, result: AgentResult, roster: Roster | None) -> str:
    ledger = "\n".join(
        f"{i}. agent={tc.agent} tool={tc.tool} arguments={json.dumps(tc.arguments, default=str)} "
        f"outcome={'ok' if tc.ok else 'FAILED' + (f' ({tc.error_code})' if tc.error_code else '')}"
        for i, tc in enumerate(result.tool_calls, start=1)
    ) or "(no tool calls were recorded this turn)"
    consulted = ", ".join(
        f"{a.agent} [{a.status.value}]" for a in result.agents_consulted
    ) or "(none — answered by the orchestrator alone)"
    # A follow-up carries its subject from an earlier turn, not from this question. Without these
    # a correct follow-up reads as an ungrounded guess.
    recent = "\n".join(
        f"{t.role}: {t.content[:200]}" for t in request.history[-4:]
    ) or "(no earlier turns)"
    return (
        f"USER QUESTION:\n{request.question}\n\n"
        f"EARLIER TURNS:\n{recent}\n\n"
        f"CONVERSATION MEMORY:\n{request.memory_context or '(none)'}\n\n"
        f"{render(roster)}\n\n"
        f"SPECIALISTS CONSULTED THIS TURN: {consulted}\n\n"
        f"TOOL CALLS ACTUALLY MADE (recorded by the runtime, in order):\n{ledger}"
    )


async def _ask_model(request: TurnRequest, result: AgentResult, deps: EvaluatorDeps) -> ArgumentsVerdict:
    """The model's one judgement. Raises on any failure; ``evaluate_grounding`` turns that soft.

    The prompt is built INSIDE the guarded call: a malformed roster must cost the opinion, never
    replace an already-computed answer with INTERNAL_ERROR.
    """
    messages = [{"role": "system", "content": _SYSTEM},
                {"role": "user", "content": _build_user_message(request, result, deps.roster)}]
    # The provider's own extension, not part of the chat-completions API. Some endpoints make
    # reasoning mandatory and slow by default; this keeps the call inside its budget.
    extra = {"reasoning": {"effort": deps.reasoning_effort}} if deps.reasoning_effort else None
    reply = await asyncio.wait_for(
        chat_complete(deps.llm, model=deps.model, messages=messages,
                      options=CallOptions(json_mode=True, extra_body=extra)),
        timeout=deps.timeout,
    )
    # raise_errors keeps today's exception type in the fail-soft reason (JSONDecodeError for non-JSON).
    return parse_json_reply(reply, ArgumentsVerdict, raise_errors=True)


def _verdict(checks: list[EvaluationCheck], opinion: ArgumentsVerdict, result: AgentResult,
             model: str) -> EvaluationVerdict:
    matched = bool(opinion.arguments_match_question)
    checks = [*checks, EvaluationCheck(
        name="arguments_match_question", passed=matched,
        detail=str(opinion.detail or "").strip() or "No detail given.",
    )]
    return EvaluationVerdict(
        status=_status_from(checks[:-1]) if matched else EvaluationStatus.PARTIALLY_GROUNDED,
        tool_call_made=bool(result.tool_calls),
        reason=str(opinion.reason or "").strip() or "No reason given.",
        checks=checks,
        clarification_suggested=opinion.clarification_suggested or None,
        # Stamped from configuration, never from the model's claim about itself.
        model=model,
    )


def _unavailable(checks: list[EvaluationCheck], result: AgentResult, model: str,
                 exc: Exception) -> EvaluationVerdict:
    # Exception TYPE only (P45): a provider error body can echo request headers, and this string is
    # rendered in the browser. The code checks still stand — they needed no model.
    return EvaluationVerdict(
        status=_status_from(checks), tool_call_made=bool(result.tool_calls),
        reason=(f"The code-computed grounding checks below all ran. The independent model's "
                f"opinion could not be obtained ({type(exc).__name__}); the answer itself is "
                "unaffected."),
        checks=checks, model=model,
    )


async def evaluate_grounding(request: TurnRequest, result: AgentResult, deps: EvaluatorDeps,
                             correlation_id: str = "") -> EvaluationVerdict:
    """Judge one turn. Returns the code-computed checks whatever the model does, never raising."""
    checks = code_checks(result)
    try:
        opinion = await _ask_model(request, result, deps)
    except asyncio.CancelledError:
        raise  # the client hung up; never convert a cancellation into a fake verdict
    except Exception as e:
        logger.info("evaluation partial: %s", type(e).__name__, extra={"correlation_id": correlation_id})
        return _unavailable(checks, result, deps.model, e)
    verdict = _verdict(checks, opinion, result, deps.model)
    logger.info("evaluation status=%s", verdict.status.value, extra={"correlation_id": correlation_id})
    return verdict
