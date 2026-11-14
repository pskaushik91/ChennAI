"""NSE / Stress specialist agent (Agent 1) — the primary workhorse.

Thin over the shared runtime: system prompt + tool scope + domain thresholds. Warning/
breach flags are computed in CODE from returned numbers (not LLM judgement) and inserted
as structured claims for the LLM to narrate.
"""

from __future__ import annotations

from typing import Any, Optional

from chennai_platform.contracts import AgentResult, AgentStatus, Claim, DataQuality
from chennai_platform.shared import format_pct, format_usd_billions
from chennai_platform.shared.formatting import format_fx_money

# Import the shared runtime (the repo root is an import root: pytest.ini / PYTHONPATH).
from agents._runtime import (
    AgentSpec,
    GatewayToolClient,
    RegistryResolver,
    ToolFirstGuard,
    fx_rate_claims,
    make_gateway_client,
    money_claim_text,
)
from agents._runtime.gateway import ToolInvocation
from agents._runtime.loop import run_agent
from agents.domain.labels import source_label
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


def _build_result(
    guard: ToolFirstGuard, invocations: list[ToolInvocation], correlation_id: str
) -> tuple[AgentStatus, list[Claim], list[str], list[str]]:
    data = guard.get(NSE_TOOL)
    list_data = guard.get(LIST_TOOL)
    overview = guard.get(OVERVIEW_TOOL)
    stress = guard.get(STRESS_TOOL)

    # Phase 4 (WS3): ancillary grounded claims — intraday snapshots + FX mid-rates — prepended
    # to whatever the main answer is (or standing alone if that's all that was fetched).
    extra_claims = _intraday_claims(guard.get(INTRADAY_TOOL)) + fx_rate_claims_or_empty(guard.get(FX_TOOL))

    if data is None and list_data is None and overview is None and stress is None and not extra_claims:
        # No grounded data claim can be made this turn.
        failed = [i for i in invocations if not i.ok]
        if failed:
            # A data tool was attempted but failed (e.g. unknown counterparty / upstream down).
            # Report it honestly, then nudge toward what IS available — never fabricate.
            last = failed[-1]
            limitation = (
                f"I couldn't pull that from {last.tool} (source: {source_label('madrisk-credit')}) — "
                f"{last.error_code}. "
                + CAPABILITY_NUDGE
            )
            return AgentStatus.FAILED, [], [], [limitation]
        # No data tool was needed (greeting / capability / off-topic). Hand back a conversational
        # OK with no claims; the runtime uses the model's natural reply. Grounding is preserved
        # because no data claim / provenance is produced.
        return AgentStatus.OK, [], [], []

    stress_claims, stress_warnings = _stress_claims(stress) if stress is not None else ([], [])

    # Only ancillary intraday/FX claims were grounded this turn.
    if data is None and list_data is None and overview is None and stress is None:
        return AgentStatus.OK, extra_claims, [], []

    # Bulk overview / table across counterparties (+ any stress claims).
    if overview is not None:
        st, claims, warns, lims = _build_overview_result(overview)
        return st, extra_claims + claims + stress_claims, warns + stress_warnings, lims

    # Listing-only answer (e.g. "which counterparties do you have data on?").
    if data is None and list_data is not None:
        st, claims, warns, lims = _build_list_result(list_data)
        return st, extra_claims + claims + stress_claims, warns + stress_warnings, lims

    # Stress-only answer (base-vs-stressed with no single-NSE lookup this turn).
    if data is None and stress is not None:
        return AgentStatus.OK, extra_claims + stress_claims, stress_warnings, []

    # A trend turn calls this tool once per reporting date (P41); build claims for EVERY result
    # so each date is separately grounded and attributable, not just the last one fetched.
    nse_results = guard.get_all(NSE_TOOL) or [data]
    data = nse_results[-1]  # the current state drives the warning banner + product matching
    multi_date = len({d["as_of_date"] for d in nse_results}) > 1

    claims: list[Claim] = []
    for d in nse_results:
        claims.extend(_nse_claims(d, label_dates=multi_date))

    util = float(data["utilization_pct"])
    flag = utilization_flag(util)
    warnings: list[str] = []
    if flag == "WARNING":
        warnings.append(
            f"Utilization {format_pct(util)} exceeds the {int(WARNING_UTILIZATION_PCT)}% warning threshold "
            f"(but is at or below {int(BREACH_UTILIZATION_PCT)}%): WARNING, not a breach."
        )
    elif flag == "BREACH":
        warnings.append(
            f"Utilization {format_pct(util)} exceeds the {int(BREACH_UTILIZATION_PCT)}% limit: BREACH."
        )

    # Optional product breakdown if the loop fetched it.
    prod = guard.get(PRODUCTS_TOOL)
    if prod and prod.get("counterparty_id") == data["counterparty_id"]:
        for p in prod.get("products", []):
            claims.append(
                Claim(
                    text=f"{p['product_name']} exposure is {format_usd_billions(float(p['exposure_usd']))}.",
                    value=float(p["exposure_usd"]), unit="USD", source_system=prod["source_system"],
                    tool=PRODUCTS_TOOL, as_of_date=prod["as_of_date"], data_quality=DataQuality(prod["data_quality"]),
                )
            )

    return AgentStatus.OK, extra_claims + claims + stress_claims, warnings + stress_warnings, []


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


def _build_list_result(
    list_data: dict,
) -> tuple[AgentStatus, list[Claim], list[str], list[str]]:
    dq = DataQuality(list_data["data_quality"])
    src = list_data["source_system"]
    as_of = list_data["as_of_date"]
    items = list_data.get("items", [])
    total = list_data.get("total", len(items))
    names = "; ".join(f"{i['display_name']} [{i['counterparty_id']}]" for i in items)
    claim = Claim(
        text=(
            f"MadRisk Credit holds exposure data for {total} counterparties"
            + (f" (showing {len(items)}): {names}." if items else ".")
        ),
        value=float(total),
        unit="count",
        source_system=src,
        tool=LIST_TOOL,
        as_of_date=as_of,
        data_quality=dq,
    )
    return AgentStatus.OK, [claim], [], []


def _build_overview_result(
    overview: dict,
) -> tuple[AgentStatus, list[Claim], list[str], list[str]]:
    dq = DataQuality(overview["data_quality"])
    src = overview["source_system"]
    as_of = overview["as_of_date"]
    items = overview.get("items", [])

    # One grounded claim per counterparty (provenance for the complete dataset). The LLM computes
    # any ranking/aggregate/count/filter from the full data during narration; per-row flags are
    # code-computed here (grounding rule), and severity is derived from these values in the API.
    claims: list[Claim] = []
    for it in items:
        util = float(it["utilization_pct"])
        flag = utilization_flag(util)
        entity = it.get("entity_type", "")
        claims.append(
            Claim(
                text=(
                    f"{it['display_name']} [{it['counterparty_id']}]"
                    + (f" ({entity})" if entity else "")
                    + f" utilization {format_pct(util)} ({flag}); "
                    f"NSE {format_usd_billions(float(it['nse_usd']))}, "
                    f"limit {format_usd_billions(float(it['limit_usd']))}, "
                    f"collateral {format_usd_billions(float(it['collateral_usd']))}."
                ),
                value=util,
                unit="%",
                source_system=src,
                tool=OVERVIEW_TOOL,
                as_of_date=as_of,
                data_quality=dq,
            )
        )
    return AgentStatus.OK, claims, [], []


def build_spec() -> AgentSpec:
    return AgentSpec(
        name=AGENT_NAME,
        system_prompt=SYSTEM_PROMPT,
        gateway_tool_names=[NSE_TOOL, PRODUCTS_TOOL, LIST_TOOL, OVERVIEW_TOOL,
                            STRESS_TOOL, STRESS_LIST_TOOL, INTRADAY_TOOL, FX_TOOL,
                            GatewayTool.METADATA],
        result_builder=_build_result,
        capability_message=CAPABILITY_MESSAGE,
    )


async def answer(
    question: str,
    history: Optional[list[dict]],
    llm: Any,
    model: str,
    correlation_id: str,
    gateway: Optional[GatewayToolClient] = None,
    resolver: Optional[RegistryResolver] = None,
    guard: Optional[ToolFirstGuard] = None,
    memory_context: Optional[str] = None,
) -> AgentResult:
    """Answer an NSE/stress question end-to-end via the tool-first loop."""
    return await run_agent(
        spec=build_spec(),
        question=question,
        history=history,
        llm=llm,
        model=model,
        gateway=gateway or make_gateway_client(),
        resolver=resolver or RegistryResolver(),
        correlation_id=correlation_id,
        guard=guard,
        memory_context=memory_context,
    )
