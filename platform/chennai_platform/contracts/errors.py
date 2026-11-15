"""Deterministic error shape shared by all REST + MCP responses.

Mandated by root's hard rules; contracts §2.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class ErrorCode(str, Enum):
    """Deterministic error codes used across every service, the gateway, and the API."""

    NOT_FOUND = "NOT_FOUND"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UPSTREAM_UNAVAILABLE = "UPSTREAM_UNAVAILABLE"
    MALFORMED_UPSTREAM = "MALFORMED_UPSTREAM"
    STALE_DATA = "STALE_DATA"
    AMBIGUOUS_ENTITY = "AMBIGUOUS_ENTITY"
    SCOPE_ERROR = "SCOPE_ERROR"
    CONFLICT = "CONFLICT"      # a stale write: someone else saved first (Agent Canvas, P81)
    READ_ONLY = "READ_ONLY"    # writes are switched off for this deployment (P81)
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ErrorDetail(BaseModel):
    code: str = Field(..., description="One of ErrorCode.")
    message: str = Field(..., description="Human-readable, secret-free message.")
    correlation_id: str
    details: Optional[dict[str, Any]] = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
