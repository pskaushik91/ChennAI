"""MadRisk Credit FastAPI app: read-only NSE/exposure/counterparties over SQLite."""

from __future__ import annotations

import re

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from chennai_platform.contracts import (
    CounterpartiesResponse,
    CounterpartyRef,
    DataQuality,
    ExposureProductsResponse,
    HealthResponse,
    IntradayResponse,
    IntradaySnapshot,
    NseResponse,
    ProductExposure,
    ReadyResponse,
    UtilizationOverviewResponse,
    UtilizationRow,
)
from chennai_platform.contracts.faults import (
    FAULT_HEADER,
    FAULT_MALFORMED,
    FAULT_UNAVAILABLE,
    faults_enabled,
)
from chennai_platform.shared import CORRELATION_HEADER, new_correlation_id
from chennai_platform.shared.errors import ChennAIError, NotFoundError, ValidationError
from chennai_platform.observability import get_logger

from . import db
from .settings import DB_PATH, DISPLAY_NAME, SOURCE_SYSTEM

logger = get_logger("madrisk-credit")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def create_app() -> FastAPI:
    app = FastAPI(title="MadRisk Credit Simulator", version="0.1.0")

    @app.middleware("http")
    async def correlation_mw(request: Request, call_next):
        cid = request.headers.get(CORRELATION_HEADER) or new_correlation_id()
        request.state.correlation_id = cid
        # Debug-gated fault injection on data endpoints (F1/F4, decision P17).
        if faults_enabled() and request.url.path.startswith("/api/"):
            fault = request.headers.get(FAULT_HEADER, "").strip().lower()
            if fault == FAULT_UNAVAILABLE:
                return JSONResponse(
                    status_code=503,
                    content={"error": {"code": "UPSTREAM_UNAVAILABLE",
                                       "message": f"{SOURCE_SYSTEM} is unavailable (injected fault).",
                                       "correlation_id": cid, "details": None}},
                    headers={CORRELATION_HEADER: cid},
                )
            if fault == FAULT_MALFORMED:
                return JSONResponse(status_code=200, content={"unexpected": "schema-invalid body"},
                                    headers={CORRELATION_HEADER: cid})
        response = await call_next(request)
        response.headers[CORRELATION_HEADER] = cid
        return response

    @app.exception_handler(ChennAIError)
    async def chennai_error_handler(request: Request, exc: ChennAIError):
        cid = getattr(request.state, "correlation_id", new_correlation_id())
        logger.info("handled error code=%s msg=%s", exc.code.value, exc.message, extra={"correlation_id": cid})
        return JSONResponse(
            status_code=exc.http_status,
            content=exc.to_error_response(cid).model_dump(),
            headers={CORRELATION_HEADER: cid},
        )

    @app.get("/health", response_model=HealthResponse)
    async def health():
        return HealthResponse(status="ok", service=SOURCE_SYSTEM)

    @app.get("/ready", response_model=ReadyResponse)
    async def ready():
        ok = db.db_ready()
        checks = {"database": ok}
        return JSONResponse(
            status_code=200 if ok else 503,
            content=ReadyResponse(ready=ok, service=SOURCE_SYSTEM, checks=checks).model_dump(),
        )

    def _envelope_kwargs(request: Request, as_of_date: str) -> dict:
        return {
            "source_system": SOURCE_SYSTEM,
            "as_of_date": as_of_date,
            "data_quality": DataQuality.COMPLETE,
            "correlation_id": getattr(request.state, "correlation_id", new_correlation_id()),
        }

    def _validate_date(as_of_date: str | None) -> None:
        if as_of_date is not None and not _ISO_DATE_RE.match(as_of_date):
            raise ValidationError(
                "as_of_date must be an ISO date (YYYY-MM-DD).", details={"as_of_date": as_of_date}
            )

    @app.get("/api/v1/nse", response_model=NseResponse)
    async def get_nse(
        request: Request,
        counterparty_id: str = Query(..., description="Canonical counterparty_id"),
        as_of_date: str | None = Query(None, description="ISO date; defaults to latest available"),
    ):
        _validate_date(as_of_date)
        conn = db.connect()
        try:
            if not db.counterparty_exists(conn, counterparty_id):
                raise NotFoundError(
                    f"Unknown counterparty_id '{counterparty_id}'.",
                    details={"counterparty_id": counterparty_id},
                )
            resolved_date = db.effective_date_for(conn, counterparty_id, as_of_date)
            row = db.get_exposure(conn, counterparty_id, resolved_date) if resolved_date else None
            if row is None:
                raise NotFoundError(
                    f"No NSE record for '{counterparty_id}' as of '{resolved_date}'.",
                    details={"counterparty_id": counterparty_id, "as_of_date": resolved_date},
                )
            return NseResponse(
                counterparty_id=row["counterparty_id"],
                display_name=row["display_name"],
                nse_usd=row["nse_usd"],
                limit_usd=row["limit_usd"],
                utilization_pct=row["utilization_pct"],
                collateral_usd=row["collateral_usd"],
                pfe_usd=row["pfe_usd"],
                mtm_usd=row["mtm_usd"],
                currency=row["currency"],
                nse_native=row["nse_native"],
                limit_native=row["limit_native"],
                collateral_native=row["collateral_native"],
                fx_rate_used=row["fx_rate_used"],
                fx_as_of=row["fx_as_of"],
                **_envelope_kwargs(request, row["as_of_date"]),
            )
        finally:
            conn.close()

    @app.get("/api/v1/exposure/intraday", response_model=IntradayResponse)
    async def get_intraday(
        request: Request,
        counterparty_id: str = Query(..., description="Canonical counterparty_id"),
        as_of_date: str | None = Query(None, description="ISO date; defaults to latest intraday-covered day"),
    ):
        _validate_date(as_of_date)
        conn = db.connect()
        try:
            if not db.counterparty_exists(conn, counterparty_id):
                raise NotFoundError(
                    f"Unknown counterparty_id '{counterparty_id}'.",
                    details={"counterparty_id": counterparty_id},
                )
            resolved_date = db.effective_intraday_date(conn, counterparty_id, as_of_date)
            rows = db.get_intraday(conn, counterparty_id, resolved_date) if resolved_date else []
            if not rows:
                raise NotFoundError(
                    f"No intraday snapshots for '{counterparty_id}' as of '{resolved_date}'.",
                    details={"counterparty_id": counterparty_id, "as_of_date": resolved_date},
                )
            eod = db.get_exposure(conn, counterparty_id, resolved_date)
            return IntradayResponse(
                counterparty_id=counterparty_id,
                display_name=eod["display_name"],
                snapshots=[
                    IntradaySnapshot(
                        timestamp=r["timestamp"], nse_usd=r["nse_usd"],
                        utilization_pct=r["utilization_pct"], nse_native=r["nse_native"],
                    )
                    for r in rows
                ],
                eod_nse_usd=eod["nse_usd"],
                currency=eod["currency"],
                fx_rate_used=eod["fx_rate_used"],
                fx_as_of=eod["fx_as_of"],
                **_envelope_kwargs(request, resolved_date),
            )
        finally:
            conn.close()

    @app.get("/api/v1/exposure/products", response_model=ExposureProductsResponse)
    async def get_exposure_products(
        request: Request,
        counterparty_id: str = Query(...),
        as_of_date: str | None = Query(None),
    ):
        _validate_date(as_of_date)
        conn = db.connect()
        try:
            if not db.counterparty_exists(conn, counterparty_id):
                raise NotFoundError(
                    f"Unknown counterparty_id '{counterparty_id}'.",
                    details={"counterparty_id": counterparty_id},
                )
            resolved_date = db.effective_date_for(conn, counterparty_id, as_of_date)
            rows = db.get_products(conn, counterparty_id, resolved_date) if resolved_date else []
            if not rows:
                raise NotFoundError(
                    f"No product exposure for '{counterparty_id}' as of '{resolved_date}'.",
                    details={"counterparty_id": counterparty_id, "as_of_date": resolved_date},
                )
            exp = rows and db.get_exposure(conn, counterparty_id, resolved_date)
            return ExposureProductsResponse(
                counterparty_id=counterparty_id,
                display_name=exp["display_name"],
                products=[
                    ProductExposure(
                        product_id=r["product_id"],
                        product_name=r["product_name"],
                        exposure_usd=r["exposure_usd"],
                        exposure_native=r["exposure_native"],
                    )
                    for r in rows
                ],
                currency=exp["currency"],
                fx_rate_used=exp["fx_rate_used"],
                fx_as_of=exp["fx_as_of"],
                **_envelope_kwargs(request, resolved_date),
            )
        finally:
            conn.close()

    @app.get("/api/v1/utilization", response_model=UtilizationOverviewResponse)
    async def utilization_overview(
        request: Request,
        as_of_date: str | None = Query(None, description="ISO date; defaults to latest available"),
        limit: int = Query(500, ge=1, le=1000),
        offset: int = Query(0, ge=0),
    ):
        # Returns the COMPLETE counterparty set (high default limit); ranking/aggregation is done
        # by the LLM over the full grounded data, never truncated here.
        _validate_date(as_of_date)
        conn = db.connect()
        try:
            resolved_date = db.effective_overall_date(conn, as_of_date)
            rows, total = (
                db.utilization_overview(conn, resolved_date, limit, offset)
                if resolved_date
                else ([], 0)
            )
            if not rows:
                raise NotFoundError(
                    f"No utilization data as of '{resolved_date}'.",
                    details={"as_of_date": resolved_date},
                )
            return UtilizationOverviewResponse(
                items=[
                    UtilizationRow(
                        counterparty_id=r["counterparty_id"],
                        display_name=r["display_name"],
                        entity_type=r["entity_type"],
                        nse_usd=r["nse_usd"],
                        limit_usd=r["limit_usd"],
                        utilization_pct=r["utilization_pct"],
                        collateral_usd=r["collateral_usd"],
                        currency=r["currency"],
                        nse_native=r["nse_native"],
                        fx_rate_used=r["fx_rate_used"],
                        fx_as_of=r["fx_as_of"],
                    )
                    for r in rows
                ],
                total=total,
                limit=limit,
                offset=offset,
                **_envelope_kwargs(request, resolved_date),
            )
        finally:
            conn.close()

    @app.get("/api/v1/counterparties", response_model=CounterpartiesResponse)
    async def counterparties(
        request: Request,
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ):
        conn = db.connect()
        try:
            rows, total = db.list_counterparties(conn, limit, offset)
            # as_of_date on a list response reflects the dataset anchor (latest overall).
            anchor = conn.execute("SELECT MAX(as_of_date) AS d FROM exposures").fetchone()["d"]
            return CounterpartiesResponse(
                items=[CounterpartyRef(counterparty_id=r["counterparty_id"], display_name=r["display_name"]) for r in rows],
                total=total,
                limit=limit,
                offset=offset,
                **_envelope_kwargs(request, anchor or "1970-01-01"),
            )
        finally:
            conn.close()

    return app


app = create_app()
