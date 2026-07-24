"""Marina Data (marina) REST response models (contracts §4).

Market-risk & capital: HVAR, GSST aggregates, RWA by category, capital ratios, and QoQ RWA
movement attribution. Invariants (S4): movement drivers sum exactly to the period delta;
category RWA sums to total. Money numeric USD; ratios as percentages.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .envelope import Envelope, MoneyEnvelope


# ---- HVAR -----------------------------------------------------------------
class HvarRecord(BaseModel):
    portfolio_id: str
    portfolio_name: str
    confidence: int = Field(..., description="Confidence level, e.g. 99.")
    horizon: str = Field(..., description="Holding horizon, e.g. '10d'.")
    hvar_usd: float
    prior_period: str
    prior_hvar_usd: float
    change_pct: float
    period: str


class HvarResponse(MoneyEnvelope):
    """Complete HVAR set for a period (all portfolios)."""

    period: str
    items: list[HvarRecord]


# ---- GSST -----------------------------------------------------------------
class GsstRecord(BaseModel):
    scenario_id: str
    scenario_name: str
    portfolio_id: str
    portfolio_name: str
    stressed_pnl_usd: float = Field(..., description="Signed P&L (negative = loss).")
    historical_peak_usd: float = Field(..., description="Worst historical loss for context (negative).")
    historical_peak_label: str
    period: str


class GsstResponse(MoneyEnvelope):
    """Complete GSST aggregate set for a period."""

    period: str
    items: list[GsstRecord]


# ---- RWA + capital + movement --------------------------------------------
class RwaCategoryRecord(BaseModel):
    category: str = Field(..., description="CREDIT | MARKET | OPERATIONAL.")
    rwa_usd: float
    approach: str = Field(..., description="STANDARDIZED | IRB | MIXED.")
    pct_of_total: float


class RwaMovementDriver(BaseModel):
    driver: str = Field(..., description="e.g. 'New business', 'Rating downgrades', 'FX movement'.")
    amount_usd: float = Field(..., description="Signed contribution to the QoQ delta.")
    business_line_id: Optional[str] = None


class RwaMovement(BaseModel):
    from_period: str
    to_period: str
    opening_rwa_usd: float
    closing_rwa_usd: float
    delta_usd: float = Field(..., description="closing - opening; equals sum of driver amounts.")
    drivers: list[RwaMovementDriver]
    largest_mover_business_line_id: Optional[str] = None


class RwaResponse(MoneyEnvelope):
    """RWA by category for a period + QoQ movement attribution (drivers sum to delta)."""

    period: str
    framework: str = Field(..., description="Regulatory framework label, e.g. 'Basel III'.")
    categories: list[RwaCategoryRecord]
    total_rwa_usd: float
    movement: Optional[RwaMovement] = None


class CapitalRatioRow(BaseModel):
    period: str
    cet1_ratio_pct: float
    tier1_ratio_pct: float
    total_capital_ratio_pct: float
    regulatory_min_cet1_pct: float = Field(..., description="Stored reference figure, not a verdict.")
    total_rwa_usd: float


class CapitalRatiosResponse(MoneyEnvelope):
    """Capital-adequacy ratios across reporting periods (complete series)."""

    framework: str
    items: list[CapitalRatioRow]


# ---- Phase 3 (WS4): desk-level RWA -----------------------------------------
class DeskRwaRecord(BaseModel):
    """RWA at desk grain. Desk rows sum to their business line; lines sum to total."""

    period: str
    business_line_id: str
    business_line_name: str
    desk_id: str
    desk_name: str
    rwa_usd: float


class BusinessLineRwaTotal(BaseModel):
    business_line_id: str
    business_line_name: str
    rwa_usd: float


class DeskRwaResponse(MoneyEnvelope):
    """Desk-level RWA for a period with business-line rollups reconciling to total."""

    period: str
    items: list[DeskRwaRecord]
    business_line_totals: list[BusinessLineRwaTotal]
    total_rwa_usd: float


# ---- Phase 3 (WS4): Snowflake-style query surface --------------------------
class MarinaQueryRow(BaseModel):
    """One grouped result row from the flexible query surface."""

    period: Optional[str] = None
    business_line_id: Optional[str] = None
    desk_id: Optional[str] = None
    portfolio_id: Optional[str] = None
    scenario_id: Optional[str] = None
    value_usd: float
    row_count: int = Field(..., description="Number of underlying records aggregated into this row.")


class MarinaQueryResponse(MoneyEnvelope):
    """Read-only filter/group query over RWA / HVAR / GSST (schema-validated)."""

    metric: str = Field(..., description="rwa | hvar | gsst.")
    group_by: list[str] = Field(..., description="Grouping keys applied, e.g. ['business_line', 'period'].")
    filters: dict[str, str] = Field(default_factory=dict)
    rows: list[MarinaQueryRow]
    total: int


# ---- Phase 4 (WS1): FX-rates reporting surface -----------------------------
class FxRate(BaseModel):
    """One deterministic daily FX mid-rate: USD per 1 unit of the quote currency."""

    quote_currency: str = Field(..., description="ISO-style quote currency code, e.g. EUR.")
    base_currency: str = Field("USD", description="Always USD in this POC (base/reporting currency).")
    rate: float = Field(..., description="USD per 1 unit of quote_currency (native * rate = USD).")
    as_of_date: str = Field(..., description="ISO date the mid-rate is as-of.")


class FxRatesResponse(Envelope):
    """FX mid-rate series (latest-on-or-before as-of semantics, P20). The USD base is implicit."""

    items: list[FxRate]
    total: int
