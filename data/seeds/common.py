"""Shared seed-generation helpers (deterministic rounding + anchor-fact type)."""

from __future__ import annotations

from dataclasses import dataclass


def round_millions(x: float) -> float:
    return float(round(x / 1_000_000.0) * 1_000_000)


def to_native(usd_base: float, rate: float, minor_units: int) -> tuple[float, float]:
    """Convert a USD amount to a native amount + the EXACT USD it reconstructs (Phase 4 WS1).

    Returns ``(native, usd)`` where ``usd == round(native * rate, 2)`` holds exactly (no read-time
    float drift). For USD (rate 1.0) this is a no-op on whole-dollar figures. ``native`` is rounded
    to the currency's minor units.
    """
    native = round(usd_base / rate, minor_units)
    usd = round(native * rate, 2)
    return native, usd


@dataclass
class AnchorFact:
    """One counterparty's madrisk anchor-date facts, reused to reconcile other systems."""

    counterparty_id: str
    display_name: str
    entity_type: str
    nse_usd: float
    limit_usd: float
    utilization_pct: float
    collateral_usd: float
    prior_utilization_pct: float
    # Phase 4 (WS1): anchor-date booking currency + native twins + FX provenance (USD/None for USD).
    currency: str = "USD"
    nse_native: float | None = None
    limit_native: float | None = None
    fx_rate_used: float | None = None
    fx_as_of: str | None = None
    minor_units: int = 2
