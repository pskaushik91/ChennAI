"""The grounding checks that CODE computes, not a model (P60).

Most of what a grounding audit needs to establish is a fact, not a judgement: a tool either ran or
it did not, a claim either carries provenance or it does not, a failure was either acknowledged or
it was not. P58 asked an LLM all of it — including a question this module already answered in
Python and merely stated in the prompt, which the model then read back at a cost of tens of seconds.

That was slow, but the real objection is that it was weaker. Root rule 11 and P46 are explicit that
a classification the code computes is handed to whoever describes it and never re-derived from
prose, because code cannot be mistaken about `len(result.tool_calls)` and a model can. An audit
whose purpose is to show that answers are grounded should not itself rest on an opinion.

So code owns everything falsifiable here, and the model is left one genuinely fuzzy question
(`agents/evaluator/evaluator.py`): whether the arguments actually reflect what the user asked.
"""

from __future__ import annotations

from collections.abc import Callable

from chennai_platform.contracts import AgentResult, EvaluationCheck, ToolCallRecord

from agents._runtime.ledger import classify_kind
from agents.domain.tool_names import KnowledgeTool, RuntimeTool

#: Tools whose job is to turn a name the user typed into a canonical entity.
RESOLUTION_TOOLS = frozenset({RuntimeTool.RESOLVE, KnowledgeTool.RESOLVE_ENTITY})


def _fmt(names: list[str], limit: int = 4) -> str:
    head = ", ".join(names[:limit])
    return head + (f", and {len(names) - limit} more" if len(names) > limit else "")


def _is_code_resolution(call: ToolCallRecord) -> bool:
    """The orchestrator's in-code entity resolution (P74): identity, not a lookup of any data."""
    return call.agent == "orchestrator" and call.kind == "runtime" and call.tool in RESOLUTION_TOOLS


def _tool_called(result: AgentResult) -> EvaluationCheck:
    """1. Did anything actually run? The pivot the whole audit rests on.

    The orchestrator's code-side resolutions do not count: a turn whose only record is one of them
    fetched nothing, and must not pass as grounded (P74 review).
    """
    calls = [c for c in result.tool_calls if not _is_code_resolution(c)]
    tools = sorted({c.tool for c in calls})
    return EvaluationCheck(
        name="tool_called", passed=bool(calls),
        detail=(f"{len(calls)} tool call(s) recorded by the runtime: {_fmt(tools)}." if calls
                else "No tool was called, so this answer states no data from the source systems."),
    )


def _entity_resolved(result: AgentResult) -> EvaluationCheck | None:
    """2. Was the name the user typed mapped onto a canonical entity before anything was fetched?
    Absent is not a failure — plenty of questions name no entity at all."""
    resolutions = [c for c in result.tool_calls if c.tool in RESOLUTION_TOOLS]
    if not resolutions:
        return None
    ok = [c for c in resolutions if c.ok]
    return EvaluationCheck(
        name="entity_resolved", passed=bool(ok),
        detail=(f"{len(ok)} of {len(resolutions)} entity resolution(s) succeeded before data "
                "was fetched." if ok else "Entity resolution ran and did not identify the counterparty."),
    )


def _claim_provenance(result: AgentResult) -> EvaluationCheck | None:
    """3. Per-claim provenance is mandatory (root rule 4). Name the offenders rather than a count."""
    claims = result.claims
    if not claims:
        return None
    missing = [c.text[:70] for c in claims if not (c.source_system and c.tool and c.as_of_date)]
    return EvaluationCheck(
        name="claim_provenance", passed=not missing,
        detail=(f"All {len(claims)} claim(s) carry a source system, tool and as-of date."
                if not missing else f"{len(missing)} claim(s) are missing provenance: {_fmt(missing, 2)}"),
    )


def _claims_trace_to_calls(result: AgentResult) -> EvaluationCheck | None:
    """4. Every claim's tool must appear in the ledger, or the audit under-reports what ran — the
    same invariant the contract and cross-domain suites pin, surfaced to the reader."""
    if not result.claims:
        return None
    unrecorded = sorted({c.tool for c in result.claims} - {c.tool for c in result.tool_calls})
    return EvaluationCheck(
        name="claims_trace_to_recorded_calls", passed=not unrecorded,
        detail=("Every claim cites a tool that appears in the recorded ledger." if not unrecorded
                else f"Claims cite tools with no ledger entry: {_fmt(unrecorded)}."),
    )


def _failures_acknowledged(result: AgentResult) -> EvaluationCheck | None:
    """5. A tool failure that LOSES DATA must leave a visible limitation — silence is the dishonest
    case (root rule 3). Scoped to gateway calls and entity resolution: a failed `calculate` loses no
    source data (whether it was redone is check 6, P87), and a failed Atlatica lookup costs optional
    context (root rule 5). Demanding a limitation for those would put a false FAIL on any turn where one
    expression needed a second attempt — observed live. `classify_kind` derives the family from the
    tool name, so the classification cannot drift from the ledger's own."""
    calls = result.tool_calls
    failed = [c for c in calls
              if not c.ok and (classify_kind(c.tool) == "gateway" or c.tool in RESOLUTION_TOOLS)]
    if failed:
        labels = [f"{c.tool} ({c.error_code or 'failed'})" for c in failed]
        lims = result.limitations
        return EvaluationCheck(
            name="failures_acknowledged", passed=bool(lims),
            detail=(f"{len(failed)} tool call(s) failed — {_fmt(labels)} — and the answer reports "
                    f"{len(lims)} limitation(s)." if lims else
                    f"{len(failed)} tool call(s) failed — {_fmt(labels)} — but the answer reports "
                    "no limitation."),
        )
    if not calls:
        return None
    # Calculator failures are judged by `_calculations_completed`; only knowledge lookups are
    # described here, because losing one costs background context, never a figure (root rule 5).
    knowledge = [c for c in calls if not c.ok and classify_kind(c.tool) == "knowledge"]
    return EvaluationCheck(
        name="no_tool_failures", passed=True,
        detail=("Every data lookup returned successfully." if not knowledge else
                f"Every data lookup returned successfully. {len(knowledge)} knowledge-graph "
                f"lookup(s) ({_fmt([c.tool for c in knowledge])}) found nothing, which costs "
                "background context, not figures."),
    )


def _calculations_completed(result: AgentResult) -> EvaluationCheck | None:
    """6. Was every failed `calculate` followed by its own later success from the same agent (P87)?

    A calculation that failed and was never followed by a successful one is the case P60 missed:
    observed live, the expressions ranking the largest rise and fall failed as an agent's last two
    calls, and the answer still named them — so that ranking was the model's own reading, not the
    calculator's. The ledger cannot link a failure to the call that replaced it, so "followed by a
    later success" is the strongest thing it proves, and the wording claims no more than that.
    """
    calls = [c for c in result.tool_calls if c.tool == RuntimeTool.CALCULATE]
    failed = [c for c in calls if not c.ok]
    if not failed:
        return None
    # Each failure needs its OWN later success: one success never covers two failures, so two
    # failed ranking expressions followed by one unrelated difference still fail (P87 review).
    pending: dict[str, list[ToolCallRecord]] = {}
    for c in calls:
        queue = pending.setdefault(c.agent, [])
        if not c.ok:
            queue.append(c)
        elif queue:
            queue.pop(0)
    unrecovered = [c for queue in pending.values() for c in queue]
    if not unrecovered:
        return EvaluationCheck(
            name="calculations_completed", passed=True,
            detail=(f"{len(failed)} calculation(s) failed, and each was followed by a successful "
                    "calculation from the same agent."),
        )
    first = str(unrecovered[0].arguments.get("expression", ""))[:80]
    return EvaluationCheck(
        name="calculations_completed", passed=False,
        detail=(f"{len(unrecovered)} calculation(s) failed with no later successful calculation "
                f"to replace them — the first began `{first}`. Any ranking, total or change the answer states from "
                "that step was worked out by the model, not the calculator."),
    )


#: One function per check, in the order a reader would ask them (display order).
CHECKS: tuple[Callable[[AgentResult], EvaluationCheck | None], ...] = (
    _tool_called, _entity_resolved, _claim_provenance, _claims_trace_to_calls, _failures_acknowledged,
    _calculations_completed,
)


def code_checks(result: AgentResult) -> list[EvaluationCheck]:
    """Deterministic checks over one finished turn."""
    return [c for check in CHECKS if (c := check(result)) is not None]
