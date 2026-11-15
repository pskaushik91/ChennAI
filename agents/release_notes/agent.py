"""Release Notes specialist agent (Agent 7) — compiles release notes from JIRA/releases.

Categorizes changes (Feature / Bug Fix / Enhancement / Known Issue) using seeded categories;
includes only changes present in the data, with ticket references for traceability.
"""

from __future__ import annotations

from chennai_platform.contracts import Claim, DataQuality

from agents._runtime import specialist_entry
from agents.domain.claims import document_claims
from agents.domain.labels import source_label
from agents.domain.persona import PromptParts, compose_parts, credit_risk_spec
from agents.domain.tool_names import GatewayTool

AGENT_NAME = "release-notes"
RELEASES_TOOL = GatewayTool.RELEASES
ISSUES_TOOL = GatewayTool.ISSUES
LIST_DOCS_TOOL = GatewayTool.LIST_DOCUMENTS
GET_DOC_TOOL = GatewayTool.GET_DOCUMENT

CAPABILITY_MESSAGE = (
    "Hi! I'm ChennAI's **Release Notes** specialist for Bank of Madras's Counterparty Credit Risk technology (a "
    "fictional demo). I compile grounded release notes. You can ask me about:\n\n"
    "- What shipped in a **release** or sprint (features, bug fixes, enhancements)\n"
    "- **Known issues** in the current release\n\n"
    "For example: *\"What's in the latest release?\"*"
)
NUDGE = "I can compile release notes for a given release or summarize what shipped, with ticket references."

PARTS = PromptParts(
    role="Release Notes specialist",
    goal=("Compile clear, business-friendly release notes: group a release's changes as Feature / "
          "Bug Fix / Enhancement / Known Issue using the stored categories, with a ticket reference "
          "on every item."),
    constraints=("Include only changes present in the data — never an assumed or 'probably shipped' item.",),
    out_of_scope="Detailed ticket-status questions (JIRA), risk or financial data (the risk specialists).",
)
SYSTEM_PROMPT = compose_parts(PARTS)


def _build_claims(grounded: dict[str, dict]) -> tuple[list[Claim], list[str]]:
    claims: list[Claim] = []
    rels = grounded.get(RELEASES_TOOL)
    if rels is not None:
        src, as_of, dq = rels["source_system"], rels["as_of_date"], DataQuality(rels["data_quality"])
        for r in rels.get("items", []):
            claims.append(Claim(
                text=(f"Release {r['version']} ({r['name']}) — {r['status']}, dated {r['date']}, "
                      f"{len(r.get('linked_issue_keys', []))} linked issues."),
                value=None, unit=None, source_system=src, tool=RELEASES_TOOL, as_of_date=as_of, data_quality=dq,
            ))
    issues = grounded.get(ISSUES_TOOL)
    if issues is not None:
        src, as_of, dq = issues["source_system"], issues["as_of_date"], DataQuality(issues["data_quality"])
        for it in issues.get("items", []):
            cat = it.get("category") or it["type"]
            claims.append(Claim(
                text=f"[{it['key']}] {cat}: {it['summary']} — {it['status']}.",
                value=None, unit=None, source_system=src, tool=ISSUES_TOOL, as_of_date=as_of, data_quality=dq,
            ))
    claims.extend(document_claims(grounded, LIST_DOCS_TOOL, GET_DOC_TOOL))
    return claims, []


SPEC = credit_risk_spec(
    name=AGENT_NAME, prompt_parts=PARTS,
    gateway_tool_names=(RELEASES_TOOL, ISSUES_TOOL, LIST_DOCS_TOOL, GET_DOC_TOOL, GatewayTool.METADATA),
    data_tools=(RELEASES_TOOL, ISSUES_TOOL, LIST_DOCS_TOOL, GET_DOC_TOOL),
    claim_builder=_build_claims, nudge=NUDGE, source_display=source_label("work-management"),
    capability_message=CAPABILITY_MESSAGE,
)

answer, build_spec = specialist_entry(SPEC)
