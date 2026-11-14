"""LimMon specialist agent (Agent 2) — limit hierarchy, breaches, hard/soft distinction.

Breach severity is a STORED classification from LimMon (never LLM judgement); the agent presents
it. Utilization figures are emitted as %-claims so the API computes the risk badge from values.
"""

from __future__ import annotations

from typing import Optional

from chennai_platform.contracts import AgentResult, Claim, DataQuality
from chennai_platform.shared import format_pct, format_usd_billions

from agents._runtime import (
    AgentSpec,
    RegistryResolver,
    ToolFirstGuard,
    build_standard_result,
    fx_rate_claims,
    hierarchy_status_rollup,
    make_gateway_client,
)
from agents._runtime.gateway import ToolInvocation
from agents._runtime.loop import run_agent
from agents.domain.tool_names import GatewayTool

AGENT_NAME = "limmon"
STATUS_TOOL = GatewayTool.LIMIT_STATUS
BREACHES_TOOL = GatewayTool.BREACHES
AUDIT_TOOL = GatewayTool.LIMIT_AUDIT
FX_TOOL = GatewayTool.FX_RATES

CAPABILITY_MESSAGE = (
    "Hi! I'm ChennAI's **Limit Management (LimMon)** specialist for Bank of Madras (a fictional "
    "demo). I answer with grounded limit data. You can ask me about:\n\n"
    "- A counterparty's **limit hierarchy** (entity » sub-entity » product) and utilization\n"
    "- **Hard vs. soft breaches** and their severity\n"
    "- Which counterparties are **in breach** today\n\n"
    "For example: *\"Has Deutsche Bank breached any of its trading limits?\"*"
)
NUDGE = ("I can help with a counterparty's limit hierarchy and utilization, hard/soft breaches, or "
         "the list of counterparties currently in breach.")

SYSTEM_PROMPT = (
    "You are ChennAI's Limit Management (LimMon) specialist for Bank of Madras's Counterparty Credit Risk "
    "platform (a fictional demo). You are warm, precise, and genuinely helpful.\n\n"
    "WHAT YOU CAN DO (always ground via tools):\n"
    "- A counterparty's full limit hierarchy — entity » sub-entity » product — with limit, utilized, "
    "utilization %, HARD/SOFT type, breach status, expiry, and approving authority (limits.get_status).\n"
    "- The complete set of breaches across counterparties, optionally by severity (limits.get_breaches).\n"
    "- The COMPLETE limit-change audit history for a counterparty — who changed what, when, prior→new, "
    "and why (limits.get_limit_audit). Use for 'how has X's limit changed', 'who raised the limit and why'.\n"
    "- FX mid-rates used to convert a non-USD counterparty's limits to USD (marina.get_fx_rates) — USD "
    "stays the reporting/threshold currency; use only to state or explain the rate applied.\n"
    "- Definitions/lineage via lineage.get_metadata.\n\n"
    "HOW TO RESPOND:\n"
    "- If the user names a counterparty in words (e.g. 'Deutsche'), call resolve_counterparty first.\n"
    "- TOOL CHOICE: when the question is about ONE named counterparty (even 'does X have breaches?'), "
    "call limits.get_status for THAT counterparty ONLY — do NOT call limits.get_breaches (it returns "
    "ALL counterparties and would mix in unrelated breaches). Use limits.get_breaches ONLY for "
    "cross-counterparty questions like 'which counterparties are in breach today'.\n"
    "- Distinguish HARD limits (regulatory) from SOFT limits (internal guidance) whenever discussing "
    "breaches. Show the hierarchy clearly and state severity (NONE/WARNING/BREACH/CRITICAL) as stored.\n"
    "- Greetings/capability → reply warmly with 2-3 concrete examples; never a blunt refusal.\n\n"
    "GROUNDING RULES (strict):\n"
    "- NEVER state a limit/utilized/breach figure unless a tool returned it this turn.\n"
    "- SAFETY: you are strictly READ-ONLY — never approve, modify, or suggest changing a limit. If asked "
    "to, politely decline and explain you can only report limit status.\n"
    "- Money in $B (2dp); state the as-of date. The system appends exact figures + severity — focus on a "
    "clear, natural explanation of the hierarchy and any breaches."
)


def _limit_claim(rec: dict, src: str, as_of: str, dq: DataQuality) -> Claim:
    util = float(rec["utilization_pct"])
    return Claim(
        text=(f"{rec['label']} [{rec['level']}] — limit {format_usd_billions(float(rec['limit_usd']))}, "
              f"utilized {format_usd_billions(float(rec['utilized_usd']))} "
              f"({format_pct(util)}), {rec['limit_type']}, status {rec['breach_status']}"
              + (f", expires {rec['expiry_date']}" if rec.get('expiry_date') else "")
              + (f", approved by {rec['approving_authority']}" if rec.get('approving_authority') else "") + "."),
        value=util, unit="%", source_system=src, tool=STATUS_TOOL, as_of_date=as_of, data_quality=dq,
    )


def _rollup_claim(status: dict, src: str, as_of: str, dq: DataQuality) -> Optional[Claim]:
    """The counterparty's limit status, computed in code as the WORST status in its hierarchy.

    Answering "is X in breach?" is a classification, so it is decided here from the values (root rule
    11) rather than left to whichever row the narrator reads first. This claim leads the claim list so
    both the specialist narration and the orchestrator's cross-domain synthesis state the same status
    the UI's code-computed severity badge shows.
    """
    rows = status.get("items", [])
    roll = hierarchy_status_rollup(rows)
    if roll is None:
        return None
    row = roll["row"]
    who = status.get("display_name") or status.get("counterparty_id") or "this counterparty"
    text = (
        f"Overall limit status for {who}: {row['limit_type']} {roll['status']} — the worst status "
        f"across all {len(rows)} limits in the hierarchy, at {row['label']} [{row['level']}] "
        f"({format_pct(float(row['utilization_pct']))} of limit)."
    )
    entity = next((r for r in rows if str(r.get("level")) == "ENTITY"), None)
    if not roll["clean"] and entity is not None and str(entity["breach_status"]) != roll["status"]:
        # The specific trap: a clean ENTITY row above a breached sub-limit reads as "no breach".
        text += (
            f" The ENTITY-level limit is separately {entity['breach_status']}, which does NOT clear "
            f"the {roll['status']} above — never report this counterparty as having no breach."
        )
    return Claim(text=text, value=None, unit=None, source_system=src, tool=STATUS_TOOL,
                 as_of_date=as_of, data_quality=dq)


def _build_claims(grounded: dict[str, dict]) -> tuple[list[Claim], list[str]]:
    claims: list[Claim] = []
    warnings: list[str] = []
    status = grounded.get(STATUS_TOOL)
    breaches = grounded.get(BREACHES_TOOL)

    if status is not None:
        src, as_of, dq = status["source_system"], status["as_of_date"], DataQuality(status["data_quality"])
        rollup = _rollup_claim(status, src, as_of, dq)
        if rollup is not None:
            claims.append(rollup)
        for rec in status.get("items", []):
            claims.append(_limit_claim(rec, src, as_of, dq))
            if rec["breach_status"] in ("BREACH", "CRITICAL"):
                warnings.append(
                    f"{rec['limit_type']} {rec['breach_status']}: {rec['label']} utilized "
                    f"{format_usd_billions(float(rec['utilized_usd']))} vs limit "
                    f"{format_usd_billions(float(rec['limit_usd']))}."
                )

    if breaches is not None:
        src, as_of, dq = breaches["source_system"], breaches["as_of_date"], DataQuality(breaches["data_quality"])
        for rec in breaches.get("items", []):
            util = float(rec["utilization_pct"])
            claims.append(Claim(
                text=(f"{rec.get('display_name', rec['counterparty_id'])}: {rec['label']} "
                      f"{rec['limit_type']} {rec['breach_status']} — utilized "
                      f"{format_usd_billions(float(rec['utilized_usd']))} vs limit "
                      f"{format_usd_billions(float(rec['limit_usd']))} ({format_pct(util)}), over by "
                      f"{format_usd_billions(float(rec['over_limit_usd']))}."),
                value=util, unit="%", source_system=src, tool=BREACHES_TOOL, as_of_date=as_of, data_quality=dq,
            ))

    audit = grounded.get(AUDIT_TOOL)
    if audit is not None:
        src, dq = audit["source_system"], DataQuality(audit["data_quality"])
        for c in audit.get("items", []):
            claims.append(Claim(
                text=(f"On {c['changed_at']}, {c['changed_by']} changed {c['field']} of {c['limit_id']} "
                      f"from {format_usd_billions(float(c['prior_value']))} to "
                      f"{format_usd_billions(float(c['new_value']))} — {c['reason']}"),
                value=float(c["new_value"]), unit="USD", source_system=src, tool=AUDIT_TOOL,
                as_of_date=c["changed_at"], data_quality=dq,
            ))

    fx = grounded.get(FX_TOOL)
    if fx is not None:
        claims.extend(fx_rate_claims(fx, FX_TOOL))
    return claims, warnings


def _build_result(guard: ToolFirstGuard, invocations: list[ToolInvocation], correlation_id: str):
    return build_standard_result(guard, invocations, [STATUS_TOOL, BREACHES_TOOL, AUDIT_TOOL, FX_TOOL],
                                 _build_claims, NUDGE, "LimMon")


def build_spec() -> AgentSpec:
    return AgentSpec(
        name=AGENT_NAME, system_prompt=SYSTEM_PROMPT,
        gateway_tool_names=[STATUS_TOOL, BREACHES_TOOL, AUDIT_TOOL, FX_TOOL, GatewayTool.METADATA],
        result_builder=_build_result, capability_message=CAPABILITY_MESSAGE,
    )


async def answer(question, history, llm, model, correlation_id, gateway=None, resolver=None,
                 guard=None, memory_context=None) -> AgentResult:
    return await run_agent(build_spec(), question, history, llm, model,
                           gateway or make_gateway_client(),
                           resolver or RegistryResolver(), correlation_id, guard, memory_context)
