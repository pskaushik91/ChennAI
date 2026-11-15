"""Generic result assembly, so specialists stay thin (T4.4: domain claim helpers live in
``agents.domain.claims``).

Handles the universal branches once — grounded data / conversational / a failed tool / a failed
entity resolution — and each specialist supplies only a ``claim_builder`` that turns its grounded
tool results into provenance-carrying claims with code-computed flags.
"""

from __future__ import annotations

from chennai_platform.contracts import AgentErrorCode, AgentStatus, Claim

from .gateway import ToolInvocation
from .guard import ToolFirstGuard
from .spec import AgentSpec, BuiltResult, ClaimBuilder, ResultBuilder
from .tools import RuntimeTool

__all__ = ["BuiltResult", "ClaimBuilder", "ResultBuilder", "build_standard_result", "failure_result",
           "label_multi_date", "material_findings_directive"]


def material_findings_directive(warnings: list[str]) -> str:
    """Render code-computed warnings as a binding instruction for a narration/synthesis prompt.

    ``warnings`` are derived in code from the values (e.g. a HARD BREACH row), so they are ground
    truth about what is materially wrong. Without this the model sees only the flat row list and may
    answer a "is X in breach?" question from the top of a hierarchy — reporting the entity level's
    clean status while a breached product sub-limit sits further down the same list. That reads as a
    clean bill of health and contradicts the code-computed severity badge the UI renders.

    Returns "" when there is nothing to assert, so prompts are unchanged in the common case.
    """
    if not warnings:
        return ""
    lines = "\n".join(f"- {w}" for w in warnings)
    return (
        "\n\nMATERIAL FINDINGS (computed in code from the values fetched this turn — binding, not "
        f"optional):\n{lines}\n"
        "You MUST surface every finding above and MUST NOT contradict one. Specifically: never report "
        "a single overall breach/limit status when a finding reports a breach — name the level that is "
        "in breach and its hard/soft type. A clean status at one level of a hierarchy NEVER cancels a "
        "breach at another level, so 'no breach' is wrong whenever any finding above reports one."
    )


def failure_result(invocations: list[ToolInvocation], spec: AgentSpec) -> BuiltResult | None:
    """The limitation for a turn that grounded nothing but tried something; None if nothing failed.

    Entity resolution failing and nothing recovering gets its own wording (P53): the specialist has
    nothing to say, and on a cross-domain turn the orchestrator rolls that up to PARTIAL, which stops
    the final answer appearing to cover a domain nobody queried. A failed data tool is attributed to
    the system that serves IT (``spec.failure_label``), not to the agent's own system (BUG-5).
    """
    failed = [i for i in invocations if not i.ok]
    if not failed:
        return None
    last = failed[-1]
    if last.tool == RuntimeTool.RESOLVE:
        asked = (last.error_message or "").strip()
        named = f" “{asked}”" if asked else ""
        opening = (f"More than one counterparty matches{named}"
                   if last.error_code == AgentErrorCode.ENTITY_AMBIGUOUS
                   else f"I couldn't identify a counterparty matching{named}")
        return BuiltResult(AgentStatus.FAILED, limitations=[
            f"{opening}, so I have no {spec.source_display} data to report for it. Give me "
            f"the counterparty ID or an exact alias and I'll pull it. {spec.nudge}"])
    return BuiltResult(AgentStatus.FAILED, limitations=[
        f"I couldn't pull that from {last.tool} (source: {spec.failure_label(last.tool)}) — "
        f"{last.error_code}. {spec.nudge}"])


def build_standard_result(guard: ToolFirstGuard, invocations: list[ToolInvocation],
                          spec: AgentSpec) -> BuiltResult:
    """Assemble a specialist result from grounded tool data (or report the limitation).

    - grounded data present  -> OK + claims (+ warnings) from ``spec.claim_builder``
    - something was tried and failed -> FAILED + an honest, nudging limitation (``failure_result``)
    - no data tool needed (greeting/off-topic) -> OK with no claims (the runtime narrates naturally)

    The failure branch runs only when nothing was grounded, so a specialist that fails resolution
    and then RECOVERS (nse-stress, via ``credit_risk.list_counterparties``) still returns OK.
    """
    results = {t: guard.get_all(t) for t in spec.data_tools if guard.get(t) is not None}
    if not results:
        return failure_result(invocations, spec) or BuiltResult(AgentStatus.OK)

    # A trend turn calls the same tool once per reporting date (P41), so build claims once per
    # "round" of results rather than only from the last call. A tool called fewer times simply
    # contributes to the earlier rounds, so nothing is duplicated.
    assert spec.claim_builder is not None, f"{spec.name}: a standard result needs a claim_builder"
    rounds = max(len(v) for v in results.values())
    claims: list[Claim] = []
    warnings: list[str] = []
    for i in range(rounds):
        round_claims, round_warnings = spec.claim_builder({t: v[i] for t, v in results.items() if i < len(v)})
        claims.extend(round_claims)
        if i == rounds - 1:
            # Warnings describe the CURRENT state; historical breaches are narrated, not banner-ed.
            warnings.extend(round_warnings)
    if not claims:
        return BuiltResult(AgentStatus.OK)
    return BuiltResult(AgentStatus.OK, label_multi_date(claims), warnings)


def label_multi_date(claims: list[Claim]) -> list[Claim]:
    """Stamp the as-of date into claim text when a tool produced claims for several dates.

    Without this, two dates' figures read as contradictory assertions about the same thing.
    Only touches claims whose tool actually spans multiple dates, and skips a claim its builder
    marked ``date_labelled`` — never inspecting the prose (T7.1, P72).
    """
    dates_by_tool: dict[str, set[str]] = {}
    for c in claims:
        dates_by_tool.setdefault(c.tool, set()).add(c.as_of_date)
    multi = {tool for tool, dates in dates_by_tool.items() if len(dates) > 1}
    if not multi:
        return claims
    out: list[Claim] = []
    for c in claims:
        if c.tool in multi and not c.date_labelled:
            out.append(c.model_copy(update={"text": f"[as of {c.as_of_date}] {c.text}",
                                            "date_labelled": True}))
        else:
            out.append(c)
    return out
