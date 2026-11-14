"""Capital & RWA specialist agent (Agent 4, incl. RWA movement — decision D12).

Broad capital ratios AND RWA category detail + QoQ movement attribution. Presents numbers;
never a compliance verdict. Movement drivers must visibly reconcile to the total change.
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

AGENT_NAME = "capital-rwa"
CAPITAL_TOOL = GatewayTool.CAPITAL
RWA_TOOL = GatewayTool.RWA
DESK_RWA_TOOL = GatewayTool.DESK_RWA
QUERY_TOOL = GatewayTool.RUN_QUERY
FX_TOOL = GatewayTool.FX_RATES

CAPABILITY_MESSAGE = (
    "Hi! I'm ChennAI's **Capital & RWA** specialist for Bank of Madras (a fictional demo). I answer "
    "with grounded capital data. You can ask me about:\n\n"
    "- **Capital ratios** (CET1, Tier 1, Total) by reporting period\n"
    "- **RWA by category** (credit / market / operational) and Standardized vs IRB\n"
    "- **RWA movement** — why RWA changed quarter-over-quarter, with drivers\n\n"
    "For example: *\"Why did our RWA increase last quarter?\"* or *\"What's our CET1 ratio?\"*"
)
NUDGE = ("I can help with capital ratios (CET1/Tier 1/Total), RWA by category, or the drivers behind "
         "a quarter-over-quarter RWA movement.")

SYSTEM_PROMPT = (
    "You are ChennAI's Capital & RWA specialist for Bank of Madras (a fictional demo), drawing on the "
    "Marina platform. You are warm, precise, and helpful.\n\n"
    "WHAT YOU CAN DO (always ground via tools):\n"
    "- Capital-adequacy ratios (CET1, Tier 1, Total) per reporting period, with the stored regulatory "
    "minimum for context (marina.get_capital).\n"
    "- RWA by category (credit/market/operational, Standardized vs IRB, % of total) PLUS quarter-over-"
    "quarter movement whose drivers sum exactly to the delta (marina.get_rwa).\n"
    "- Desk-level RWA for a period — the COMPLETE set of ALL desks with business-line rollups that "
    "reconcile to the total (marina.get_desk_rwa). Use for 'RWA by desk', 'which desk carries most RWA'.\n"
    "- A bounded, read-only, whitelisted aggregation over rwa/hvar/gsst grouped/filtered by "
    "period/business_line/desk/portfolio/scenario (marina.run_query) — for flexible roll-ups like "
    "'total RWA by business line for 2026-Q2'. It is NOT free-form SQL; only whitelisted keys work.\n"
    "- FX mid-rates (marina.get_fx_rates) — RWA is reported in USD; use only to state an FX rate.\n"
    "- Definitions/lineage via lineage.get_metadata.\n\n"
    "HOW TO RESPOND:\n"
    "- RWA in $B; ratios as percentages; state the reporting period and the Basel framework label.\n"
    "- Explain movement with the quantified drivers; note that they reconcile to the total change.\n"
    "- Distinguish Standardized vs IRB where the data provides it; say so when it doesn't.\n"
    "- Greetings/capability → warm reply with concrete examples; never a blunt refusal.\n\n"
    "GROUNDING & SCOPE RULES (strict):\n"
    "- NEVER state a capital/RWA figure unless a tool returned it this turn.\n"
    "- Comparing a ratio to the stored regulatory-minimum reference is data presentation — NEVER phrase "
    "it as a compliance determination ('compliant'/'non-compliant'). Present the numbers.\n"
    "- Do NOT conflate RWA with stress exposure (NSE); redirect NSE questions to the NSE agent.\n"
    "- No capital advice or regulatory recommendations."
)


def _build_claims(grounded: dict[str, dict]) -> tuple[list[Claim], list[str]]:
    claims: list[Claim] = []
    warnings: list[str] = []

    cap = grounded.get(CAPITAL_TOOL)
    if cap is not None:
        src, as_of, dq = cap["source_system"], cap["as_of_date"], DataQuality(cap["data_quality"])
        for row in cap.get("items", []):
            claims.append(Claim(
                text=(f"{row['period']}: CET1 {row['cet1_ratio_pct']}%, Tier 1 {row['tier1_ratio_pct']}%, "
                      f"Total {row['total_capital_ratio_pct']}% (regulatory min CET1 "
                      f"{row['regulatory_min_cet1_pct']}%); total RWA "
                      f"{format_usd_billions(float(row['total_rwa_usd']))}."),
                value=float(row["cet1_ratio_pct"]), unit="ratio",
                source_system=src, tool=CAPITAL_TOOL, as_of_date=as_of, data_quality=dq,
            ))

    rwa = grounded.get(RWA_TOOL)
    if rwa is not None:
        src, as_of, dq = rwa["source_system"], rwa["as_of_date"], DataQuality(rwa["data_quality"])
        period = rwa["period"]
        claims.append(Claim(
            text=f"{period}: total RWA {format_usd_billions(float(rwa['total_rwa_usd']))} ({rwa['framework']}).",
            value=float(rwa["total_rwa_usd"]), unit="USD",
            source_system=src, tool=RWA_TOOL, as_of_date=as_of, data_quality=dq,
        ))
        for c in rwa.get("categories", []):
            claims.append(Claim(
                text=(f"{c['category']} RWA {format_usd_billions(float(c['rwa_usd']))} "
                      f"({c['pct_of_total']}% of total, {c['approach']})."),
                value=float(c["rwa_usd"]), unit="USD",
                source_system=src, tool=RWA_TOOL, as_of_date=as_of, data_quality=dq,
            ))
        mv = rwa.get("movement")
        if mv:
            claims.append(Claim(
                text=(f"RWA movement {mv['from_period']}→{mv['to_period']}: "
                      f"{format_usd_billions(float(mv['opening_rwa_usd']))} → "
                      f"{format_usd_billions(float(mv['closing_rwa_usd']))} "
                      f"(delta {format_usd_billions(float(mv['delta_usd']))})."),
                value=float(mv["delta_usd"]), unit="USD",
                source_system=src, tool=RWA_TOOL, as_of_date=as_of, data_quality=dq,
            ))
            for d in mv.get("drivers", []):
                claims.append(Claim(
                    text=f"Driver — {d['driver']}: {format_usd_billions(float(d['amount_usd']))}.",
                    value=float(d["amount_usd"]), unit="USD",
                    source_system=src, tool=RWA_TOOL, as_of_date=as_of, data_quality=dq,
                ))

    desk = grounded.get(DESK_RWA_TOOL)
    if desk is not None:
        src, as_of, dq = desk["source_system"], desk["as_of_date"], DataQuality(desk["data_quality"])
        period = desk["period"]
        for r in desk.get("items", []):
            claims.append(Claim(
                text=(f"{period}: desk {r['desk_name']} [{r['desk_id']}] under {r['business_line_name']} "
                      f"— RWA {format_usd_billions(float(r['rwa_usd']))}."),
                value=float(r["rwa_usd"]), unit="USD", source_system=src, tool=DESK_RWA_TOOL,
                as_of_date=as_of, data_quality=dq,
            ))
        for t in desk.get("business_line_totals", []):
            claims.append(Claim(
                text=(f"{period}: business line {t['business_line_name']} [{t['business_line_id']}] total "
                      f"RWA {format_usd_billions(float(t['rwa_usd']))}."),
                value=float(t["rwa_usd"]), unit="USD", source_system=src, tool=DESK_RWA_TOOL,
                as_of_date=as_of, data_quality=dq,
            ))

    q = grounded.get(QUERY_TOOL)
    if q is not None:
        src, as_of, dq = q["source_system"], q["as_of_date"], DataQuality(q["data_quality"])
        keys = " × ".join(q.get("group_by", [])) or "total"
        for r in q.get("rows", []):
            dims = ", ".join(f"{k}={r[k]}" for k in ("period", "business_line_id", "desk_id",
                                                     "portfolio_id", "scenario_id") if r.get(k))
            claims.append(Claim(
                text=(f"{q['metric'].upper()} by {keys}"
                      + (f" ({dims})" if dims else "")
                      + f": {format_usd_billions(float(r['value_usd']))} over {r['row_count']} record(s)."),
                value=float(r["value_usd"]), unit="USD", source_system=src, tool=QUERY_TOOL,
                as_of_date=as_of, data_quality=dq,
            ))

    fx = grounded.get(FX_TOOL)
    if fx is not None:
        claims.extend(fx_rate_claims(fx, FX_TOOL))
    return claims, warnings


def _build_result(guard: ToolFirstGuard, invocations: list[ToolInvocation], correlation_id: str):
    return build_standard_result(guard, invocations,
                                 [CAPITAL_TOOL, RWA_TOOL, DESK_RWA_TOOL, QUERY_TOOL, FX_TOOL],
                                 _build_claims, NUDGE, "Marina Data")


def build_spec() -> AgentSpec:
    return AgentSpec(
        name=AGENT_NAME, system_prompt=SYSTEM_PROMPT,
        gateway_tool_names=[CAPITAL_TOOL, RWA_TOOL, DESK_RWA_TOOL, QUERY_TOOL, FX_TOOL,
                            GatewayTool.METADATA],
        result_builder=_build_result, capability_message=CAPABILITY_MESSAGE,
    )


async def answer(question, history, llm, model, correlation_id, gateway=None, resolver=None,
                 guard=None, memory_context=None) -> AgentResult:
    return await run_agent(build_spec(), question, history, llm, model,
                           gateway or make_gateway_client(),
                           resolver or RegistryResolver(), correlation_id, guard, memory_context)
