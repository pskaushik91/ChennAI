"""Stress Analyzer FastAPI app: read-only scenario catalogue + stressed results."""

from __future__ import annotations

import json
import re

from fastapi import FastAPI, Query, Request

from chennai_platform.contracts import (
    ScenarioDetailResponse,
    ScenarioParameters,
    ScenarioRef,
    ScenariosResponse,
    StressResult,
    StressResultsResponse,
)
from chennai_platform.shared.errors import NotFoundError, ValidationError
from chennai_platform.shared.service import envelope_kwargs, install_common

from . import db
from .settings import SOURCE_SYSTEM

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def create_app() -> FastAPI:
    app = FastAPI(title="Stress Analyzer Simulator", version="0.1.0")
    install_common(app, SOURCE_SYSTEM, db.db_ready)

    def _anchor(conn) -> str:
        row = conn.execute("SELECT MAX(as_of_date) AS d FROM stress_results").fetchone()
        return row["d"] if row and row["d"] else "1970-01-01"

    @app.get("/api/v1/scenarios", response_model=ScenariosResponse)
    async def scenarios(request: Request, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
        conn = db.connect()
        try:
            rows, total = db.list_scenarios(conn, limit, offset)
            return ScenariosResponse(
                items=[ScenarioRef(scenario_id=r["scenario_id"], name=r["name"], kind=r["kind"],
                                   vintage=r["vintage"], assumptions=r["assumptions"]) for r in rows],
                total=total, limit=limit, offset=offset,
                **envelope_kwargs(request, SOURCE_SYSTEM, _anchor(conn)),
            )
        finally:
            conn.close()

    @app.get("/api/v1/scenarios/{scenario_id}", response_model=ScenarioDetailResponse)
    async def scenario_detail(request: Request, scenario_id: str):
        conn = db.connect()
        try:
            row = db.get_scenario(conn, scenario_id)
            if row is None:
                raise NotFoundError(f"Unknown scenario_id '{scenario_id}'.",
                                    details={"scenario_id": scenario_id})
            params = json.loads(row["parameters"] or "{}")
            return ScenarioDetailResponse(
                scenario_id=row["scenario_id"], name=row["name"], kind=row["kind"],
                vintage=row["vintage"], assumptions=row["assumptions"],
                parameters=ScenarioParameters(**params) if params else None,
                **envelope_kwargs(request, SOURCE_SYSTEM, _anchor(conn)),
            )
        finally:
            conn.close()

    @app.get("/api/v1/results", response_model=StressResultsResponse)
    async def results(
        request: Request,
        scenario_id: str = Query(...),
        counterparty_id: str | None = Query(None),
        as_of_date: str | None = Query(None),
    ):
        if as_of_date is not None and not _ISO_DATE_RE.match(as_of_date):
            raise ValidationError("as_of_date must be ISO (YYYY-MM-DD).", details={"as_of_date": as_of_date})
        conn = db.connect()
        try:
            scen = db.get_scenario(conn, scenario_id)
            if scen is None:
                raise NotFoundError(f"Unknown scenario_id '{scenario_id}'.",
                                    details={"scenario_id": scenario_id})
            resolved = db.effective_result_date(conn, scenario_id, as_of_date)
            rows = db.get_results(conn, scenario_id, resolved, counterparty_id) if resolved else []
            if not rows:
                raise NotFoundError(
                    f"No stressed results for '{scenario_id}'"
                    + (f" / '{counterparty_id}'" if counterparty_id else "") + f" as of '{resolved}'.",
                    details={"scenario_id": scenario_id, "counterparty_id": counterparty_id},
                )
            return StressResultsResponse(
                scenario_id=scen["scenario_id"], scenario_name=scen["name"], kind=scen["kind"],
                vintage=scen["vintage"], assumptions=scen["assumptions"],
                items=[StressResult(scope=r["scope"], entity_id=r["entity_id"], entity_name=r["entity_name"],
                                    base_nse_usd=r["base_nse_usd"], stressed_nse_usd=r["stressed_nse_usd"],
                                    uplift_pct=r["uplift_pct"], pnl_usd=r["pnl_usd"]) for r in rows],
                total=len(rows),
                **envelope_kwargs(request, SOURCE_SYSTEM, resolved),
            )
        finally:
            conn.close()

    return app


app = create_app()
