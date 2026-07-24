"""Typed error hierarchy aligned with the contract error shape (contracts/errors.py)."""

from __future__ import annotations

from typing import Any, Optional

from ..contracts.errors import ErrorCode, ErrorDetail, ErrorResponse


class ChennAIError(Exception):
    """Base error carrying a deterministic code and optional structured details.

    ``message`` must never contain secret values.
    """

    code: ErrorCode = ErrorCode.INTERNAL_ERROR
    http_status: int = 500

    def __init__(self, message: str, details: Optional[dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details

    def to_error_response(self, correlation_id: str) -> ErrorResponse:
        return ErrorResponse(
            error=ErrorDetail(
                code=self.code.value,
                message=self.message,
                correlation_id=correlation_id,
                details=self.details,
            )
        )


class NotFoundError(ChennAIError):
    code = ErrorCode.NOT_FOUND
    http_status = 404


class ValidationError(ChennAIError):
    code = ErrorCode.VALIDATION_ERROR
    http_status = 422


class UpstreamUnavailableError(ChennAIError):
    code = ErrorCode.UPSTREAM_UNAVAILABLE
    http_status = 502


class MalformedUpstreamError(ChennAIError):
    code = ErrorCode.MALFORMED_UPSTREAM
    http_status = 502


class StaleDataError(ChennAIError):
    code = ErrorCode.STALE_DATA
    http_status = 200


class AmbiguousEntityError(ChennAIError):
    code = ErrorCode.AMBIGUOUS_ENTITY
    http_status = 409


class ScopeError(ChennAIError):
    code = ErrorCode.SCOPE_ERROR
    http_status = 403


class InternalError(ChennAIError):
    code = ErrorCode.INTERNAL_ERROR
    http_status = 500
