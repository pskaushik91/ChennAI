"""Narration: the model writes the answer from the COMPLETE grounded data (T4.4; P11, P46).

Runs the one tool loop with ONLY the ``calculate`` tool, so aggregates and ratios are computed
exactly — the model supplies the expression, the runtime does the math — and every calculation is
recorded on the ledger (P58).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from chennai_platform.contracts import AgentErrorCode, Claim
from chennai_platform.contracts.retrieval import ResolvedEntity

from .context import RunContext, TurnRequest
from .gateway import ToolInvocation
from .results import material_findings_directive
from .spec import AgentSpec
from .tool_loop import LoopSpec, ToolCall, run_tool_loop
from .tools import RuntimeTool, calculate, calculator_tool, extract_rows

#: Calculator round-trips before the model is asked for its answer with what it has.
NARRATION_ITERS: Final = 6


@dataclass(frozen=True)
class Grounding:
    """Everything the data loop established this turn."""

    data: Mapping[str, Any]                      # tool name -> its result(s), from the guard
    resolutions: Mapping[str, ResolvedEntity]    # business alias the user typed -> canonical entity
    warnings: Sequence[str]                      # code-computed material findings (P46)


def _present(resolutions: Mapping[str, ResolvedEntity], data: Mapping[str, Any]) -> dict[str, ResolvedEntity]:
    """Only the resolutions whose entity actually appears in the fetched data.

    Entities the orchestrator resolved in code (P74) reach every routed specialist, including one
    whose fetch for that entity failed or never ran. Telling the narrator "the rows below ARE this
    counterparty's data" for an entity with no rows would push it to misattribute or invent.
    """
    blob = json.dumps(dict(data), default=str)
    return {alias: r for alias, r in resolutions.items() if f'"{r.counterparty_id}"' in blob}


def _entity_note(resolutions: Mapping[str, ResolvedEntity]) -> str:
    # Entity resolution already happened in the tool loop. Without this the model can see the
    # business name in the question ("Goldman Sachs") next to the demo display name in the rows
    # ("Golden State Securities (demo)") and wrongly conclude the entity is absent.
    if not resolutions:
        return ""
    pairs = "; ".join(f"'{alias}' IS {r.counterparty_id} ({r.display_name})"
                      for alias, r in resolutions.items())
    return (
        f"\n\nENTITY RESOLUTION (already performed this turn — treat as fact): {pairs}. "
        "The rows below ARE this counterparty's data. Never say the entity is missing from "
        "the dataset, and never ask the user to confirm the mapping — answer directly, using "
        "the display name."
    )


def _messages(spec: AgentSpec, request: TurnRequest, grounding: Grounding) -> list[dict]:
    mem = (f"\n\nConversation memory (for continuity, not a data source):\n{request.memory_context}"
           if request.memory_context else "")
    return [
        {"role": "system", "content": spec.narration_system},
        {"role": "user", "content": (
            f"User question: {request.question}"
            f"{_entity_note(_present(grounding.resolutions, grounding.data))}{mem}\n\n"
            f"Complete grounded data fetched live from source systems (JSON):\n"
            f"{json.dumps(dict(grounding.data), indent=2, default=str)}"
            f"{material_findings_directive(list(grounding.warnings))}"
        )},
    ]


async def narrate(spec: AgentSpec, request: TurnRequest, ctx: RunContext, model: str,
                  grounding: Grounding, invocations: list[ToolInvocation]) -> str:
    """The answer, written over the grounded data; each calculation lands on ``invocations``."""
    calc_names = {"rows": extract_rows(grounding.data, spec.row_list_keys), "data": dict(grounding.data)}

    async def dispatch(call: ToolCall) -> dict:
        is_calc = call.name == RuntimeTool.CALCULATE
        result = (calculate(str(call.arguments.get("expression", "")), calc_names) if is_calc
                  else {"ok": False, "error": "unknown tool"})
        # The aggregate the answer quotes was computed HERE; recording it (P58) is what lets the
        # audit show the exact expression behind a total the user is reading.
        invocations.append(ToolInvocation(
            tool=RuntimeTool.CALCULATE if is_calc else call.name,
            ok=bool(result.get("ok", False)), arguments=dict(call.arguments),
            error_code=None if result.get("ok") else AgentErrorCode.CALC_ERROR,
        ))
        return result

    outcome = await run_tool_loop(ctx.llm, model=model, messages=_messages(spec, request, grounding),
                                  spec=LoopSpec(tools=[calculator_tool(spec.calculator_field_hint).descriptor],
                                                dispatch=dispatch, max_iters=NARRATION_ITERS,
                                                finalize_on_exhaustion=True))
    return outcome.text


def fallback_narrative(claims: Sequence[Claim]) -> str:
    """Used when narration fails: the code-built claims themselves, never anything invented."""
    return "\n".join(f"- {c.text} (source: {c.source_system}, as of {c.as_of_date})" for c in claims)
