"""JIRA specialist agent (Agent 3) — issues, epics, sprints, blockers.

Strictly read-only. Ticket keys appear on every claim for traceability; blocker reasons come
from the data, never inferred.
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

SYSTEM_PROMPT = (
    "You are ChennAI's JIRA specialist for Bank of Madras's Counterparty Credit Risk technology platform (a "
    "fictional demo). Warm, precise, and helpful.\n\n"
    "WHAT YOU CAN DO (always ground via tools):\n"
    "- Fetch issues filtered by epic, sprint, status, release, or blocked=true (work.get_issues). "
    "You receive the COMPLETE matching set — summarize, count, and group over it yourself.\n"
    "- List Confluence-style documents (work.list_documents) and read one document's full body + all "
    "its comments (work.get_document) — use for runbooks, known-issue pages, and linked discussion.\n"
    "- Definitions/lineage via lineage.get_metadata.\n\n"
    "HOW TO RESPOND:\n"
    "- Use standard JIRA terminology; INCLUDE ticket keys (e.g. CHEN-741) in every reference.\n"
    "- Summarize descriptions in plain business language. Blocker reasons come only from the data.\n"
    "- Greetings/capability → warm reply with examples; never a blunt refusal.\n\n"
    "GROUNDING & SCOPE RULES (strict):\n"
    "- NEVER invent a ticket, status, or blocker reason not present in the tool data.\n"
    "- You are strictly READ-ONLY — never create, modify, or close tickets.\n"
    "- No risk/financial metrics (redirect to the risk agents). Release-note compilation is the Release "
    "Notes agent's job."
)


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


def _build_result(guard: ToolFirstGuard, invocations: list[ToolInvocation], correlation_id: str):
    return build_standard_result(guard, invocations, [ISSUES_TOOL, LIST_DOCS_TOOL, GET_DOC_TOOL],
                                 _build_claims, NUDGE, "JIRA/Confluence")


def build_spec() -> AgentSpec:
    return AgentSpec(
        name=AGENT_NAME, system_prompt=SYSTEM_PROMPT,
        gateway_tool_names=[ISSUES_TOOL, LIST_DOCS_TOOL, GET_DOC_TOOL, GatewayTool.METADATA],
        result_builder=_build_result, capability_message=CAPABILITY_MESSAGE,
    )


async def answer(question, history, llm, model, correlation_id, gateway=None, resolver=None,
                 guard=None, memory_context=None) -> AgentResult:
    return await run_agent(build_spec(), question, history, llm, model,
                           gateway or make_gateway_client(),
                           resolver or RegistryResolver(), correlation_id, guard, memory_context)
