"""LimMon FastAPI app: read-only limit hierarchy + breaches over SQLite."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from chennai_platform.contracts import (
    BreachesResponse,
    BreachRecord,
    LimitAuditRecord,
    LimitAuditResponse,
    LimitRecord,
    LimitStatusResponse,
)
from chennai_platform.shared.errors import NotFoundError, ValidationError
from chennai_platform.shared.service import IsoDate, envelope_kwargs, install_common, require_anchor
from fastapi import APIRouter, Depends, FastAPI, Query, Request

from . import db
from .settings import SOURCE_SYSTEM

_SEVERITIES = {"WARNING", "BREACH", "CRITICAL"}


def _limit_record(r) -> LimitRecord:
    return LimitRecord(
        limit_id=r["limit_id"], level=r["level"], parent_id=r["parent_id"],
        counterparty_id=r["counterparty_id"], legal_entity_id=r["legal_entity_id"],
        product_id=r["product_id"], label=r["label"], limit_usd=r["limit_usd"],
        utilized_usd=r["utilized_usd"], utilization_pct=r["utilization_pct"],
        limit_type=r["limit_type"], breach_status=r["breach_status"],
        expiry_date=r["expiry_date"], approving_authority=r["approving_authority"],
        status=r["status"], currency=r["currency"], limit_native=r["limit_native"],
        utilized_native=r["utilized_native"], fx_rate_used=r["fx_rate_used"], fx_as_of=r["fx_as_of"],
    )


router = APIRouter()
Conn = Annotated[sqlite3.Connection, Depends(db.get_conn)]


def create_app() -> FastAPI:
    app = FastAPI(title="LimMon Simulator", version="0.1.0")
    install_common(app, SOURCE_SYSTEM, ready_checks={"database": db.db_ready}, fault_injection=True)
    app.include_router(router)
    return app


@router.get("/api/v1/limits", response_model=LimitStatusResponse)
async def limits(request: Request, conn: Conn, counterparty_id: str = Query(...), as_of_date: IsoDate = None):
    if not db.counterparty_exists(conn, counterparty_id):
        raise NotFoundError(f"Unknown counterparty_id '{counterparty_id}'.",
                            details={"counterparty_id": counterparty_id})
    resolved = db.effective_date(conn, as_of_date)
    rows = db.limits_for(conn, counterparty_id, resolved) if resolved else []
    if not rows:
        raise NotFoundError(f"No limits for '{counterparty_id}' as of '{resolved}'.",
                            details={"counterparty_id": counterparty_id, "as_of_date": resolved})
    # All limits for one counterparty share its booking currency (from the entity row).
    return LimitStatusResponse(
        counterparty_id=counterparty_id, display_name=rows[0]["display_name"],
        items=[_limit_record(r) for r in rows],
        currency=rows[0]["currency"], fx_rate_used=rows[0]["fx_rate_used"],
        fx_as_of=rows[0]["fx_as_of"],
        **envelope_kwargs(request, SOURCE_SYSTEM, resolved),
    )


@router.get("/api/v1/limit-audit", response_model=LimitAuditResponse)
async def limit_audit(
    request: Request, conn: Conn,
    counterparty_id: str = Query(...),
    limit_id: str | None = Query(None),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    if not db.counterparty_exists(conn, counterparty_id):
        raise NotFoundError(f"Unknown counterparty_id '{counterparty_id}'.",
                            details={"counterparty_id": counterparty_id})
    anchor = require_anchor(db.anchor_date(conn), SOURCE_SYSTEM)
    rows, total = db.audit_history(conn, counterparty_id, limit_id, limit, offset)
    return LimitAuditResponse(
        counterparty_id=counterparty_id,
        items=[LimitAuditRecord(
            change_id=r["change_id"], limit_id=r["limit_id"],
            counterparty_id=r["counterparty_id"], changed_at=r["changed_at"],
            changed_by=r["changed_by"], field=r["field"],
            prior_value=r["prior_value"], new_value=r["new_value"], reason=r["reason"],
        ) for r in rows],
        total=total, limit=limit, offset=offset,
        **envelope_kwargs(request, SOURCE_SYSTEM, anchor),
    )


@router.get("/api/v1/breaches", response_model=BreachesResponse)
async def breaches(
    request: Request, conn: Conn,
    as_of_date: IsoDate = None,
    severity: str | None = Query(None),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    if severity is not None and severity.upper() not in _SEVERITIES:
        raise ValidationError("severity must be WARNING | BREACH | CRITICAL.",
                              details={"severity": severity})
    resolved = require_anchor(db.effective_date(conn, as_of_date), SOURCE_SYSTEM)
    rows, total = db.breaches(conn, resolved, severity, limit, offset)
    return BreachesResponse(
        items=[BreachRecord(**_limit_record(r).model_dump(), display_name=r["display_name"],
                            over_limit_usd=round(r["utilized_usd"] - r["limit_usd"], 2))
               for r in rows],
        total=total, limit=limit, offset=offset,
        **envelope_kwargs(request, SOURCE_SYSTEM, resolved),
    )


app = create_app()
