"""Tool registry, description standard, and agent scoping matrix (config-driven).

The registry holds the full namespaced tool catalogue across all six domains
(``credit_risk``, ``stress``, ``limits``, ``marina``, ``work``, ``lineage``) — 22 tools as of
Phase 4 WS3 (decision P37, which raised it from 15 and partially reversed P31). Every tool name
must match the namespacing regex from mcp/CLAUDE.md, asserted at import time by both transports.

The registry/scoping design is transport-agnostic: the HTTP surface (``main.py``) and the stdio
MCP server (``stdio_server.py``) serve this ONE dict through the shared execution core
(``invoke.py``), so HTTP<->stdio parity holds by construction (P24).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Type

from chennai_platform.contracts import (
    BreachesResponse,
    CapitalRatiosResponse,
    CounterpartiesResponse,
    DeskRwaResponse,
    DocumentDetailResponse,
    DocumentsResponse,
    ExposureProductsResponse,
    FxRatesResponse,
    GetBreachesInput,
    GetCapitalInput,
    GetDeskRwaInput,
    GetDocumentInput,
    GetExposureProductsInput,
    GetFxRatesInput,
    GetGsstInput,
    GetHvarInput,
    GetIntradayInput,
    GetIssuesInput,
    GetLimitAuditInput,
    GetLimitStatusInput,
    GetMetadataInput,
    GetNseInput,
    GetReleasesInput,
    GetRwaInput,
    GetScenarioInput,
    GetUtilizationOverviewInput,
    GsstResponse,
    HvarResponse,
    IntradayResponse,
    IssuesResponse,
    LimitAuditResponse,
    LimitStatusResponse,
    ListCounterpartiesInput,
    ListDocumentsInput,
    ListScenariosInput,
    MarinaQueryResponse,
    MetadataResponse,
    NseResponse,
    ReleasesResponse,
    RunQueryInput,
    RwaResponse,
    ScenariosResponse,
    StressResultsResponse,
    UtilizationOverviewResponse,
)
from chennai_platform.shared.settings import load_settings
from pydantic import BaseModel

TOOL_NAME_RE = re.compile(r"^(credit_risk|stress|limits|marina|work|lineage)\.[a-z_]+$")


@dataclass
class ToolSpec:
    name: str
    domain: str
    source_system: str
    description: str
    input_model: Type[BaseModel]
    output_model: Type[BaseModel]
    # The simulator's process name in config/services.toml. Its URL is resolved per call, never
    # frozen at import, so a `<PREFIX>_BASE_URL` override set before a call is honoured (P66).
    upstream: str
    path: str
    # Map validated input -> query params for the upstream GET.
    query_builder: Callable[[BaseModel], dict[str, str]] = field(default=lambda m: {})
    # Optional: build the request PATH from the validated input (for path params like /{doc_id}).
    path_builder: Callable[[BaseModel], str] | None = None
    # Optional: the templated form of ``path_builder``'s output, e.g. "/api/v1/documents/{doc_id}".
    # Documentation only — ``scripts/gen_artifacts.py`` renders it so generated catalogues show the
    # real shape instead of the unparameterized ``path``. Never used to build a request.
    path_template: str | None = None

    @property
    def base_url(self) -> str:
        return load_settings().url(self.upstream)

    @property
    def display_path(self) -> str:
        return self.path_template or self.path


def _nse_query(m: BaseModel) -> dict[str, str]:
    q = {"counterparty_id": m.counterparty_id}
    if m.as_of_date:
        q["as_of_date"] = m.as_of_date
    return q


def _counterparties_query(m: BaseModel) -> dict[str, str]:
    q: dict[str, str] = {}
    if getattr(m, "limit", None) is not None:
        q["limit"] = str(m.limit)
    if getattr(m, "offset", None) is not None:
        q["offset"] = str(m.offset)
    return q


def _overview_query(m: BaseModel) -> dict[str, str]:
    q: dict[str, str] = {}
    if getattr(m, "as_of_date", None):
        q["as_of_date"] = m.as_of_date
    return q


def _generic_query(m: BaseModel) -> dict[str, str]:
    """Serialize every set (non-None) input field to an upstream query param.

    Input models are tailored per endpoint, so their fields map 1:1 to the accepted params.
    Booleans render as lowercase strings (FastAPI accepts them for bool query params).
    """
    out: dict[str, str] = {}
    for key, val in m.model_dump(exclude_none=True).items():
        out[key] = "true" if val is True else ("false" if val is False else str(val))
    return out


TOOLS: dict[str, ToolSpec] = {
    "credit_risk.get_nse": ToolSpec(
        name="credit_risk.get_nse",
        domain="credit_risk",
        source_system="madrisk-credit",
        description=(
            "Get Net Stress Exposure (NSE), approved credit limit, utilization %, and posted "
            "collateral for one counterparty at an as-of date, from MadRisk Credit. "
            "Use for: 'what is our NSE/exposure/utilization vs limit for <counterparty>'. "
            "Do NOT use for: limit hierarchy or hard/soft breach management (use limits.get_status), "
            "stress-scenario impacts (use stress.get_scenario), or capital/RWA/HVAR (use marina.*)."
        ),
        input_model=GetNseInput,
        output_model=NseResponse,
        upstream="madrisk-credit",
        path="/api/v1/nse",
        query_builder=_nse_query,
    ),
    "credit_risk.get_exposure_products": ToolSpec(
        name="credit_risk.get_exposure_products",
        domain="credit_risk",
        source_system="madrisk-credit",
        description=(
            "Get the per-product exposure breakdown (FX derivatives, bonds, loans, etc.) for one "
            "counterparty at an as-of date, from MadRisk Credit. "
            "Use for: 'break down <counterparty> exposure by product'. "
            "Do NOT use for: total NSE/utilization headline (use credit_risk.get_nse) or limits (use limits.*)."
        ),
        input_model=GetExposureProductsInput,
        output_model=ExposureProductsResponse,
        upstream="madrisk-credit",
        path="/api/v1/exposure/products",
        query_builder=_nse_query,
    ),
    "credit_risk.list_counterparties": ToolSpec(
        name="credit_risk.list_counterparties",
        domain="credit_risk",
        source_system="madrisk-credit",
        description=(
            "List the counterparties that MadRisk Credit holds exposure data for (paginated). "
            "Use for: 'which counterparties do you have data on', 'what can I ask about'. "
            "Returns canonical counterparty_id and display name for each. "
            "Do NOT use for: a specific counterparty's NSE/utilization (use credit_risk.get_nse) "
            "or product breakdowns (use credit_risk.get_exposure_products)."
        ),
        input_model=ListCounterpartiesInput,
        output_model=CounterpartiesResponse,
        upstream="madrisk-credit",
        path="/api/v1/counterparties",
        query_builder=_counterparties_query,
    ),
    "credit_risk.get_intraday": ToolSpec(
        name="credit_risk.get_intraday",
        domain="credit_risk",
        source_system="madrisk-credit",
        description=(
            "Get the COMPLETE ordered set of intraday NSE snapshots for one counterparty on an as-of "
            "date from MadRisk Credit — each snapshot's timestamp, NSE, utilization %, and (for a "
            "non-USD counterparty) the native amount; the final snapshot reconciles to the daily "
            "close. Use for: 'how did <counterparty>'s exposure move through the day', intraday peak "
            "vs close. It returns ALL snapshots for the day (no truncation); analyze them yourself. "
            "Do NOT use for: the daily headline NSE (use credit_risk.get_nse) or cross-counterparty "
            "questions (use credit_risk.get_utilization_overview)."
        ),
        input_model=GetIntradayInput,
        output_model=IntradayResponse,
        upstream="madrisk-credit",
        path="/api/v1/exposure/intraday",
        query_builder=_nse_query,
    ),
    "credit_risk.get_utilization_overview": ToolSpec(
        name="credit_risk.get_utilization_overview",
        domain="credit_risk",
        source_system="madrisk-credit",
        description=(
            "Return the COMPLETE set of ALL counterparties at an as-of date, each with counterparty "
            "id, name, entity type, NSE, approved limit, utilization %, and collateral. This is the "
            "full grounded dataset for ANY cross-counterparty analysis — rankings ('top/bottom N by "
            "utilization/NSE/limit'), aggregates ('average/median/sum', 'how many above X%'), "
            "filters/segments ('banks only', 'in warning/breach'), and tables. It always returns "
            "every counterparty (no truncation); perform the ranking/aggregation/filtering yourself "
            "over the returned rows. Call it ONCE per question. "
            "Do NOT use for: a single counterparty's detail (use credit_risk.get_nse) or a product "
            "breakdown (use credit_risk.get_exposure_products)."
        ),
        input_model=GetUtilizationOverviewInput,
        output_model=UtilizationOverviewResponse,
        upstream="madrisk-credit",
        path="/api/v1/utilization",
        query_builder=_overview_query,
    ),
    # ---- stress-analyzer -------------------------------------------------
    "stress.list_scenarios": ToolSpec(
        name="stress.list_scenarios", domain="stress", source_system="stress-analyzer",
        description=(
            "List the stress-test scenarios (2008 replay, rate/FX/equity shocks) with vintage and "
            "assumptions, from Stress Analyzer. Use for: 'what scenarios are available'. "
            "Do NOT use for: a scenario's stressed results (use stress.get_scenario) or HVAR/GSST "
            "aggregates (use marina.get_hvar / marina.get_gsst)."
        ),
        input_model=ListScenariosInput, output_model=ScenariosResponse,
        upstream="stress-analyzer", path="/api/v1/scenarios", query_builder=_generic_query,
    ),
    "stress.get_scenario": ToolSpec(
        name="stress.get_scenario", domain="stress", source_system="stress-analyzer",
        description=(
            "Get stressed counterparty/portfolio results under a named scenario from Stress Analyzer: "
            "each result echoes the base (un-stressed) NSE it reconciles to, the stressed NSE, the "
            "uplift %, and the P&L impact. Provide scenario_id (required); omit counterparty_id to get "
            "the COMPLETE result set for that scenario. Use for: 'what is <cp>'s exposure under the "
            "2008 replay / +300bps rate shock', base-vs-stressed comparisons. "
            "Do NOT use for: current (un-stressed) NSE (use credit_risk.get_nse) or capital/RWA (use marina.*)."
        ),
        input_model=GetScenarioInput, output_model=StressResultsResponse,
        upstream="stress-analyzer", path="/api/v1/results", query_builder=_generic_query,
    ),
    # ---- limmon -------------------------------------------------------------
    "limits.get_status": ToolSpec(
        name="limits.get_status", domain="limits", source_system="lms",
        description=(
            "Get the full limit hierarchy (entity » sub-entity » product) for a counterparty from "
            "LimMon: each node's approved limit, utilized amount, utilization %, HARD/SOFT type, "
            "stored breach status (NONE/WARNING/BREACH/CRITICAL), expiry, and approving authority. "
            "Use for: 'has <cp> breached any limits', 'show <cp>'s limit hierarchy'. "
            "Do NOT use for: stress exposure/NSE (use credit_risk.get_nse) or capital (use marina.*)."
        ),
        input_model=GetLimitStatusInput, output_model=LimitStatusResponse,
        upstream="limmon", path="/api/v1/limits", query_builder=_generic_query,
    ),
    "limits.get_breaches": ToolSpec(
        name="limits.get_breaches", domain="limits", source_system="lms",
        description=(
            "Return the COMPLETE set of limit breaches across ALL counterparties from LimMon, "
            "optionally filtered by severity (WARNING/BREACH/CRITICAL). Use for: 'which counterparties "
            "are in breach today', cross-counterparty breach summaries. "
            "Do NOT use for: one named counterparty, even 'does <cp> have breaches?' — use "
            "limits.get_status (this returns ALL counterparties and would mix in unrelated breaches)."
        ),
        input_model=GetBreachesInput, output_model=BreachesResponse,
        upstream="limmon", path="/api/v1/breaches", query_builder=_generic_query,
    ),
    "limits.get_limit_audit": ToolSpec(
        name="limits.get_limit_audit", domain="limits", source_system="lms",
        description=(
            "Get the COMPLETE limit-change audit history for a counterparty from LimMon (optionally "
            "one limit_id): who changed what, when, prior→new value, and reason — oldest first. Chains "
            "link (each change's new_value is the next change's prior_value) and terminate at the "
            "currently stored limit. Use for: 'how has <counterparty>'s limit changed', 'who last "
            "raised the limit and why', temporary/pending-approval history. "
            "Do NOT use for: the current limit hierarchy/breach status (use limits.get_status)."
        ),
        input_model=GetLimitAuditInput, output_model=LimitAuditResponse,
        upstream="limmon", path="/api/v1/limit-audit", query_builder=_generic_query,
    ),
    # ---- marina ----------------------------------------------------------
    "marina.get_capital": ToolSpec(
        name="marina.get_capital", domain="marina", source_system="marina",
        description=(
            "Get capital-adequacy ratios (CET1, Tier 1, Total) per reporting period plus the total RWA "
            "and the stored regulatory-minimum reference, from Marina. Omit period for the COMPLETE "
            "series across quarters. Use for: 'what is our CET1 ratio', capital-adequacy trends. "
            "Present numbers; NEVER state a compliance verdict. "
            "Do NOT use for: RWA category detail/movement (use marina.get_rwa) or HVAR/GSST (use "
            "marina.get_hvar / marina.get_gsst)."
        ),
        input_model=GetCapitalInput, output_model=CapitalRatiosResponse,
        upstream="marina", path="/api/v1/capital-ratios", query_builder=_generic_query,
    ),
    "marina.get_hvar": ToolSpec(
        name="marina.get_hvar", domain="marina", source_system="marina",
        description=(
            "Get Historical Value-at-Risk (HVAR, 99% / stated horizon) per portfolio with prior-period "
            "values and change %, from Marina. Use for: 'what is our 10-day HVAR for <portfolio>'. "
            "Do NOT use for: forward stress P&L (use marina.get_gsst) or credit NSE (use credit_risk.get_nse)."
        ),
        input_model=GetHvarInput, output_model=HvarResponse,
        upstream="marina", path="/api/v1/hvar", query_builder=_generic_query,
    ),
    "marina.get_gsst": ToolSpec(
        name="marina.get_gsst", domain="marina", source_system="marina",
        description=(
            "Get GSST aggregate results (stressed P&L per scenario/portfolio, with historical-peak "
            "context) from Marina. Optionally filter by scenario_id. Use for: 'what would <portfolio> "
            "lose under the +300bps rate shock', GSST vs historical peak. "
            "Do NOT use for: scenario definitions or counterparty stressed NSE (use stress.get_scenario)."
        ),
        input_model=GetGsstInput, output_model=GsstResponse,
        upstream="marina", path="/api/v1/gsst", query_builder=_generic_query,
    ),
    "marina.get_rwa": ToolSpec(
        name="marina.get_rwa", domain="marina", source_system="marina",
        description=(
            "Get RWA by category (credit/market/operational, with Standardized/IRB approach and % of "
            "total) for a period, PLUS the quarter-over-quarter movement attribution whose drivers sum "
            "exactly to the delta, from Marina. Omit period for the latest. Use for: 'RWA by category', "
            "'why did RWA change this quarter', movement drivers. "
            "Do NOT use for: capital ratios (use marina.get_capital) or stress exposure (use stress.get_scenario)."
        ),
        input_model=GetRwaInput, output_model=RwaResponse,
        upstream="marina", path="/api/v1/rwa", query_builder=_generic_query,
    ),
    "marina.get_desk_rwa": ToolSpec(
        name="marina.get_desk_rwa", domain="marina", source_system="marina",
        description=(
            "Get desk-level RWA for a period from Marina: the COMPLETE set of ALL desks (optionally "
            "one business line) with per-desk RWA, plus business-line rollups that reconcile to the "
            "total. Use for: 'RWA by desk', 'which desk carries the most RWA', desk→business-line "
            "breakdowns. It returns every desk (no truncation); rank/sum yourself over the rows. "
            "Do NOT use for: RWA by risk category or QoQ movement (use marina.get_rwa) or capital "
            "ratios (use marina.get_capital)."
        ),
        input_model=GetDeskRwaInput, output_model=DeskRwaResponse,
        upstream="marina", path="/api/v1/rwa/desks", query_builder=_generic_query,
    ),
    "marina.run_query": ToolSpec(
        name="marina.run_query", domain="marina", source_system="marina",
        description=(
            "Run a bounded, read-only, WHITELISTED aggregation over Marina metrics (rwa | hvar | "
            "gsst): group by any of period/business_line/desk/portfolio/scenario and filter by the "
            "same keys; returns grouped SUM rows with row counts. This is NOT free-form SQL — only "
            "whitelisted metric/group/filter keys are accepted; an unknown key returns a validation "
            "error. Use for: flexible 'total RWA by business line for 2026-Q2', 'GSST P&L by scenario' "
            "roll-ups. Do NOT use for: single-record detail (use the specific marina.* tool)."
        ),
        input_model=RunQueryInput, output_model=MarinaQueryResponse,
        upstream="marina", path="/api/v1/query", query_builder=_generic_query,
    ),
    "marina.get_fx_rates": ToolSpec(
        name="marina.get_fx_rates", domain="marina", source_system="marina",
        description=(
            "Get FX mid-rates (USD per 1 unit of a quote currency: EUR/GBP/JPY/SGD) from Marina, "
            "optionally for one quote_currency and/or as-of date (latest on or before). USD is the "
            "base/reporting currency. Use for: 'what EUR/USD rate was used', converting a native "
            "booking-currency figure, explaining an FX-driven change. Data tools already report "
            "USD figures; use this only to state or explain the rate applied. "
            "Do NOT use for: exposure/limit/RWA figures (use the relevant data tool)."
        ),
        input_model=GetFxRatesInput, output_model=FxRatesResponse,
        upstream="marina", path="/api/v1/fx/rates", query_builder=_generic_query,
    ),
    # ---- work-management -------------------------------------------------
    "work.get_issues": ToolSpec(
        name="work.get_issues", domain="work", source_system="work-management",
        description=(
            "Get JIRA-style issues from work-management, filterable by epic_key, sprint, status, "
            "release_id, or blocked=true (blockers only). Returns keys, summaries, status, assignee, "
            "category, and blocker reasons. Use for: 'what's blocking the current sprint', 'status of "
            "epic <key>', 'issues in release <id>'. "
            "Do NOT use for: risk/financial data (use the risk tools)."
        ),
        input_model=GetIssuesInput, output_model=IssuesResponse,
        upstream="work-management", path="/api/v1/issues", query_builder=_generic_query,
    ),
    "work.get_releases": ToolSpec(
        name="work.get_releases", domain="work", source_system="work-management",
        description=(
            "Get the release list (version, date, status, linked issue keys) from work-management, for "
            "compiling release notes. Use for: 'what releases are there', 'what shipped in the latest "
            "release' (then use work.get_issues with the release_id for the categorized items). "
            "Do NOT use for: ticket status Q&A (use work.get_issues)."
        ),
        input_model=GetReleasesInput, output_model=ReleasesResponse,
        upstream="work-management", path="/api/v1/releases", query_builder=_generic_query,
    ),
    "work.list_documents": ToolSpec(
        name="work.list_documents", domain="work", source_system="work-management",
        description=(
            "List the COMPLETE set of Confluence-style documents from work-management (optionally "
            "filtered to those linking one ticket key): id, title, space, author, labels, linked "
            "issues, and dates. Use for: 'what runbooks/release notes exist', finding the document "
            "for a topic before fetching it. It returns all documents (no truncation). "
            "Do NOT use for: a document's full body + comments (use work.get_document) or ticket "
            "status (use work.get_issues)."
        ),
        input_model=ListDocumentsInput, output_model=DocumentsResponse,
        upstream="work-management", path="/api/v1/documents", query_builder=_generic_query,
    ),
    "work.get_document": ToolSpec(
        name="work.get_document", domain="work", source_system="work-management",
        description=(
            "Get one Confluence-style document from work-management by doc_id — its full body, "
            "author, linked issue keys, and ALL its comments (author, date, text). Use for: 'show the "
            "2026.05 release notes', 'what does the credit-risk refresh runbook say', reading a "
            "document's content + discussion. "
            "Do NOT use for: listing documents (use work.list_documents) or ticket detail (use "
            "work.get_issues)."
        ),
        input_model=GetDocumentInput, output_model=DocumentDetailResponse,
        upstream="work-management", path="/api/v1/documents",
        path_builder=lambda m: f"/api/v1/documents/{m.doc_id}",
        path_template="/api/v1/documents/{doc_id}",
    ),
    # ---- lineage (atlas) -------------------------------------------------
    "lineage.get_metadata": ToolSpec(
        name="lineage.get_metadata", domain="lineage", source_system="atlas-lineage",
        description=(
            "Get grounded metadata from ATLAS: a metric/term definition, its data-quality state, its "
            "lineage chain (upstream & downstream with transformations), and/or a business-alias→canonical "
            "entity mapping. Provide term (e.g. 'NSE'), attribute_id, or alias (e.g. 'Goldman'). "
            "Use for: 'what does NSE mean', 'where does the NSE figure come from', 'what entity is <alias>'. "
            "Returns MEANING and STRUCTURE, never live metric values. "
            "Do NOT use for: actual figures (use the relevant data tool)."
        ),
        input_model=GetMetadataInput, output_model=MetadataResponse,
        upstream="atlas-lineage", path="/api/v1/metadata", query_builder=_generic_query,
    ),
}

# Agent scoping matrix (a guardrail, not a security boundary — caller identity is
# self-declared; ChennAI has no auth). Each entry is a set of DOMAINS ("*" = full catalogue) plus,
# for Phase 4 (WS3), optional single TOOL names granting one cross-domain tool without the whole
# domain (e.g. nse-stress/limmon get marina.get_fx_rates to explain FX, not all of marina.*).
AGENT_SCOPES: dict[str, set[str]] = {
    "orchestrator": {"*"},
    "nse-stress": {"credit_risk", "stress", "lineage", "marina.get_fx_rates"},
    "limmon": {"limits", "lineage", "marina.get_fx_rates"},
    "jira": {"work", "lineage"},
    "capital-rwa": {"marina", "lineage"},
    "gsst-hvar": {"marina", "stress", "lineage"},
    "release-notes": {"work", "lineage"},
}


def agent_can_call(agent: str | None, tool: ToolSpec) -> bool:
    """True if the (self-declared) agent is permitted this tool's domain or the specific tool."""
    if agent is None:
        return True  # unscoped callers (e.g. discovery/tests) are allowed
    scopes = AGENT_SCOPES.get(agent)
    if scopes is None:
        return False
    return "*" in scopes or tool.domain in scopes or tool.name in scopes


def scoped_tools(agent: str | None) -> list[ToolSpec]:
    if agent is None:
        return list(TOOLS.values())
    return [t for t in TOOLS.values() if agent_can_call(agent, t)]
