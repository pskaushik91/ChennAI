"""MadRisk Credit FastAPI app: read-only NSE/exposure/counterparties over SQLite."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from chennai_platform.contracts import (
    CounterpartiesResponse,
    CounterpartyRef,
    ExposureProductsResponse,
    IntradayResponse,
    IntradaySnapshot,
    NseResponse,
    ProductExposure,
    UtilizationOverviewResponse,
    UtilizationRow,
)
from chennai_platform.shared.errors import NotFoundError
from chennai_platform.shared.service import IsoDate, envelope_kwargs, install_common, require_anchor
from fastapi import APIRouter, Depends, FastAPI, Query, Request

from . import db
from .settings import SOURCE_SYSTEM

router = APIRouter()
Conn = Annotated[sqlite3.Connection, Depends(db.get_conn)]


def create_app() -> FastAPI:
    app = FastAPI(title="MadRisk Credit Simulator", version="0.1.0")
    install_common(app, SOURCE_SYSTEM, ready_checks={"database": db.db_ready}, fault_injection=True)
    app.include_router(router)
    return app


@router.get("/api/v1/nse", response_model=NseResponse)
async def get_nse(
    request: Request,
    conn: Conn,
    counterparty_id: str = Query(..., description="Canonical counterparty_id"),
    as_of_date: IsoDate = None,
):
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
        **envelope_kwargs(request, SOURCE_SYSTEM, row["as_of_date"]),
    )


@router.get("/api/v1/exposure/intraday", response_model=IntradayResponse)
async def get_intraday(
    request: Request,
    conn: Conn,
    counterparty_id: str = Query(..., description="Canonical counterparty_id"),
    as_of_date: IsoDate = None,
):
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
        **envelope_kwargs(request, SOURCE_SYSTEM, resolved_date),
    )


@router.get("/api/v1/exposure/products", response_model=ExposureProductsResponse)
async def get_exposure_products(
    request: Request,
    conn: Conn,
    counterparty_id: str = Query(...),
    as_of_date: IsoDate = None,
):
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
        **envelope_kwargs(request, SOURCE_SYSTEM, resolved_date),
    )


@router.get("/api/v1/utilization", response_model=UtilizationOverviewResponse)
async def utilization_overview(
    request: Request,
    conn: Conn,
    as_of_date: IsoDate = None,
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    # Returns the COMPLETE counterparty set (high default limit); ranking/aggregation is done
    # by the LLM over the full grounded data, never truncated here.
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
        **envelope_kwargs(request, SOURCE_SYSTEM, resolved_date),
    )


@router.get("/api/v1/counterparties", response_model=CounterpartiesResponse)
async def counterparties(
    request: Request,
    conn: Conn,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    rows, total = db.list_counterparties(conn, limit, offset)
    # as_of_date on a list response reflects the dataset anchor (latest overall).
    anchor = require_anchor(db.latest_overall_date(conn), SOURCE_SYSTEM)
    return CounterpartiesResponse(
        items=[CounterpartyRef(counterparty_id=r["counterparty_id"], display_name=r["display_name"]) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
        **envelope_kwargs(request, SOURCE_SYSTEM, anchor),
    )


app = create_app()
