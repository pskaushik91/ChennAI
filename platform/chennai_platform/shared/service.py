"""The one FastAPI scaffold for all nine ChennAI apps (refactor plan T2.1, R-17).

``install_common`` wires correlation-ID middleware, the debug-gated fault-injection hook (decision
P17; simulators only), the ChennAI error handler, the ``RequestValidationError`` handler (so a
framework 422 is the canonical error envelope, BUG-1), and standard ``/health`` + ``/ready`` — so
each app's ``main.py`` only declares its own routes. Importing platform is required; importing a
sibling service is not.
"""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable, Mapping
from typing import Annotated, Any

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from chennai_platform.contracts import HealthResponse, ReadyResponse
from chennai_platform.contracts.errors import ErrorCode
from chennai_platform.contracts.faults import (
    FAULT_HEADER,
    FAULT_MALFORMED,
    FAULT_UNAVAILABLE,
    faults_enabled,
)
from chennai_platform.observability import get_logger
from chennai_platform.shared import CORRELATION_HEADER, new_correlation_id
from chennai_platform.shared.errors import ChennAIError, NoDataLoadedError, error_body

# A body that is valid JSON but schema-invalid for every data response (drives F4).
_MALFORMED_BODY = {"unexpected": "schema-invalid upstream body (fault injection)"}

# Today's simulator date rule, kept as a string pattern rather than ``datetime.date`` — which
# accepts a different set of inputs (T2.3). A bad value is a canonical VALIDATION_ERROR.
ISO_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
IsoDate = Annotated[str | None, Query(pattern=ISO_DATE_PATTERN,
                                      description="ISO date; defaults to latest available")]

ReadyCheck = Callable[[], bool | Awaitable[bool]]


def correlation_id_of(request: Request) -> str:
    """This request's correlation ID, as set by the middleware (a fresh one outside it)."""
    return getattr(request.state, "correlation_id", None) or new_correlation_id()


def error_response(request: Request, code: ErrorCode | str, message: str, status_code: int,
                   details: dict | None = None) -> JSONResponse:
    """The canonical error envelope as a response, echoing ``X-Correlation-ID``."""
    cid = correlation_id_of(request)
    return JSONResponse(status_code=status_code, content=error_body(code, message, cid, details),
                        headers={CORRELATION_HEADER: cid})


def _validation_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    """Only ``loc``/``msg``/``type``: raw ``errors()`` can carry unserialisable ``ctx`` and echoes input."""
    return [{"loc": [str(p) for p in e.get("loc", ())], "msg": str(e.get("msg", "")),
             "type": str(e.get("type", ""))} for e in exc.errors()]


async def _run_check(name: str, check: ReadyCheck, logger) -> bool:
    """A readiness probe that raises is simply not ready — /ready never 500s. Its exception TYPE
    is logged (BUG-12): a probe error can echo a path or a provider message, so never its text."""
    try:
        result = check()
        if inspect.isawaitable(result):
            result = await result
        return bool(result)
    except Exception as e:  # noqa: BLE001 — a probe's failure IS its answer
        logger.info("ready check %s failed: %s", name, type(e).__name__)
        return False


def _install_middleware(app: FastAPI, service_name: str, fault_injection: bool) -> None:
    logger = get_logger(service_name)

    @app.middleware("http")
    async def correlation_and_faults(request: Request, call_next):
        cid = request.headers.get(CORRELATION_HEADER) or new_correlation_id()
        request.state.correlation_id = cid

        # Debug-gated fault injection on data endpoints only (never health/ready).
        if fault_injection and faults_enabled() and request.url.path.startswith("/api/"):
            fault = request.headers.get(FAULT_HEADER, "").strip().lower()
            if fault == FAULT_UNAVAILABLE:
                logger.info("fault-inject unavailable path=%s", request.url.path,
                            extra={"correlation_id": cid})
                return error_response(request, ErrorCode.UPSTREAM_UNAVAILABLE,
                                      f"{service_name} is unavailable (injected fault).", 503)
            if fault == FAULT_MALFORMED:
                logger.info("fault-inject malformed path=%s", request.url.path,
                            extra={"correlation_id": cid})
                return JSONResponse(status_code=200, content=_MALFORMED_BODY,
                                    headers={CORRELATION_HEADER: cid})

        response = await call_next(request)
        response.headers[CORRELATION_HEADER] = cid
        return response


def _install_error_handlers(app: FastAPI, service_name: str, validation_message: str,
                            validation_details: bool) -> None:
    logger = get_logger(service_name)

    @app.exception_handler(ChennAIError)
    async def chennai_error_handler(request: Request, exc: ChennAIError):
        logger.info("handled error code=%s msg=%s", exc.code.value, exc.message,
                    extra={"correlation_id": correlation_id_of(request)})
        return error_response(request, exc.code, exc.message, exc.http_status, exc.details)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        details = {"errors": _validation_errors(exc)} if validation_details else None
        return error_response(request, ErrorCode.VALIDATION_ERROR, validation_message, 422, details)


def _install_probes(app: FastAPI, service_name: str, ready_checks: Mapping[str, ReadyCheck]) -> None:
    logger = get_logger(service_name)

    @app.get("/health", response_model=HealthResponse)
    async def health():
        return HealthResponse(status="ok", service=service_name)

    @app.get("/ready", response_model=ReadyResponse)
    async def ready():
        checks = {name: await _run_check(name, check, logger)
                  for name, check in ready_checks.items()}
        ok = all(checks.values())
        return JSONResponse(
            status_code=200 if ok else 503,
            content=ReadyResponse(ready=ok, service=service_name, checks=checks).model_dump(),
        )


def install_common(app: FastAPI, service_name: str, *,  # noqa: PLR0913 — keyword-only options
                   ready_checks: Mapping[str, ReadyCheck],
                   fault_injection: bool = False,
                   validation_message: str = "Invalid request.",
                   validation_details: bool = True) -> None:
    """Wire correlation, (optional) fault hook, error handlers and /health + /ready onto ``app``.

    ``fault_injection`` is for the six simulators only. ``validation_details=False`` keeps the API's
    422 body exactly as it was before T2.1 (``details: null``).
    """
    _install_middleware(app, service_name, fault_injection)
    _install_error_handlers(app, service_name, validation_message, validation_details)
    _install_probes(app, service_name, ready_checks)


def envelope_kwargs(request: Request, source_system: str, as_of_date: str,
                    data_quality: str = "COMPLETE") -> dict:
    """Build the mandatory envelope fields from request state."""
    return {
        "source_system": source_system,
        "as_of_date": as_of_date,
        "data_quality": data_quality,
        "correlation_id": correlation_id_of(request),
    }


def require_anchor(as_of_date: str | None, source_system: str) -> str:
    """A list response's dataset anchor date, or 503 when the database holds no data (BUG-8).

    Never fall back to a fabricated date: an envelope dated 1970 reads as real data.
    """
    if not as_of_date:
        raise NoDataLoadedError(f"{source_system} has no loaded data.",
                                details={"source_system": source_system})
    return as_of_date
