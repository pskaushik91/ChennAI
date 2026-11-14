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
from typing import Any, Optional

from chennai_platform.contracts import (
    AgentResult,
    AgentStatus,
    EvaluationCheck,
    EvaluationStatus,
    EvaluationVerdict,
)
from chennai_platform.observability import get_logger
from chennai_platform.shared import model_call_kwargs
from chennai_platform.shared.settings import load_settings

from .checks import code_checks
from .roster import render

logger = get_logger("evaluator")

#: The prompt is now ~1.5k characters, and measured latency is a few seconds. 45s existed to cover a
#: 14k prompt that no longer exists; leaving it there would just delay a hung call.
#: From config/services.toml (+ EVALUATOR_TIMEOUT_SECONDS) via load_settings() (P66); a module
#: constant only until T4.7, because tests patch it.
EVALUATOR_TIMEOUT_SECONDS = load_settings().timeouts.evaluator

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


def _build_user_message(
    question: str, result: AgentResult, roster: Optional[dict],
    history: Optional[list[dict]], memory_context: Optional[str],
) -> str:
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
        f"{t.get('role', 'user')}: {str(t.get('content', ''))[:200]}" for t in (history or [])[-4:]
    ) or "(no earlier turns)"

    return (
        f"USER QUESTION:\n{question}\n\n"
        f"EARLIER TURNS:\n{recent}\n\n"
        f"CONVERSATION MEMORY:\n{memory_context or '(none)'}\n\n"
        f"{render(roster)}\n\n"
        f"SPECIALISTS CONSULTED THIS TURN: {consulted}\n\n"
        f"TOOL CALLS ACTUALLY MADE (recorded by the runtime, in order):\n{ledger}"
    )


async def evaluate_grounding(
    question: str,
    result: AgentResult,
    llm: Any,
    model: str,
    roster: Optional[dict] = None,
    history: Optional[list[dict]] = None,
    memory_context: Optional[str] = None,
    correlation_id: str = "",
    reasoning_effort: Optional[str] = None,
) -> EvaluationVerdict:
    """Judge one turn. Returns the code-computed checks whatever the model does, never raising."""
    checks = code_checks(result)
    base_status = _status_from(checks)
    tool_call_made = bool(result.tool_calls)

    try:
        # Prompt construction is INSIDE the try. Outside it, a malformed roster would raise straight
        # through `run_orchestrator` into the API's blanket handler, and a fully grounded answer
        # that was already computed would be replaced by INTERNAL_ERROR — the advisory check
        # destroying the very thing it was added to reassure people about.
        messages = [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": _build_user_message(
                question, result, roster, history, memory_context)},
        ]
        extra: dict = {}
        if reasoning_effort:
            # The provider's own extension, not part of the chat-completions API. Some endpoints
            # make reasoning mandatory and slow by default; this keeps the call inside its budget.
            extra["extra_body"] = {"reasoning": {"effort": reasoning_effort}}
        resp = await asyncio.wait_for(
            llm.chat.completions.create(
                model=model, temperature=0, response_format={"type": "json_object"},
                messages=messages,
                # Binding for every create() site in the repo (platform/CLAUDE.md). A no-op for an
                # unlisted model, which the evaluator's normally is.
                **model_call_kwargs(model),
                **extra,
            ),
            timeout=EVALUATOR_TIMEOUT_SECONDS,
        )
        data = json.loads(resp.choices[0].message.content or "{}")
        matched = bool(data.get("arguments_match_question"))
        checks.append(EvaluationCheck(
            name="arguments_match_question",
            passed=matched,
            detail=str(data.get("detail") or "").strip() or "No detail given.",
        ))
        verdict = EvaluationVerdict(
            status=base_status if matched else EvaluationStatus.PARTIALLY_GROUNDED,
            tool_call_made=tool_call_made,
            reason=str(data.get("reason") or "").strip() or "No reason given.",
            checks=checks,
            clarification_suggested=data.get("clarification_suggested") or None,
            # Stamped from configuration, never from the model's claim about itself.
            model=model,
        )
        logger.info("evaluation status=%s", verdict.status.value,
                    extra={"correlation_id": correlation_id})
        return verdict
    except asyncio.CancelledError:
        raise  # the client hung up; never convert a cancellation into a fake verdict
    except Exception as e:
        # Exception TYPE only (P45): a provider error body can echo request headers, and this
        # string is rendered in the browser. The code checks still stand — they needed no model.
        logger.info("evaluation partial: %s", type(e).__name__,
                    extra={"correlation_id": correlation_id})
        return EvaluationVerdict(
            status=base_status,
            tool_call_made=tool_call_made,
            reason=(f"The code-computed grounding checks below all ran. The independent model's "
                    f"opinion could not be obtained ({type(e).__name__}); the answer itself is "
                    "unaffected."),
            checks=checks,
            model=model,
        )
