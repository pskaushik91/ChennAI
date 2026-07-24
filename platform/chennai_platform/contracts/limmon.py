"""LimMon (lms) REST response models (contracts §4).

Entity » sub-entity » product limit hierarchy with utilization, hard/soft classification,
breach severity, expiry, and approving authority. Severity is a STORED classification
(NONE | WARNING | BREACH | CRITICAL); agents present it, never recompute it from prose.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .envelope import Envelope, MoneyEnvelope


class LimitRecord(BaseModel):
    """One node in the limit hierarchy."""

    limit_id: str
    level: str = Field(..., description="ENTITY | SUB_ENTITY | PRODUCT.")
    parent_id: Optional[str] = Field(None, description="Parent limit_id (None at ENTITY level).")
    counterparty_id: str
    legal_entity_id: Optional[str] = None
    product_id: Optional[str] = None
    label: str = Field(..., description="Human-readable hierarchy label.")
    limit_usd: float
    utilized_usd: float
    utilization_pct: float
    limit_type: str = Field(..., description="HARD (regulatory) | SOFT (internal guidance).")
    breach_status: str = Field(..., description="NONE | WARNING | BREACH | CRITICAL (stored).")
    expiry_date: str
    approving_authority: str
    # Phase 3 (WS4): temporary / pending-approval limit states, additive with a safe default.
    status: str = Field(
        "ACTIVE", description="ACTIVE | TEMPORARY | PENDING_APPROVAL (stored limit state)."
    )
    # Phase 4 (WS1): booking currency + native twins + FX provenance; USD/None for USD-booked.
    currency: str = Field("USD", description="Booking currency of this limit's figures.")
    limit_native: float | None = None
    utilized_native: float | None = None
    fx_rate_used: float | None = None
    fx_as_of: str | None = None


class LimitStatusResponse(MoneyEnvelope):
    """Full limit hierarchy for one counterparty at an as-of date."""

    counterparty_id: str
    display_name: str
    items: list[LimitRecord]


class BreachRecord(LimitRecord):
    """A breached limit annotated with its counterparty display name (cross-counterparty view)."""

    display_name: str
    over_limit_usd: float = Field(..., description="utilized_usd - limit_usd (>0 for a breach).")


class BreachesResponse(Envelope):
    """Cross-counterparty breach list, filterable by severity."""

    items: list[BreachRecord]
    total: int
    limit: int
    offset: int


# ---- Phase 3 (WS4): limit-change audit history -----------------------------
class LimitAuditRecord(BaseModel):
    """One recorded limit change (who/when/what, prior → new). Read-only history.

    Chain integrity contract: consecutive changes for the same limit link
    (change[i].new_value == change[i+1].prior_value) and the final new_value
    equals the currently stored limit amount.
    """

    change_id: str
    limit_id: str
    counterparty_id: str
    changed_at: str = Field(..., description="ISO date of the change.")
    changed_by: str
    field: str = Field(..., description="The changed field, e.g. 'limit_usd'.")
    prior_value: float
    new_value: float
    reason: str


class LimitAuditResponse(Envelope):
    """Audit history for a counterparty's limits (optionally one limit), oldest first."""

    counterparty_id: str
    items: list[LimitAuditRecord]
    total: int
    limit: int
    offset: int
