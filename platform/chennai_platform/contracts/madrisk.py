"""MadRisk Credit (madrisk-credit) REST response models (contracts §4).

Money is numeric USD everywhere; formatting happens only at the response layer.
Field vocabulary follows the underlying-systems doc (NSE, limit, utilization, collateral).
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .envelope import Envelope, MoneyEnvelope


class NseResponse(MoneyEnvelope):
    """Net Stress Exposure snapshot for one counterparty at one as-of date."""

    counterparty_id: str
    display_name: str
    nse_usd: float = Field(..., description="Net Stress Exposure in USD (numeric, authoritative).")
    limit_usd: float = Field(..., description="Approved credit limit in USD (numeric, authoritative).")
    utilization_pct: float = Field(..., description="NSE / limit * 100 (stored, not interpreted).")
    collateral_usd: float = Field(..., description="Posted collateral in USD (numeric).")
    # Phase 4 (WS1): native booking-currency twins; None for USD-booked counterparties.
    nse_native: float | None = Field(
        None, description="NSE in the booking currency; nse_usd == round(nse_native * fx_rate_used, 2)."
    )
    limit_native: float | None = Field(None, description="Approved credit limit in the booking currency.")
    collateral_native: float | None = Field(None, description="Posted collateral in the booking currency.")
    # Phase 3 (WS4): PFE / mark-to-market metrics, additive-optional.
    pfe_usd: float | None = Field(
        None, description="Potential Future Exposure in USD (>= NSE by construction)."
    )
    mtm_usd: float | None = Field(
        None, description="Current mark-to-market exposure in USD (<= NSE by construction)."
    )


class ProductExposure(BaseModel):
    product_id: str
    product_name: str
    exposure_usd: float
    exposure_native: float | None = Field(None, description="Exposure in the booking currency (display).")


class ExposureProductsResponse(MoneyEnvelope):
    """Per-product exposure breakdown for one counterparty at one as-of date."""

    counterparty_id: str
    display_name: str
    products: list[ProductExposure]


class UtilizationRow(BaseModel):
    counterparty_id: str
    display_name: str
    entity_type: str
    nse_usd: float
    limit_usd: float
    utilization_pct: float
    collateral_usd: float
    # Phase 4 (WS1): per-row booking currency + native twin + FX provenance (rows may differ).
    currency: str = Field("USD", description="Booking currency of this row's figures.")
    nse_native: float | None = None
    fx_rate_used: float | None = None
    fx_as_of: str | None = None


class UtilizationOverviewResponse(Envelope):
    """All counterparties' NSE/limit/utilization at one as-of date (bulk overview)."""

    items: list[UtilizationRow]
    total: int
    limit: int
    offset: int


# ---- Phase 3 (WS4): intraday snapshots ------------------------------------
class IntradaySnapshot(BaseModel):
    """One intraday exposure snapshot; the last snapshot of a day equals the daily close."""

    timestamp: str = Field(..., description="ISO timestamp of the snapshot, e.g. 2026-07-01T12:00:00.")
    nse_usd: float
    utilization_pct: float
    nse_native: float | None = Field(None, description="NSE in the booking currency (None for USD).")


class IntradayResponse(MoneyEnvelope):
    """Ordered intraday NSE snapshots for one counterparty on one as-of date."""

    counterparty_id: str
    display_name: str
    snapshots: list[IntradaySnapshot] = Field(
        ..., description="Chronologically ordered; the final snapshot reconciles to the EOD NSE."
    )
    eod_nse_usd: float = Field(..., description="The daily-close NSE the final snapshot equals.")


class CounterpartyRef(BaseModel):
    counterparty_id: str
    display_name: str


class CounterpartiesResponse(Envelope):
    """Paginated list of known counterparties served by madrisk-credit."""

    items: list[CounterpartyRef]
    total: int
    limit: int
    offset: int
