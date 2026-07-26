"""Seed expectations-manifest schema (contracts §9).

The machine contract between seed generation and all test suites: per scenario ID →
selected canonical IDs, dates/periods, computed expected values, and invariants.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ScenarioExpectation(BaseModel):
    scenario_id: str = Field(..., description="Stable scenario ID, e.g. S1.")
    description: str
    counterparty_id: str | None = None
    portfolio_id: str | None = None
    as_of_date: str | None = None
    prior_as_of_date: str | None = None
    from_period: str | None = None
    to_period: str | None = None
    intentional_conflict: bool = Field(
        False, description="True only for the F5 pair (consistency-checker-exempt, decision P18)."
    )
    expected: dict[str, Any] = Field(
        default_factory=dict, description="Computed expected values from the generated data."
    )
    invariants: list[str] = Field(default_factory=list)


class ExpectationsManifest(BaseModel):
    generated_at: str
    seed: int
    anchor_as_of_date: str
    snapshot_dates: list[str] = Field(
        default_factory=list,
        description="Reporting snapshot dates every date-stamped system carries data on "
                    "(month-ends then the anchor). Tests read these instead of date literals (P41).",
    )
    scenarios: dict[str, ScenarioExpectation] = Field(default_factory=dict)
