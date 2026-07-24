"""Shared FastAPI service scaffold for the six REST simulators.

Provides correlation-ID middleware, the debug-gated fault-injection hook (decision P17),
the ChennAI error handler, and standard /health + /ready — so each simulator's main.py only
declares its domain endpoints. Importing platform is required; importing sibling services is not.
"""

from __future__ import annotations

from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from chennai_platform.contracts import HealthResponse, ReadyResponse
from chennai_platform.contracts.faults import (
    FAULT_HEADER,
    FAULT_MALFORMED,
    FAULT_UNAVAILABLE,
    faults_enabled,
)
from chennai_platform.observability import get_logger
from chennai_platform.shared import CORRELATION_HEADER, new_correlation_id
from chennai_platform.shared.errors import ChennAIError

# A body that is valid JSON but schema-invalid for every data response (drives F4).
_MALFORMED_BODY = {"unexpected": "schema-invalid upstream body (fault injection)"}


def install_common(app: FastAPI, service_name: str, ready_check: Callable[[], bool]) -> None:
    """Wire correlation + fault hook + error handler + health/ready onto ``app``."""
    logger = get_logger(service_name)

    @app.middleware("http")
    async def correlation_and_faults(request: Request, call_next):
        cid = request.headers.get(CORRELATION_HEADER) or new_correlation_id()
        request.state.correlation_id = cid

        # Debug-gated fault injection on data endpoints only (never health/ready).
        if faults_enabled() and request.url.path.startswith("/api/"):
            fault = request.headers.get(FAULT_HEADER, "").strip().lower()
            if fault == FAULT_UNAVAILABLE:
                logger.info("fault-inject unavailable path=%s", request.url.path,
                            extra={"correlation_id": cid})
                return JSONResponse(
                    status_code=503,
                    content={"error": {"code": "UPSTREAM_UNAVAILABLE",
                                       "message": f"{service_name} is unavailable (injected fault).",
                                       "correlation_id": cid, "details": None}},
                    headers={CORRELATION_HEADER: cid},
                )
            if fault == FAULT_MALFORMED:
                logger.info("fault-inject malformed path=%s", request.url.path,
                            extra={"correlation_id": cid})
                return JSONResponse(status_code=200, content=_MALFORMED_BODY,
                                    headers={CORRELATION_HEADER: cid})

        response = await call_next(request)
        response.headers[CORRELATION_HEADER] = cid
        return response

    @app.exception_handler(ChennAIError)
    async def chennai_error_handler(request: Request, exc: ChennAIError):
        cid = getattr(request.state, "correlation_id", new_correlation_id())
        logger.info("handled error code=%s msg=%s", exc.code.value, exc.message,
                    extra={"correlation_id": cid})
        return JSONResponse(
            status_code=exc.http_status,
            content=exc.to_error_response(cid).model_dump(),
            headers={CORRELATION_HEADER: cid},
        )

    @app.get("/health", response_model=HealthResponse)
    async def health():
        return HealthResponse(status="ok", service=service_name)

    @app.get("/ready", response_model=ReadyResponse)
    async def ready():
        ok = ready_check()
        return JSONResponse(
            status_code=200 if ok else 503,
            content=ReadyResponse(ready=ok, service=service_name, checks={"database": ok}).model_dump(),
        )


def envelope_kwargs(request: Request, source_system: str, as_of_date: str,
                    data_quality: str = "COMPLETE") -> dict:
    """Build the mandatory envelope fields from request state."""
    return {
        "source_system": source_system,
        "as_of_date": as_of_date,
        "data_quality": data_quality,
        "correlation_id": getattr(request.state, "correlation_id", new_correlation_id()),
    }
