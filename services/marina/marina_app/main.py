"""Marina Data FastAPI app: HVAR, GSST, RWA (+ movement), capital ratios over SQLite."""

from __future__ import annotations

from fastapi import FastAPI, Query, Request

from chennai_platform.contracts import (
    BusinessLineRwaTotal,
    CapitalRatioRow,
    CapitalRatiosResponse,
    DeskRwaRecord,
    DeskRwaResponse,
    FxRate,
    FxRatesResponse,
    GsstRecord,
    GsstResponse,
    HvarRecord,
    HvarResponse,
    MarinaQueryResponse,
    MarinaQueryRow,
    RwaCategoryRecord,
    RwaMovement,
    RwaMovementDriver,
    RwaResponse,
)
from chennai_platform.shared.errors import NotFoundError, ValidationError
from chennai_platform.shared.service import envelope_kwargs, install_common

from . import db
from .settings import SOURCE_SYSTEM


def create_app() -> FastAPI:
    app = FastAPI(title="Marina Data Simulator", version="0.1.0")
    install_common(app, SOURCE_SYSTEM, db.db_ready)

    def _anchor(conn) -> str:
        return db.meta(conn, "anchor") or "1970-01-01"

    def _as_of(conn, period: str | None) -> str:
        """Envelope as-of for a period-scoped response: the date that period closes on (P42).

        Reporting the anchor here would claim a historical answer was current, which breaks
        provenance for any trend or comparison question.
        """
        return db.period_end_date(period) or _anchor(conn)

    @app.get("/api/v1/hvar", response_model=HvarResponse)
    async def hvar(request: Request, period: str | None = Query(None)):
        conn = db.connect()
        try:
            resolved = db.resolve_period(conn, period)
            rows = db.hvar_rows(conn, resolved) if resolved else []
            if not rows:
                raise NotFoundError(f"No HVAR data for period '{resolved}'.", details={"period": resolved})
            return HvarResponse(
                period=resolved,
                items=[HvarRecord(portfolio_id=r["portfolio_id"], portfolio_name=r["portfolio_name"],
                                  confidence=r["confidence"], horizon=r["horizon"], hvar_usd=r["hvar_usd"],
                                  prior_period=r["prior_period"], prior_hvar_usd=r["prior_hvar_usd"],
                                  change_pct=r["change_pct"], period=r["period"]) for r in rows],
                # HVAR carries the seeded STALE quality signal (F3 alignment).
                **envelope_kwargs(request, SOURCE_SYSTEM, _as_of(conn, resolved), data_quality="STALE"),
            )
        finally:
            conn.close()

    @app.get("/api/v1/gsst", response_model=GsstResponse)
    async def gsst(request: Request, period: str | None = Query(None), scenario_id: str | None = Query(None)):
        conn = db.connect()
        try:
            resolved = db.resolve_period(conn, period)
            rows = db.gsst_rows(conn, resolved, scenario_id) if resolved else []
            if not rows:
                raise NotFoundError(f"No GSST data for period '{resolved}'.",
                                    details={"period": resolved, "scenario_id": scenario_id})
            return GsstResponse(
                period=resolved,
                items=[GsstRecord(scenario_id=r["scenario_id"], scenario_name=r["scenario_name"],
                                  portfolio_id=r["portfolio_id"], portfolio_name=r["portfolio_name"],
                                  stressed_pnl_usd=r["stressed_pnl_usd"], historical_peak_usd=r["historical_peak_usd"],
                                  historical_peak_label=r["historical_peak_label"], period=r["period"]) for r in rows],
                **envelope_kwargs(request, SOURCE_SYSTEM, _as_of(conn, resolved)),
            )
        finally:
            conn.close()

    @app.get("/api/v1/rwa", response_model=RwaResponse)
    async def rwa(request: Request, period: str | None = Query(None)):
        conn = db.connect()
        try:
            resolved = db.resolve_period(conn, period)
            cats = db.rwa_categories(conn, resolved) if resolved else []
            if not cats:
                raise NotFoundError(f"No RWA data for period '{resolved}'.", details={"period": resolved})
            cap = db.capital_rows(conn, resolved)
            total = cap[0]["total_rwa_usd"] if cap else round(sum(c["rwa_usd"] for c in cats), 2)
            mv_row = db.movement_to(conn, resolved)
            movement = None
            if mv_row is not None:
                drivers = db.load_drivers(mv_row)
                movement = RwaMovement(
                    from_period=mv_row["from_period"], to_period=mv_row["to_period"],
                    opening_rwa_usd=mv_row["opening_rwa_usd"], closing_rwa_usd=mv_row["closing_rwa_usd"],
                    delta_usd=mv_row["delta_usd"],
                    drivers=[RwaMovementDriver(driver=d["driver"], amount_usd=d["amount_usd"],
                                               business_line_id=d.get("business_line_id")) for d in drivers],
                    largest_mover_business_line_id=mv_row["largest_mover_business_line_id"],
                )
            return RwaResponse(
                period=resolved, framework=db.meta(conn, "framework") or "Basel III",
                categories=[RwaCategoryRecord(category=c["category"], rwa_usd=c["rwa_usd"],
                                              approach=c["approach"], pct_of_total=c["pct_of_total"]) for c in cats],
                total_rwa_usd=total, movement=movement,
                **envelope_kwargs(request, SOURCE_SYSTEM, _as_of(conn, resolved)),
            )
        finally:
            conn.close()

    @app.get("/api/v1/rwa/desks", response_model=DeskRwaResponse)
    async def rwa_desks(request: Request, period: str | None = Query(None),
                        business_line_id: str | None = Query(None)):
        conn = db.connect()
        try:
            resolved = db.resolve_period(conn, period)
            rows = db.desk_rows(conn, resolved, business_line_id) if resolved else []
            if not rows:
                raise NotFoundError(f"No desk-level RWA for period '{resolved}'.",
                                    details={"period": resolved, "business_line_id": business_line_id})
            bl_totals: dict[str, dict] = {}
            for r in rows:
                t = bl_totals.setdefault(r["business_line_id"],
                                         {"name": r["business_line_name"], "rwa": 0.0})
                t["rwa"] = round(t["rwa"] + r["rwa_usd"], 2)
            return DeskRwaResponse(
                period=resolved,
                items=[DeskRwaRecord(period=r["period"], business_line_id=r["business_line_id"],
                                     business_line_name=r["business_line_name"], desk_id=r["desk_id"],
                                     desk_name=r["desk_name"], rwa_usd=r["rwa_usd"]) for r in rows],
                business_line_totals=[
                    BusinessLineRwaTotal(business_line_id=bl, business_line_name=t["name"], rwa_usd=t["rwa"])
                    for bl, t in sorted(bl_totals.items())
                ],
                total_rwa_usd=round(sum(r["rwa_usd"] for r in rows), 2),
                **envelope_kwargs(request, SOURCE_SYSTEM, _as_of(conn, resolved)),
            )
        finally:
            conn.close()

    @app.get("/api/v1/query", response_model=MarinaQueryResponse)
    async def query_surface(
        request: Request,
        metric: str = Query(..., description="rwa | hvar | gsst"),
        group_by: str = Query("", description="Comma-separated: period, business_line, desk, portfolio, scenario"),
        period: str | None = Query(None),
        business_line_id: str | None = Query(None),
        desk_id: str | None = Query(None),
        portfolio_id: str | None = Query(None),
        scenario_id: str | None = Query(None),
    ):
        groups = [g.strip() for g in group_by.split(",") if g.strip()]
        filters = {k: v for k, v in {
            "period": period, "business_line_id": business_line_id, "desk_id": desk_id,
            "portfolio_id": portfolio_id, "scenario_id": scenario_id,
        }.items() if v is not None}
        conn = db.connect()
        try:
            try:
                rows, group_cols = db.query_metric(conn, metric, groups, filters)
            except KeyError as exc:
                raise ValidationError(
                    f"Unknown metric or group/filter key: {exc}.",
                    details={"metric": metric, "group_by": groups, "filters": filters},
                )
            if not rows or (rows and rows[0]["value_usd"] is None):
                raise NotFoundError("No data matches the query.",
                                    details={"metric": metric, "filters": filters})
            out_rows = []
            for r in rows:
                keys = dict(zip(group_cols, [r[c] for c in group_cols])) if group_cols else {}
                out_rows.append(MarinaQueryRow(
                    period=keys.get("period"),
                    business_line_id=keys.get("business_line_id"),
                    desk_id=keys.get("desk_id"),
                    portfolio_id=keys.get("portfolio_id"),
                    scenario_id=keys.get("scenario_id"),
                    value_usd=round(r["value_usd"], 2),
                    row_count=r["row_count"],
                ))
            # A grouped query can span periods; the envelope reports the latest one present.
            latest = max((r.period for r in out_rows if r.period), default=None)
            return MarinaQueryResponse(
                metric=metric, group_by=groups, filters=filters, rows=out_rows, total=len(out_rows),
                **envelope_kwargs(request, SOURCE_SYSTEM,
                                  _as_of(conn, latest or filters.get("period"))),
            )
        finally:
            conn.close()

    @app.get("/api/v1/fx/rates", response_model=FxRatesResponse)
    async def fx_rates(
        request: Request,
        quote_currency: str | None = Query(None, description="ISO-style quote currency (EUR/GBP/JPY/SGD)"),
        as_of_date: str | None = Query(None, description="ISO date; latest mid-rate on or before it"),
    ):
        conn = db.connect()
        try:
            rows = db.fx_rates(conn, quote_currency, as_of_date)
            if not rows:
                raise NotFoundError(
                    "No FX rates match the query.",
                    details={"quote_currency": quote_currency, "as_of_date": as_of_date},
                )
            resolved = max(r["as_of_date"] for r in rows)
            return FxRatesResponse(
                items=[FxRate(**r) for r in rows], total=len(rows),
                **envelope_kwargs(request, SOURCE_SYSTEM, resolved),
            )
        finally:
            conn.close()

    @app.get("/api/v1/capital-ratios", response_model=CapitalRatiosResponse)
    async def capital_ratios(request: Request, period: str | None = Query(None)):
        conn = db.connect()
        try:
            rows = db.capital_rows(conn, period)
            if not rows:
                raise NotFoundError(f"No capital-ratio data for period '{period}'.", details={"period": period})
            return CapitalRatiosResponse(
                framework=db.meta(conn, "framework") or "Basel III",
                items=[CapitalRatioRow(period=r["period"], cet1_ratio_pct=r["cet1_ratio_pct"],
                                       tier1_ratio_pct=r["tier1_ratio_pct"],
                                       total_capital_ratio_pct=r["total_capital_ratio_pct"],
                                       regulatory_min_cet1_pct=r["regulatory_min_cet1_pct"],
                                       total_rwa_usd=r["total_rwa_usd"]) for r in rows],
                # Full series or one period: the envelope reports the latest period returned.
                **envelope_kwargs(request, SOURCE_SYSTEM,
                                  _as_of(conn, max(r["period"] for r in rows))),
            )
        finally:
            conn.close()

    return app


app = create_app()
