"""GSST / HVAR specialist agent (Agent 5) — market-risk stress & historical VaR.

Distinguishes GSST (forward stress P&L) from HVAR (historical VaR) and both from credit NSE.
HVAR data is seeded STALE (F3): its provenance carries data_quality=STALE, surfaced honestly.
"""

from __future__ import annotations

from chennai_platform.contracts import Claim, DataQuality
from chennai_platform.shared import format_usd_billions

from agents._runtime import specialist_entry
from agents.domain.claims import fx_rate_claims
from agents.domain.labels import source_label
from agents.domain.persona import PromptParts, compose_parts, credit_risk_spec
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

PARTS = PromptParts(
    role="GSST / HVAR market-risk specialist (Marina and Stress Analyzer)",
    goal=("Report HVAR per portfolio with its prior-period change, and GSST stressed P&L per "
          "scenario and portfolio, naming each scenario and its vintage, with P&L signed (losses "
          "negative). Keep GSST (forward stress) and HVAR (historical) distinct, and state any "
          "STALE data quality plainly."),
    constraints=("Never predict future market movements.",),
    out_of_scope="Counterparty NSE and credit exposure (NSE / Stress), capital ratios (Capital & RWA).",
)
SYSTEM_PROMPT = compose_parts(PARTS)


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


SPEC = credit_risk_spec(
    name=AGENT_NAME, prompt_parts=PARTS,
    gateway_tool_names=(HVAR_TOOL, GSST_TOOL, DESK_RWA_TOOL, FX_TOOL,
                            GatewayTool.SCENARIO, GatewayTool.METADATA),
    data_tools=(HVAR_TOOL, GSST_TOOL, DESK_RWA_TOOL, FX_TOOL),
    claim_builder=_build_claims, nudge=NUDGE, source_display=source_label("marina"),
    capability_message=CAPABILITY_MESSAGE,
)

answer, build_spec = specialist_entry(SPEC)
