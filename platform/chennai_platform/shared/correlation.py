"""Correlation-ID helper and propagation contract."""

from __future__ import annotations

import uuid

CORRELATION_HEADER = "X-Correlation-ID"


def new_correlation_id() -> str:
    """Return a fresh UUID4 correlation ID string."""
    return str(uuid.uuid4())
