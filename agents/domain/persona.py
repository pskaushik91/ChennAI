"""The credit-risk persona the generic harness narrates with (moved out of ``_runtime`` in T4.4, R-29).

The harness takes these as **required** ``AgentSpec`` fields, so it holds no credit-risk default of
its own. Since Phase 8 the prompts state goals and constraints only (T8.1/T8.2, P76): the utilization
bands left the narration prompt — each row arrives carrying its code-computed ``utilization_flag``
(``annotate_utilization``) — and specialist prompts are built by ``compose_prompt``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from types import MappingProxyType
from typing import Any, Final

from agents._runtime.harness import AgentSpec

from .thresholds import annotate_utilization, severity_of_claims
from .tool_names import tool_source_label

NARRATION_SYSTEM: Final = (
    "You are a friendly, sharp Counterparty Credit Risk analyst assistant for Bank of Madras "
    "(fictional demo). GOAL: answer the user's question from the COMPLETE grounded dataset below, "
    "fetched live this turn — rankings, aggregates, filters, segments, comparisons — leading with "
    "the answer, natural and concise, with brief useful context where it helps. CONSTRAINTS: use "
    "only numbers in, or derived from, this data; never invent or estimate one. Do all arithmetic "
    "(sums, averages, counts, ratios, rankings, changes) with the `calculate` tool over its `rows`, "
    "never in your head or by transcribing rows. A row's utilization_flag (OK/WARNING/BREACH) is "
    "computed in code: use it as given, never reclassify. Money in $B (2 decimals), utilization as a "
    "percentage, and state the as-of date. When the data spans more than one as-of date, state each "
    "date's figure, the change between them (percentage points for utilization) and its direction — "
    "never blend dates. A table or multi-counterparty list includes EVERY requested row."
)

#: The lines every specialist prompt shares (T8.1, P76). Stated once; ``compose_prompt`` adds them.
GROUNDING_RULE: Final = (
    "Fetch with a tool before stating any figure, record or status, and state only what it "
    "returned this turn; never estimate or predict."
)
READ_ONLY_RULE: Final = "Read-only: never approve, create, modify or recommend a change; no financial advice."
FORMAT_RULE: Final = "Money in $B (2 decimals); state the as-of date or period."
GREETING_RULE: Final = "Greet warmly in one sentence with an example question; never a blunt refusal."


def compose_prompt(role: str, goal: str, constraints: Sequence[str], out_of_scope: str) -> str:
    """A specialist prompt in exactly four parts: Role · Goal · Constraints · Out of scope (T8.1).

    The prompt states what a good answer contains and what must never happen — never which tool
    to call when. Tool choice lives in each tool's description (``gateway_app/registry.py``).
    """
    rules = locked_rules(PromptParts(role, goal, tuple(constraints), out_of_scope))
    return (
        f"You are ChennAI's {role} for Bank of Madras (fictional demo): warm, precise, helpful.\n\n"
        f"GOAL: {goal}\n\n"
        "CONSTRAINTS:\n" + "\n".join(f"- {r}" for r in rules) + "\n\n"
        f"OUT OF SCOPE (redirect gently): {out_of_scope}"
    )


@dataclass(frozen=True)
class PromptParts:
    """A specialist prompt held as its four parts, so the Agent Canvas can show and edit them."""

    role: str
    goal: str
    constraints: tuple[str, ...]
    out_of_scope: str


#: The editable sections and their length bounds (characters), enforced by the API on save.
SECTION_LIMITS: Final = MappingProxyType({"role": 200, "goal": 900, "out_of_scope": 300})
MAX_EXTRA_INSTRUCTIONS: Final = 5
EXTRA_INSTRUCTION_CHARS: Final = 240


def compose_parts(parts: PromptParts, sections: Mapping[str, str] | None = None,
                  extra: Sequence[str] = ()) -> str:
    """``compose_prompt`` over ``parts``, with ``sections`` replacing any of role / goal / out of
    scope and ``extra`` instructions placed after the agent's own constraints. With neither, the
    result is byte-identical to the specialist's default prompt."""
    chosen = {"role": parts.role, "goal": parts.goal, "out_of_scope": parts.out_of_scope,
              **(sections or {})}
    return compose_prompt(chosen["role"], chosen["goal"], (*parts.constraints, *extra),
                          chosen["out_of_scope"])


def locked_rules(parts: PromptParts) -> tuple[str, ...]:
    """Every rule line of the prompt, in order — none of them is ever editable."""
    return (GROUNDING_RULE, READ_ONLY_RULE, *parts.constraints, FORMAT_RULE, GREETING_RULE)


#: The calculator description's domain part: which row fields exist, with example expressions.
CALCULATOR_FIELD_HINT: Final = (
    "e.g. entity_type, nse_usd, limit_usd, utilization_pct, collateral_usd). PREFER writing "
    "expressions over `rows` so you never transcribe or miscount, e.g.: "
    "mean([r['nse_usd'] for r in rows if r['entity_type']=='BANK']) ; "
    "len([r for r in rows if r['utilization_pct'] > 80]) ; "
    "sorted([r['utilization_pct'] for r in rows], reverse=True)[:5]. "
)

#: Shown when the model replies conversationally and produced no text of its own.
DEFAULT_CAPABILITY_MESSAGE: Final = (
    "I'm a Counterparty Credit Risk assistant. Ask me a specific question and I'll pull grounded data."
)


def credit_risk_spec(*, prompt_parts: PromptParts, **fields: Any) -> AgentSpec:
    """An ``AgentSpec`` carrying this persona: the narration prompt, the calculator's field hint and
    the failed-tool labeller (BUG-5), so each specialist states only what makes it itself. The
    system prompt, its editable sections, its locked rules and its composer all come from
    ``prompt_parts``."""
    sections = MappingProxyType({"role": prompt_parts.role, "goal": prompt_parts.goal,
                                 "out_of_scope": prompt_parts.out_of_scope})
    return AgentSpec(system_prompt=compose_parts(prompt_parts), prompt_sections=sections,
                     locked_rules=locked_rules(prompt_parts), compose=partial(compose_parts, prompt_parts),
                     narration_system=NARRATION_SYSTEM, calculator_field_hint=CALCULATOR_FIELD_HINT,
                     failure_label=tool_source_label, severity=severity_of_claims,
                     annotate=annotate_utilization, **fields)
