"""GSST / HVAR specialist agent (Agent 5) — market-risk stress & historical VaR.

Distinguishes GSST (forward stress P&L) from HVAR (historical VaR) and both from credit NSE.
HVAR data is seeded STALE (F3): its provenance carries data_quality=STALE, surfaced honestly.
"""

from __future__ import annotations

from chennai_platform.contracts import AgentResult, Claim, DataQuality
from chennai_platform.shared import format_usd_billions

from agents._runtime import (
    AgentSpec,
    RegistryResolver,
    ToolFirstGuard,
    build_standard_result,
    fx_rate_claims,
    make_gateway_client,
)
from agents._runtime.gateway import ToolInvocation
from agents._runtime.loop import run_agent
from agents.domain.tool_names import GatewayTool

AGENT_NAME = "gsst-hvar"
HVAR_TOOL = GatewayTool.HVAR
GSST_TOOL = GatewayTool.GSST
DESK_RWA_TOOL = GatewayTool.DESK_RWA
FX_TOOL = GatewayTool.FX_RATES

CAPABILITY_MESSAGE = (
    "Hi! I'm ChennAI's **GSST / HVAR** (market-risk stress) specialist for Bank of Madras (a fictional "
    "demo). I answer with grounded market-risk data. You can ask me about:\n\n"
    "- **HVAR** (Historical Value-at-Risk, 99%) by portfolio, with prior-period comparison\n"
    "- **GSST** stressed P&L under named scenarios, vs. historical peaks\n\n"
    "For example: *\"What would our fixed income portfolio lose in a 300bps rate shock?\"*"
)
NUDGE = ("I can help with HVAR by portfolio or GSST stressed P&L under a named scenario, with "
         "historical-peak context.")

SYSTEM_PROMPT = (
    "You are ChennAI's GSST / HVAR specialist (market-risk stress) for Bank of Madras (a fictional "
    "demo), drawing on the Marina and Stress Analyzer platforms. Warm, precise, helpful.\n\n"
    "WHAT YOU CAN DO (always ground via tools):\n"
    "- HVAR (99% / stated horizon) per portfolio with prior-period value and change % (marina.get_hvar).\n"
    "- GSST stressed P&L per scenario/portfolio with historical-peak context (marina.get_gsst).\n"
    "- Desk / business-line RWA rollups for market-risk context (marina.get_desk_rwa).\n"
    "- FX mid-rates used for USD reporting (marina.get_fx_rates) — figures are USD; use only to cite a rate.\n"
    "- Scenario definitions/vintages (stress.get_scenario); definitions/lineage (lineage.get_metadata).\n\n"
    "HOW TO RESPOND:\n"
    "- Clearly identify scenario name and vintage. Present P&L signed (losses negative, gains positive).\n"
    "- Distinguish GSST (forward stress) from HVAR (historical) — and both from NSE/credit exposure; "
    "redirect NSE questions to the NSE agent.\n"
    "- If the data is marked STALE, say so plainly; never hide a data-quality caveat.\n"
    "- Greetings/capability → warm reply with examples; never a blunt refusal.\n\n"
    "GROUNDING RULES (strict):\n"
    "- NEVER state an HVAR/GSST figure unless a tool returned it this turn.\n"
    "- Never predict future market movements. Money in $B; state the period. The system appends exact "
    "figures — focus on a clear, natural explanation."
)


def _build_claims(grounded: dict[str, dict]) -> tuple[list[Claim], list[str]]:
    claims: list[Claim] = []
    warnings: list[str] = []

    hvar = grounded.get(HVAR_TOOL)
    if hvar is not None:
        src, as_of, dq = hvar["source_system"], hvar["as_of_date"], DataQuality(hvar["data_quality"])
        if dq == DataQuality.STALE:
            warnings.append("HVAR data is marked STALE — treat these figures with caution.")
        for r in hvar.get("items", []):
            claims.append(Claim(
                text=(f"{r['portfolio_name']} HVAR ({r['confidence']}%, {r['horizon']}) "
                      f"{format_usd_billions(float(r['hvar_usd']))} for {r['period']} "
                      f"(prior {format_usd_billions(float(r['prior_hvar_usd']))}, {r['change_pct']}%)."),
                value=float(r["hvar_usd"]), unit="USD",
                source_system=src, tool=HVAR_TOOL, as_of_date=as_of, data_quality=dq,
            ))

    gsst = grounded.get(GSST_TOOL)
    if gsst is not None:
        src, as_of, dq = gsst["source_system"], gsst["as_of_date"], DataQuality(gsst["data_quality"])
        for r in gsst.get("items", []):
            claims.append(Claim(
                text=(f"{r['scenario_name']} — {r['portfolio_name']} stressed P&L "
                      f"{format_usd_billions(float(r['stressed_pnl_usd']))} ({r['period']}); "
                      f"historical peak {format_usd_billions(float(r['historical_peak_usd']))} "
                      f"({r['historical_peak_label']})."),
                value=float(r["stressed_pnl_usd"]), unit="USD",
                source_system=src, tool=GSST_TOOL, as_of_date=as_of, data_quality=dq,
            ))

    desk = grounded.get(DESK_RWA_TOOL)
    if desk is not None:
        src, as_of, dq = desk["source_system"], desk["as_of_date"], DataQuality(desk["data_quality"])
        for t in desk.get("business_line_totals", []):
            claims.append(Claim(
                text=(f"{desk['period']}: business line {t['business_line_name']} "
                      f"[{t['business_line_id']}] RWA {format_usd_billions(float(t['rwa_usd']))}."),
                value=float(t["rwa_usd"]), unit="USD", source_system=src, tool=DESK_RWA_TOOL,
                as_of_date=as_of, data_quality=dq,
            ))

    fx = grounded.get(FX_TOOL)
    if fx is not None:
        claims.extend(fx_rate_claims(fx, FX_TOOL))
    return claims, warnings


def _build_result(guard: ToolFirstGuard, invocations: list[ToolInvocation], correlation_id: str):
    return build_standard_result(guard, invocations, [HVAR_TOOL, GSST_TOOL, DESK_RWA_TOOL, FX_TOOL],
                                 _build_claims, NUDGE, "Marina Data")


def build_spec() -> AgentSpec:
    return AgentSpec(
        name=AGENT_NAME, system_prompt=SYSTEM_PROMPT,
        gateway_tool_names=[HVAR_TOOL, GSST_TOOL, DESK_RWA_TOOL, FX_TOOL,
                            GatewayTool.SCENARIO, GatewayTool.METADATA],
        result_builder=_build_result, capability_message=CAPABILITY_MESSAGE,
    )


async def answer(question, history, llm, model, correlation_id, gateway=None, resolver=None,
                 guard=None, memory_context=None) -> AgentResult:
    return await run_agent(build_spec(), question, history, llm, model,
                           gateway or make_gateway_client(),
                           resolver or RegistryResolver(), correlation_id, guard, memory_context)
