"""Capital & RWA specialist agent (Agent 4, incl. RWA movement — decision D12).

Broad capital ratios AND RWA category detail + QoQ movement attribution. Presents numbers;
never a compliance verdict. Movement drivers must visibly reconcile to the total change.
"""

from __future__ import annotations

from chennai_platform.contracts import Claim, DataQuality
from chennai_platform.shared import format_usd_billions

from agents._runtime import specialist_entry
from agents.domain.claims import fx_rate_claims
from agents.domain.labels import source_label
from agents.domain.persona import PromptParts, compose_parts, credit_risk_spec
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

PARTS = PromptParts(
    role="Capital & RWA specialist (Marina platform)",
    goal=("Report capital-adequacy ratios (CET1, Tier 1, Total) and RWA by category, desk and "
          "business line, and explain quarter-over-quarter RWA movement with the quantified drivers "
          "that reconcile to the total change. Ratios as percentages, with the Basel framework "
          "label; distinguish Standardized vs IRB where the data does, and say when it does not."),
    constraints=(
        "A ratio beside its stored regulatory minimum is data presentation, never a compliance "
        "verdict ('compliant' / 'non-compliant').",
        "Never conflate RWA with stress exposure (NSE).",
    ),
    out_of_scope="Counterparty NSE and stress exposure (NSE / Stress), HVAR and GSST (GSST / HVAR).",
)
SYSTEM_PROMPT = compose_parts(PARTS)


def _capital_claims(cap: dict) -> list[Claim]:
    """One claim per period: the capital ratios and total RWA."""
    claims: list[Claim] = []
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
    return claims


def _rwa_claims(rwa: dict) -> list[Claim]:
    """Total RWA, its categories, and the period movement with its drivers."""
    claims: list[Claim] = []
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
    return claims


def _desk_rwa_claims(desk: dict) -> list[Claim]:
    """Desk-level RWA and the business-line totals."""
    claims: list[Claim] = []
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
    return claims


def _query_claims(q: dict) -> list[Claim]:
    """One claim per row of the bounded marina query surface."""
    claims: list[Claim] = []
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
    return claims


_PER_TOOL = ((CAPITAL_TOOL, _capital_claims), (RWA_TOOL, _rwa_claims),
             (DESK_RWA_TOOL, _desk_rwa_claims), (QUERY_TOOL, _query_claims))


def _build_claims(grounded: dict[str, dict]) -> tuple[list[Claim], list[str]]:
    claims: list[Claim] = []
    for tool, build in _PER_TOOL:
        if grounded.get(tool) is not None:
            claims.extend(build(grounded[tool]))
    fx = grounded.get(FX_TOOL)
    if fx is not None:
        claims.extend(fx_rate_claims(fx, FX_TOOL))
    return claims, []


SPEC = credit_risk_spec(
    name=AGENT_NAME, prompt_parts=PARTS,
    gateway_tool_names=(CAPITAL_TOOL, RWA_TOOL, DESK_RWA_TOOL, QUERY_TOOL, FX_TOOL,
                        GatewayTool.METADATA),
    data_tools=(CAPITAL_TOOL, RWA_TOOL, DESK_RWA_TOOL, QUERY_TOOL, FX_TOOL),
    claim_builder=_build_claims, nudge=NUDGE, source_display=source_label("marina"),
    capability_message=CAPABILITY_MESSAGE,
)

answer, build_spec = specialist_entry(SPEC)
