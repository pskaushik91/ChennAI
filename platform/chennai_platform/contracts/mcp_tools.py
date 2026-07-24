"""MCP tool I/O models for the shared gateway (contracts §5).

Phase 1 defines the ``credit_risk.*`` tool inputs; outputs embed the common envelope
via the per-service response models (e.g. NseResponse). Tool discovery/execution
transport shapes live here so gateway and agents agree on them.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


# ---- Tool inputs (typed) ---------------------------------------------------

class GetNseInput(BaseModel):
    counterparty_id: str = Field(..., description="Canonical counterparty_id, e.g. GS_001_NYC.")
    as_of_date: Optional[str] = Field(
        None, description="ISO date; defaults to the latest available as-of date."
    )


class GetExposureProductsInput(BaseModel):
    counterparty_id: str
    as_of_date: Optional[str] = None


class GetIntradayInput(BaseModel):
    counterparty_id: str = Field(..., description="Canonical counterparty_id.")
    as_of_date: Optional[str] = Field(
        None, description="ISO date; defaults to the latest intraday-covered day. Returns ALL snapshots."
    )


class ListCounterpartiesInput(BaseModel):
    limit: Optional[int] = Field(None, ge=1, le=200, description="Max counterparties to return.")
    offset: Optional[int] = Field(None, ge=0, description="Pagination offset.")


class GetUtilizationOverviewInput(BaseModel):
    # Deliberately exposes ONLY as_of_date: the tool always returns the COMPLETE counterparty set
    # so the LLM can never be handed a truncated/mis-ordered subset. Ranking, aggregation, and
    # filtering are performed by the LLM over the full grounded data (project rule).
    as_of_date: Optional[str] = Field(
        None, description="ISO date; defaults to the latest available as-of date."
    )


# ---- stress-analyzer tool inputs ------------------------------------------

class ListScenariosInput(BaseModel):
    limit: Optional[int] = Field(None, ge=1, le=200)
    offset: Optional[int] = Field(None, ge=0)


class GetScenarioInput(BaseModel):
    scenario_id: str = Field(..., description="Canonical scenario_id, e.g. SCN-2008-REPLAY.")
    counterparty_id: Optional[str] = Field(
        None, description="Optional; omit to get the COMPLETE stressed-result set for the scenario."
    )
    as_of_date: Optional[str] = None


# ---- limmon tool inputs ------------------------------------------------------

class GetLimitStatusInput(BaseModel):
    counterparty_id: str = Field(..., description="Canonical counterparty_id.")
    as_of_date: Optional[str] = None


class GetBreachesInput(BaseModel):
    as_of_date: Optional[str] = None
    severity: Optional[str] = Field(
        None, description="Optional filter: WARNING | BREACH | CRITICAL. Omit for ALL breaches."
    )


class GetLimitAuditInput(BaseModel):
    counterparty_id: str = Field(..., description="Canonical counterparty_id.")
    limit_id: Optional[str] = Field(
        None, description="Optional; restrict to one limit's change history. Omit for the COMPLETE set."
    )


# ---- marina tool inputs ---------------------------------------------------

class GetCapitalInput(BaseModel):
    period: Optional[str] = Field(
        None, description="Optional; omit to get the COMPLETE capital-ratio series across periods."
    )


class GetHvarInput(BaseModel):
    period: Optional[str] = Field(None, description="Optional; defaults to the latest period.")


class GetGsstInput(BaseModel):
    period: Optional[str] = Field(None, description="Optional; defaults to the latest period.")
    scenario_id: Optional[str] = None


class GetRwaInput(BaseModel):
    period: Optional[str] = Field(None, description="Optional; defaults to the latest period.")
    # Movement is returned automatically (prior period -> this period); no truncation knobs.


class GetFxRatesInput(BaseModel):
    quote_currency: Optional[str] = Field(
        None, description="Optional ISO-style code (EUR/GBP/JPY/SGD); omit for ALL quote currencies."
    )
    as_of_date: Optional[str] = Field(
        None, description="ISO date; latest mid-rate on or before it (defaults to the latest available)."
    )


class GetDeskRwaInput(BaseModel):
    period: Optional[str] = Field(None, description="Optional reporting period; defaults to the latest.")
    business_line_id: Optional[str] = Field(
        None, description="Optional; restrict to one business line. Omit for ALL desks (complete set)."
    )


class RunQueryInput(BaseModel):
    """Bounded, read-only, whitelisted aggregation over marina metrics (no free-form SQL).

    ``metric`` and every group/filter key are validated against a fixed whitelist by the marina
    service; an unknown key returns a typed VALIDATION_ERROR.
    """

    metric: str = Field(..., description="rwa | hvar | gsst.")
    group_by: Optional[str] = Field(
        None, description="Comma-separated whitelisted keys: period, business_line, desk, portfolio, scenario."
    )
    period: Optional[str] = None
    business_line_id: Optional[str] = None
    desk_id: Optional[str] = None
    portfolio_id: Optional[str] = None
    scenario_id: Optional[str] = None


class ListDocumentsInput(BaseModel):
    linked_issue: Optional[str] = Field(
        None, description="Optional ticket key to filter by. Omit for the COMPLETE document list."
    )


class GetDocumentInput(BaseModel):
    doc_id: str = Field(..., description="Canonical document id, e.g. DOC-001.")


# ---- work-management tool inputs ------------------------------------------

class GetIssuesInput(BaseModel):
    epic_key: Optional[str] = None
    sprint: Optional[str] = None
    status: Optional[str] = None
    blocked: Optional[bool] = Field(None, description="True to return only blocker issues.")
    release_id: Optional[str] = None


class GetReleasesInput(BaseModel):
    release_id: Optional[str] = Field(None, description="Optional; omit for the release list.")


# ---- lineage tool inputs --------------------------------------------------

class GetMetadataInput(BaseModel):
    term: Optional[str] = Field(None, description="Concept/metric term, e.g. 'NSE'.")
    attribute_id: Optional[str] = Field(None, description="Canonical attribute_id.")
    alias: Optional[str] = Field(None, description="Business alias to map to a canonical entity.")


# ---- Discovery & execution transport --------------------------------------

class ToolDescriptor(BaseModel):
    """One entry in the tool registry returned by discovery."""

    name: str = Field(..., description="Namespaced tool name, e.g. credit_risk.get_nse.")
    domain: str
    description: str = Field(
        ..., description="NL description incl. positive uses AND explicit 'Do NOT use for…'."
    )
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    source_system: str


class ToolInvokeRequest(BaseModel):
    """Execution request. ``agent`` is self-declared (no auth — scoping guard only)."""

    agent: Optional[str] = Field(None, description="Self-declared calling agent for scope guard.")
    arguments: dict[str, Any] = Field(default_factory=dict)
    correlation_id: Optional[str] = None
