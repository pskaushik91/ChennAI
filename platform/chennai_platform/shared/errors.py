"""Typed error hierarchy aligned with the contract error shape (contracts/errors.py)."""

from __future__ import annotations

from typing import Any, Optional

from ..contracts.errors import ErrorCode, ErrorDetail, ErrorResponse


def error_body(code: ErrorCode | str, message: str, correlation_id: str,
               details: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """The canonical error envelope as a JSON-ready dict — the ONLY place it is built (R-08).

    ``{"error": {"code", "message", "correlation_id", "details"}}`` (platform/CLAUDE.md).
    """
    return ErrorResponse(error=ErrorDetail(
        code=code.value if isinstance(code, ErrorCode) else str(code),
        message=message, correlation_id=correlation_id, details=details,
    )).model_dump()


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
        return ErrorResponse.model_validate(self.to_body(correlation_id))

    def to_body(self, correlation_id: str) -> dict[str, Any]:
        return error_body(self.code, self.message, correlation_id, self.details)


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


class NoDataLoadedError(UpstreamUnavailableError):
    """A simulator whose database holds no data: 503, never an envelope dated 1970 (BUG-8)."""

    http_status = 503
