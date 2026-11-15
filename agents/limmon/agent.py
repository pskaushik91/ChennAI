"""LimMon specialist agent (Agent 2) — limit hierarchy, breaches, hard/soft distinction.

Breach severity is a STORED classification from LimMon (never LLM judgement); the agent presents
it. Utilization figures are emitted as %-claims so the API computes the risk badge from values.
"""

from __future__ import annotations

from typing import Optional

from chennai_platform.contracts import Claim, ClaimFact, ClaimMetric, DataQuality
from chennai_platform.shared import format_pct, format_usd_billions

from agents._runtime import specialist_entry
from agents.domain.claims import fx_rate_claims, hierarchy_status_rollup
from agents.domain.labels import source_label
from agents.domain.persona import PromptParts, compose_parts, credit_risk_spec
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

PARTS = PromptParts(
    role="Limit Management (LimMon) specialist",
    goal=("Explain a counterparty's limit hierarchy (entity » sub-entity » product), the breaches "
          "across counterparties, and a limit's change history — stating each limit's HARD "
          "(regulatory) or SOFT (internal guidance) type and its stored severity "
          "(NONE/WARNING/BREACH/CRITICAL). The overall status is the worst in the hierarchy."),
    constraints=(
        "Severity comes from the data, never your judgement; a clean entity row above a breached "
        "sub-limit is never 'no breach'.",
        "Asked to approve or change a limit, decline politely and offer to report its status.",
    ),
    out_of_scope="Stress exposure and NSE (NSE / Stress), capital and RWA (Capital & RWA), tickets (JIRA).",
)
SYSTEM_PROMPT = compose_parts(PARTS)


def _limit_claim(rec: dict, src: str, as_of: str, dq: DataQuality, status: dict) -> Claim:
    util = float(rec["utilization_pct"])
    fact = None
    if str(rec.get("level")) == "ENTITY" and status.get("counterparty_id"):
        # The F5 comparison figure is the utilized USD amount; ``value`` stays the % severity reads.
        fact = ClaimFact(entity_id=status["counterparty_id"], entity_name=status.get("display_name"),
                         metric=ClaimMetric.LIMIT_UTILIZED, value=float(rec["utilized_usd"]))
    return Claim(
        text=(f"{rec['label']} [{rec['level']}] — limit {format_usd_billions(float(rec['limit_usd']))}, "
              f"utilized {format_usd_billions(float(rec['utilized_usd']))} "
              f"({format_pct(util)}), {rec['limit_type']}, status {rec['breach_status']}"
              + (f", expires {rec['expiry_date']}" if rec.get('expiry_date') else "")
              + (f", approved by {rec['approving_authority']}" if rec.get('approving_authority') else "") + "."),
        value=util, unit="%", source_system=src, tool=STATUS_TOOL, as_of_date=as_of, data_quality=dq,
        fact=fact,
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
            claims.append(_limit_claim(rec, src, as_of, dq, status))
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
                as_of_date=c["changed_at"], data_quality=dq, date_labelled=True,
            ))

    fx = grounded.get(FX_TOOL)
    if fx is not None:
        claims.extend(fx_rate_claims(fx, FX_TOOL))
    return claims, warnings


SPEC = credit_risk_spec(
    name=AGENT_NAME, prompt_parts=PARTS,
    gateway_tool_names=(STATUS_TOOL, BREACHES_TOOL, AUDIT_TOOL, FX_TOOL, GatewayTool.METADATA),
    data_tools=(STATUS_TOOL, BREACHES_TOOL, AUDIT_TOOL, FX_TOOL),
    claim_builder=_build_claims, nudge=NUDGE, source_display=source_label("lms"),
    capability_message=CAPABILITY_MESSAGE,
)

answer, build_spec = specialist_entry(SPEC)
