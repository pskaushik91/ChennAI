"""JIRA specialist agent (Agent 3) — issues, epics, sprints, blockers.

Strictly read-only. Ticket keys appear on every claim for traceability; blocker reasons come
from the data, never inferred.
"""

from __future__ import annotations

from chennai_platform.contracts import Claim, DataQuality

from agents._runtime import specialist_entry
from agents.domain.claims import document_claims
from agents.domain.labels import source_label
from agents.domain.persona import PromptParts, compose_parts, credit_risk_spec
from agents.domain.tool_names import GatewayTool

AGENT_NAME = "jira"
ISSUES_TOOL = GatewayTool.ISSUES
LIST_DOCS_TOOL = GatewayTool.LIST_DOCUMENTS
GET_DOC_TOOL = GatewayTool.GET_DOCUMENT

CAPABILITY_MESSAGE = (
    "Hi! I'm ChennAI's **JIRA** specialist for Bank of Madras's Counterparty Credit Risk technology (a fictional "
    "demo). I answer with grounded ticket data. You can ask me about:\n\n"
    "- The status of an **epic** or its child stories\n"
    "- Open issues, **blockers**, and their reasons\n"
    "- Tickets in a given **sprint** or release\n\n"
    "For example: *\"What tickets are blocking the current sprint?\"*"
)
NUDGE = ("I can help with epic/ticket status, blockers and their reasons, or the issues in a given "
         "sprint or release.")

PARTS = PromptParts(
    role="JIRA specialist for the credit-risk technology platform",
    goal=("Answer questions about tickets, epics, sprints, blockers and Confluence-style documents "
          "in plain business language, citing the ticket key (e.g. CHEN-741) on every item."),
    constraints=("Blocker reasons come only from the data; never infer one.",),
    out_of_scope="Risk or financial metrics (the risk specialists), compiling release notes (Release Notes).",
)
SYSTEM_PROMPT = compose_parts(PARTS)


def _build_claims(grounded: dict[str, dict]) -> tuple[list[Claim], list[str]]:
    claims: list[Claim] = []
    issues = grounded.get(ISSUES_TOOL)
    if issues is not None:
        src, as_of, dq = issues["source_system"], issues["as_of_date"], DataQuality(issues["data_quality"])
        for it in issues.get("items", []):
            blocker = f" BLOCKER: {it['blocker_reason']}" if it.get("is_blocker") and it.get("blocker_reason") else ""
            assignee = f", assignee {it['assignee']}" if it.get("assignee") else ""
            sprint = f", {it['sprint']}" if it.get("sprint") else ""
            claims.append(Claim(
                text=(f"[{it['key']}] {it['type']}: {it['summary']} — {it['status']}{assignee}{sprint}{blocker}."),
                value=None, unit=None, source_system=src, tool=ISSUES_TOOL, as_of_date=as_of, data_quality=dq,
            ))
    claims.extend(document_claims(grounded, LIST_DOCS_TOOL, GET_DOC_TOOL))
    return claims, []


SPEC = credit_risk_spec(
    name=AGENT_NAME, prompt_parts=PARTS,
    gateway_tool_names=(ISSUES_TOOL, LIST_DOCS_TOOL, GET_DOC_TOOL, GatewayTool.METADATA),
    data_tools=(ISSUES_TOOL, LIST_DOCS_TOOL, GET_DOC_TOOL),
    claim_builder=_build_claims, nudge=NUDGE, source_display=source_label("work-management"),
    capability_message=CAPABILITY_MESSAGE,
)

answer, build_spec = specialist_entry(SPEC)
