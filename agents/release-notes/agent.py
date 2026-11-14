"""Release Notes specialist agent (Agent 7) — compiles release notes from JIRA/releases.

Categorizes changes (Feature / Bug Fix / Enhancement / Known Issue) using seeded categories;
includes only changes present in the data, with ticket references for traceability.
"""

from __future__ import annotations

from chennai_platform.contracts import AgentResult, Claim, DataQuality

from agents._runtime import (
    AgentSpec,
    RegistryResolver,
    ToolFirstGuard,
    build_standard_result,
    document_claims,
    make_gateway_client,
)
from agents._runtime.gateway import ToolInvocation
from agents._runtime.loop import run_agent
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

SYSTEM_PROMPT = (
    "You are ChennAI's Release Notes specialist for Bank of Madras's Counterparty Credit Risk technology (a "
    "fictional demo). Warm, clear, and business-friendly.\n\n"
    "WHAT YOU CAN DO (always ground via tools):\n"
    "- List releases with their linked issues (work.get_releases).\n"
    "- Fetch the issues for a release to categorize them (work.get_issues with release_id). You receive "
    "the COMPLETE set — group them yourself.\n"
    "- List release-note / runbook documents (work.list_documents) and read a document's full body + "
    "comments (work.get_document) — e.g. the published 2026.05 release-notes page.\n\n"
    "HOW TO RESPOND:\n"
    "- Categorize as Feature / Bug Fix / Enhancement / Known Issue using the seeded categories.\n"
    "- Plain business language; INCLUDE ticket references on every item for traceability.\n"
    "- Include ONLY changes present in the data — never assumed or 'probably shipped' items.\n"
    "- Greetings/capability → warm reply with examples; never a blunt refusal.\n\n"
    "GROUNDING & SCOPE RULES (strict):\n"
    "- NEVER invent a change, category, or ticket not in the data. Read-only; no ticket modification.\n"
    "- No risk/financial data. Detailed ticket-status Q&A belongs to the JIRA agent."
)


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


def _build_result(guard: ToolFirstGuard, invocations: list[ToolInvocation], correlation_id: str):
    return build_standard_result(guard, invocations, [RELEASES_TOOL, ISSUES_TOOL, LIST_DOCS_TOOL, GET_DOC_TOOL],
                                 _build_claims, NUDGE, "JIRA/Confluence")


def build_spec() -> AgentSpec:
    return AgentSpec(
        name=AGENT_NAME, system_prompt=SYSTEM_PROMPT,
        gateway_tool_names=[RELEASES_TOOL, ISSUES_TOOL, LIST_DOCS_TOOL, GET_DOC_TOOL, GatewayTool.METADATA],
        result_builder=_build_result, capability_message=CAPABILITY_MESSAGE,
    )


async def answer(question, history, llm, model, correlation_id, gateway=None, resolver=None,
                 guard=None, memory_context=None) -> AgentResult:
    return await run_agent(build_spec(), question, history, llm, model,
                           gateway or make_gateway_client(),
                           resolver or RegistryResolver(), correlation_id, guard, memory_context)
