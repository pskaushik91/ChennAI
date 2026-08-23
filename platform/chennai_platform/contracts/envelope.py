"""Common response envelope carried by every data-bearing response (root rule 4)."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class DataQuality(str, Enum):
    """Seeded/served data-quality state for a response."""

    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    STALE = "STALE"


class Envelope(BaseModel):
    """Mandatory provenance fields on every data response.

    Money fields elsewhere are numeric USD; this envelope carries no money.
    ``as_of_date`` is an ISO date string (``YYYY-MM-DD``).
    """

    source_system: str = Field(..., description="Canonical source_system_id, e.g. 'madrisk-credit'.")
    as_of_date: str = Field(..., description="ISO date (YYYY-MM-DD) the data is as-of.")
    data_quality: DataQuality = Field(..., description="COMPLETE | PARTIAL | STALE.")
    correlation_id: str = Field(..., description="Request correlation ID (X-Correlation-ID).")


class MoneyEnvelope(Envelope):
    """Envelope for money-bearing responses (Phase 4 WS1, additive over ``Envelope``).

    USD remains the reporting/threshold currency; the ``*_usd`` fields are authoritative and
    unchanged. These additive fields declare the booking currency and the FX provenance used to
    derive USD from a non-USD native amount. They are USD/None for USD-booked responses, so every
    Phase-1–3 response validates unchanged.
    """

    currency: str = Field("USD", description="Booking currency (ISO-style code) of this response's figures.")
    fx_rate_used: float | None = Field(
        None, description="USD per 1 unit of `currency` used to derive `*_usd`; None when currency is USD."
    )
    fx_as_of: str | None = Field(
        None, description="ISO date the FX rate is as-of (latest-on-or-before); None when currency is USD."
    )
