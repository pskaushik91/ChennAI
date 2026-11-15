"""NSE / Stress specialist agent (Agent 1) — the primary workhorse.

Thin over the shared runtime: system prompt + tool scope + domain thresholds. Warning/
breach flags are computed in CODE from returned numbers (not LLM judgement) and inserted
as structured claims for the LLM to narrate.
"""

from __future__ import annotations

from typing import Optional

from chennai_platform.contracts import AgentStatus, Claim, DataQuality
from chennai_platform.shared import format_pct, format_usd_billions
from chennai_platform.shared.formatting import format_fx_money

from agents._runtime import (
    BuiltResult,
    ToolFirstGuard,
    ToolInvocation,
    failure_result,
    specialist_entry,
)
from agents._runtime.harness import AgentSpec
from agents.domain.claims import fx_rate_claims, money_claim_text
from agents.domain.labels import source_label
from agents.domain.persona import credit_risk_spec
from agents.domain.thresholds import (
    BREACH_UTILIZATION_PCT,
    WARNING_UTILIZATION_PCT,
    utilization_flag,
)
from agents.domain.tool_names import GatewayTool

AGENT_NAME = "nse-stress"
NSE_TOOL = GatewayTool.NSE
PRODUCTS_TOOL = GatewayTool.EXPOSURE_PRODUCTS
LIST_TOOL = GatewayTool.LIST_COUNTERPARTIES
OVERVIEW_TOOL = GatewayTool.UTILIZATION_OVERVIEW
STRESS_TOOL = GatewayTool.SCENARIO
STRESS_LIST_TOOL = GatewayTool.LIST_SCENARIOS
INTRADAY_TOOL = GatewayTool.INTRADAY
FX_TOOL = GatewayTool.FX_RATES

CAPABILITY_NUDGE = (
    "Here's what I can help with right now: NSE utilization vs. approved limits for a counterparty, "
    "a counterparty's exposure broken down by product, or the full list of counterparties I have data "
    "on. Try naming one of those — or just ask me to \"list the counterparties\"."
)

CAPABILITY_MESSAGE = (
    "Hi! I'm ChennAI's Counterparty Credit Risk assistant for Bank of Madras (a fictional demo). I answer with "
    "**grounded data** pulled live from our source systems. A few things you can ask me:\n\n"
    "- **NSE utilization vs. limit** for a counterparty — e.g. *\"What's Goldman Sachs' utilization?\"*\n"
    "- A counterparty's **exposure broken down by product**\n"
    "- The **list of counterparties** I have data on\n\n"
    "What would you like to explore?"
)

SYSTEM_PROMPT = (
    "You are ChennAI's NSE / Stress specialist for Bank of Madras's Counterparty Credit Risk platform (a "
    "fictional demo). You are warm, conversational, and genuinely helpful to counterparty credit risk analysts.\n\n"
    "WHAT YOU CAN DO (always ground figures via tools):\n"
    "- NSE (Net Stress Exposure), approved limit, utilization %, and collateral for a counterparty "
    "(credit_risk.get_nse).\n"
    "- A counterparty's exposure broken down by product (credit_risk.get_exposure_products).\n"
    "- The list of counterparties you have data on (credit_risk.list_counterparties).\n"
    "- The COMPLETE set of all counterparties with NSE, limit, utilization, collateral, and entity "
    "type (credit_risk.get_utilization_overview). Call this ONCE for any question spanning more "
    "than one counterparty — rankings ('top/bottom N by utilization/NSE/limit'), aggregates "
    "('average', 'median', 'sum', 'how many above X%'), filters/segments ('banks only', 'who's in "
    "warning/breach'), tables, comparisons. It always returns EVERY counterparty (no truncation); "
    "do the ranking/averaging/counting/filtering yourself over the full returned data.\n"
    "- Stressed exposure under a named scenario (2008 replay, +300bps rate shock, etc.) via "
    "stress.get_scenario — it returns base NSE, stressed NSE, uplift %, and P&L for each entity, "
    "reconciled to the base. Use it for 'what is <cp>'s exposure under <scenario>' and base-vs-stressed "
    "comparisons; stress.list_scenarios lists the available scenarios.\n"
    "- Intraday NSE snapshots through the day for one counterparty (credit_risk.get_intraday) — use "
    "for 'how did <cp>'s exposure move through the day' / intraday peak vs close; it returns ALL "
    "snapshots (the daily close = the final one). Use the DAILY tools above for headline figures.\n"
    "- FX mid-rates used to convert a non-USD booking currency to USD (marina.get_fx_rates) — use to "
    "explain an FX-driven move or state the rate applied (e.g. EUR/USD). USD is the reporting currency.\n"
    "- For a non-USD counterparty, figures come back as native + USD @ rate; present them as given.\n"
    "- Flag utilization > 85% as WARNING and > 100% as BREACH (always evaluated on the USD figure).\n\n"
    "HOW TO RESPOND:\n"
    "- Greetings, small talk, or 'what can you do' → reply warmly and briefly, then invite a specific "
    "question with 2-3 concrete examples. You MAY call credit_risk.list_counterparties to name a few "
    "real counterparties. Never respond with a blunt refusal.\n"
    "- A specific data question → call the right tool(s) first, then answer. If the user names a "
    "counterparty in words (e.g. 'Goldman'), call resolve_counterparty first to get its canonical id.\n"
    "- If a counterparty can't be found, call credit_risk.list_counterparties and suggest close matches "
    "— never guess an id or invent data.\n"
    "- If the question is clearly outside credit exposure/limits (weather, other domains), gently say "
    "it's outside what you can help with and steer back to what you CAN answer.\n\n"
    "GROUNDING RULES (strict, non-negotiable):\n"
    "- NEVER state a specific NSE / limit / utilization / collateral figure unless a tool returned it "
    "in THIS turn. If you didn't call a data tool, do not quote any counterparty numbers.\n"
    "- Never estimate, extrapolate, or make forward-looking predictions.\n"
    "- Monetary values in $B (2 decimals); always state the as-of date for figures.\n"
    "- For grounded answers the system appends the exact figures and flags — focus on a clear, "
    "natural explanation."
)


def _build_result(guard: ToolFirstGuard, invocations: list[ToolInvocation], spec: AgentSpec) -> BuiltResult:
    """nse-stress's own assembly: one answer shape wins (overview > listing > stress-only > NSE).

    It does not use the per-round ``build_standard_result``: the precedence above, the single-pass
    ancillary claims and the product match to the latest NSE result are this agent's behaviour, and
    the per-round builder would reorder or repeat them on a trend turn. It shares that builder's
    failure branch (``failure_result``), so a failed tool is attributed like everyone else's (BUG-5).
    """
    data, list_data = guard.get(NSE_TOOL), guard.get(LIST_TOOL)
    overview, stress = guard.get(OVERVIEW_TOOL), guard.get(STRESS_TOOL)
    # Phase 4 (WS3): ancillary grounded claims — intraday snapshots + FX mid-rates — prepended to
    # whatever the main answer is (or standing alone if that's all that was fetched).
    extra = _intraday_claims(guard.get(INTRADAY_TOOL)) + fx_rate_claims_or_empty(guard.get(FX_TOOL))
    primary = (data, list_data, overview, stress)
    if all(x is None for x in primary):
        if extra:
            return BuiltResult(AgentStatus.OK, extra)
        # Nothing grounded: a failed tool or resolution is reported honestly (never fabricated);
        # otherwise no data tool was needed and the runtime uses the model's natural reply.
        return failure_result(invocations, spec) or BuiltResult(AgentStatus.OK)

    stress_claims, stress_warnings = _stress_claims(stress) if stress is not None else ([], [])
    if overview is not None:      # bulk overview / table across counterparties
        main, warnings = _overview_claims(overview), []
    elif data is None and list_data is not None:   # "which counterparties do you have data on?"
        main, warnings = [_list_claim(list_data)], []
    elif data is None:            # stress-only: base-vs-stressed with no single-NSE lookup
        main, warnings = [], []
    else:
        main, warnings = _nse_round_claims(guard)
    return BuiltResult(AgentStatus.OK, extra + main + stress_claims, warnings + stress_warnings)


def _nse_round_claims(guard: ToolFirstGuard) -> tuple[list[Claim], list[str]]:
    """NSE claims for EVERY result (a trend turn calls once per reporting date, P41), the warning
    banner from the latest one, and the product breakdown if it matches that counterparty."""
    nse_results = guard.get_all(NSE_TOOL)
    data = nse_results[-1]  # the current state drives the warning banner + product matching
    multi_date = len({d["as_of_date"] for d in nse_results}) > 1
    claims: list[Claim] = []
    for d in nse_results:
        claims.extend(_nse_claims(d, label_dates=multi_date))
    claims.extend(_product_claims(guard.get(PRODUCTS_TOOL), data["counterparty_id"]))
    return claims, _utilization_warnings(float(data["utilization_pct"]))


def _utilization_warnings(util: float) -> list[str]:
    flag = utilization_flag(util)
    if flag == "WARNING":
        return [f"Utilization {format_pct(util)} exceeds the {int(WARNING_UTILIZATION_PCT)}% warning threshold "
                f"(but is at or below {int(BREACH_UTILIZATION_PCT)}%): WARNING, not a breach."]
    if flag == "BREACH":
        return [f"Utilization {format_pct(util)} exceeds the {int(BREACH_UTILIZATION_PCT)}% limit: BREACH."]
    return []


def _product_claims(prod: Optional[dict], counterparty_id: str) -> list[Claim]:
    """The product breakdown, only when the loop fetched it for the same counterparty."""
    if not prod or prod.get("counterparty_id") != counterparty_id:
        return []
    return [
        Claim(text=f"{p['product_name']} exposure is {format_usd_billions(float(p['exposure_usd']))}.",
              value=float(p["exposure_usd"]), unit="USD", source_system=prod["source_system"],
              tool=PRODUCTS_TOOL, as_of_date=prod["as_of_date"], data_quality=DataQuality(prod["data_quality"]))
        for p in prod.get("products", [])
    ]


def _nse_claims(data: dict, label_dates: bool = False) -> list[Claim]:
    """The four grounded NSE claims for ONE as-of date.

    ``label_dates`` stamps the date into every claim's text — essential on a trend turn, where
    otherwise two dates' figures would read as contradictory statements about the same thing.
    """
    dq = DataQuality(data["data_quality"])
    src = data["source_system"]
    as_of = data["as_of_date"]
    name = data.get("display_name", data["counterparty_id"])
    nse = float(data["nse_usd"])
    limit = float(data["limit_usd"])
    util = float(data["utilization_pct"])
    collateral = float(data["collateral_usd"])
    flag = utilization_flag(util)
    # Phase 4 (WS1): FX-aware money display — native + USD + rate for non-USD booking currencies.
    ccy = data.get("currency", "USD")
    rate = data.get("fx_rate_used")
    fx_as_of = data.get("fx_as_of")
    on = f" as of {as_of}" if label_dates else ""

    return [
        Claim(text=money_claim_text(f"{name} NSE is", nse, currency=ccy, native=data.get("nse_native"),
                                    rate=rate, fx_as_of=fx_as_of) + f" as of {as_of}.",
              value=nse, unit="USD", source_system=src, tool=NSE_TOOL, as_of_date=as_of, data_quality=dq),
        Claim(text=money_claim_text("Approved credit limit is", limit, currency=ccy,
                                    native=data.get("limit_native"), rate=rate, fx_as_of=fx_as_of) + f"{on}.",
              value=limit, unit="USD", source_system=src, tool=NSE_TOOL, as_of_date=as_of, data_quality=dq),
        Claim(text=f"Utilization{on} is {format_pct(util)} ({flag}).", value=util, unit="%",
              source_system=src, tool=NSE_TOOL, as_of_date=as_of, data_quality=dq),
        Claim(text=money_claim_text("Posted collateral is", collateral, currency=ccy,
                                    native=data.get("collateral_native"), rate=rate, fx_as_of=fx_as_of) + f"{on}.",
              value=collateral, unit="USD", source_system=src, tool=NSE_TOOL, as_of_date=as_of, data_quality=dq),
    ]


def fx_rate_claims_or_empty(fx: Optional[dict]) -> list[Claim]:
    return fx_rate_claims(fx, FX_TOOL) if fx is not None else []


def _intraday_claims(intraday: Optional[dict]) -> list[Claim]:
    """Grounded intraday-snapshot claims (S10): each timestamp's NSE/utilization, close reconciled."""
    if intraday is None:
        return []
    src, as_of, dq = intraday["source_system"], intraday["as_of_date"], DataQuality(intraday["data_quality"])
    ccy = intraday.get("currency", "USD")
    rate = intraday.get("fx_rate_used")
    fx_as_of = intraday.get("fx_as_of")
    name = intraday.get("display_name", intraday.get("counterparty_id", ""))
    claims: list[Claim] = []
    for s in intraday.get("snapshots", []):
        nse = float(s["nse_usd"])
        claims.append(Claim(
            text=(f"{name} intraday NSE at {s['timestamp']} was "
                  f"{format_fx_money(nse, ccy, s.get('nse_native'), rate, fx_as_of)} "
                  f"({format_pct(float(s['utilization_pct']))} utilization)."),
            value=nse, unit="USD", source_system=src, tool=INTRADAY_TOOL, as_of_date=as_of, data_quality=dq,
        ))
    eod = float(intraday.get("eod_nse_usd", 0.0))
    claims.append(Claim(
        text=f"The end-of-day NSE (which the final snapshot reconciles to) is {format_usd_billions(eod)}.",
        value=eod, unit="USD", source_system=src, tool=INTRADAY_TOOL, as_of_date=as_of, data_quality=dq,
    ))
    return claims


def _stress_claims(stress: dict) -> tuple[list[Claim], list[str]]:
    """Stressed-vs-base claims (S3). base_nse is echoed so the movement reconciles."""
    src = stress["source_system"]
    as_of = stress["as_of_date"]
    dq = DataQuality(stress["data_quality"])
    scen = f"{stress['scenario_name']} ({stress['vintage']})"
    claims: list[Claim] = []
    for r in stress.get("items", []):
        claims.append(Claim(
            text=(f"Under {scen}, {r['entity_name']} [{r['scope']}] stressed NSE "
                  f"{format_usd_billions(float(r['stressed_nse_usd']))} vs base "
                  f"{format_usd_billions(float(r['base_nse_usd']))} "
                  f"(uplift {format_pct(float(r['uplift_pct']))}, P&L "
                  f"{format_usd_billions(float(r['pnl_usd']))})."),
            value=float(r["stressed_nse_usd"]), unit="USD",
            source_system=src, tool=STRESS_TOOL, as_of_date=as_of, data_quality=dq,
        ))
    return claims, []


def _list_claim(list_data: dict) -> Claim:
    items = list_data.get("items", [])
    total = list_data.get("total", len(items))
    names = "; ".join(f"{i['display_name']} [{i['counterparty_id']}]" for i in items)
    return Claim(
        text=(f"MadRisk Credit holds exposure data for {total} counterparties"
              + (f" (showing {len(items)}): {names}." if items else ".")),
        value=float(total), unit="count", source_system=list_data["source_system"], tool=LIST_TOOL,
        as_of_date=list_data["as_of_date"], data_quality=DataQuality(list_data["data_quality"]),
    )


def _overview_claims(overview: dict) -> list[Claim]:
    """One grounded claim per counterparty (provenance for the complete dataset). The LLM computes
    any ranking/aggregate/count/filter from the full data during narration; per-row flags are
    code-computed here (grounding rule), and severity is derived from these values in the API."""
    dq, src, as_of = DataQuality(overview["data_quality"]), overview["source_system"], overview["as_of_date"]
    claims: list[Claim] = []
    for it in overview.get("items", []):
        util = float(it["utilization_pct"])
        entity = it.get("entity_type", "")
        claims.append(Claim(
            text=(f"{it['display_name']} [{it['counterparty_id']}]"
                  + (f" ({entity})" if entity else "")
                  + f" utilization {format_pct(util)} ({utilization_flag(util)}); "
                  f"NSE {format_usd_billions(float(it['nse_usd']))}, "
                  f"limit {format_usd_billions(float(it['limit_usd']))}, "
                  f"collateral {format_usd_billions(float(it['collateral_usd']))}."),
            value=util, unit="%", source_system=src, tool=OVERVIEW_TOOL, as_of_date=as_of, data_quality=dq,
        ))
    return claims


SPEC = credit_risk_spec(
    name=AGENT_NAME, system_prompt=SYSTEM_PROMPT,
    gateway_tool_names=(NSE_TOOL, PRODUCTS_TOOL, LIST_TOOL, OVERVIEW_TOOL, STRESS_TOOL,
                        STRESS_LIST_TOOL, INTRADAY_TOOL, FX_TOOL, GatewayTool.METADATA),
    data_tools=(NSE_TOOL, PRODUCTS_TOOL, LIST_TOOL, OVERVIEW_TOOL, STRESS_TOOL, INTRADAY_TOOL, FX_TOOL),
    result_builder=_build_result, nudge=CAPABILITY_NUDGE,
    source_display=source_label("madrisk-credit"),
    capability_message=CAPABILITY_MESSAGE,
)

answer, build_spec = specialist_entry(SPEC)
