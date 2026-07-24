"""Stress Analyzer (stress-analyzer) REST response models (contracts §4).

Scenario catalogue + stressed results. Every stressed result echoes the base exposure it
reconciles against (S3 invariant): stressed_nse, base_nse, and uplift_pct are arithmetically
consistent. Money numeric USD; formatting only at the response layer.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .envelope import Envelope


class ScenarioRef(BaseModel):
    scenario_id: str
    name: str
    kind: str = Field(..., description="HISTORICAL | RATE_SHOCK | EQUITY_SHOCK | FX_SHOCK | CREDIT_SHOCK.")
    vintage: str = Field(..., description="Calibration vintage, e.g. 2026-Q2.")
    assumptions: str


class ScenariosResponse(Envelope):
    """Paginated stress-scenario catalogue."""

    items: list[ScenarioRef]
    total: int
    limit: int
    offset: int


# ---- Phase 3 (WS4): parameterized shocks + scenario authoring --------------
class ScenarioParameters(BaseModel):
    """The shock parameters a scenario's stressed results are computed from.

    Reconciliation contract: stressed_nse = base_nse * (1 + shock_pct / 100),
    rounded to whole millions — the same arithmetic the seed generator applies.
    """

    shock_type: str = Field(..., description="HISTORICAL | RATE_SHOCK | EQUITY_SHOCK | FX_SHOCK | CREDIT_SHOCK.")
    shock_pct: float = Field(..., description="Uplift applied to base NSE, in percent.")
    calibration_vintage: str
    calibration_inputs: str = Field(..., description="Human-readable calibration basis.")
    author: str = Field(..., description="Authoring team (scenario authoring metadata, read-only).")
    authored_at: str = Field(..., description="ISO date the scenario definition was authored.")


class ScenarioDetailResponse(Envelope):
    """Full definition/assumptions for one scenario."""

    scenario_id: str
    name: str
    kind: str
    vintage: str
    assumptions: str
    parameters: Optional[ScenarioParameters] = None


class StressResult(BaseModel):
    """One entity's stressed exposure under a scenario, reconciled to base."""

    scope: str = Field(..., description="COUNTERPARTY | PORTFOLIO.")
    entity_id: str
    entity_name: str
    base_nse_usd: float = Field(..., description="Base (un-stressed) exposure this reconciles to.")
    stressed_nse_usd: float
    uplift_pct: float = Field(..., description="(stressed-base)/base*100, stored not interpreted.")
    pnl_usd: float = Field(..., description="Estimated P&L impact (negative = loss).")


class StressResultsResponse(Envelope):
    """Complete set of stressed results for a scenario (optionally one entity)."""

    scenario_id: str
    scenario_name: str
    kind: str
    vintage: str
    assumptions: str
    items: list[StressResult]
    total: int
