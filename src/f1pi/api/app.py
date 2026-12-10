"""Production FastAPI application for F1 Performance Intelligence."""

from __future__ import annotations

import sqlite3
from dataclasses import asdict
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from f1pi.api.deps import get_db
from f1pi.api.services import (
    get_constructors_payload,
    get_driver_detail_payload,
    get_h2h_payload,
    get_home_payload,
    get_pit_tyres_payload,
    get_race_analysis_payload,
    get_race_telemetry_payload,
    get_standings_payload,
    get_teammates_payload,
)
from f1pi.config import DEFAULT_DB_PATH, END_YEAR, ERAS, PROJECT_ROOT, START_YEAR, EraMismatchError
from f1pi.metrics.explorer import get_cross_team_results_ranking, list_circuits, list_races, list_seasons
from f1pi.metrics.season_comparison import compare_seasons_report

FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"


def create_app() -> FastAPI:
    app = FastAPI(
        title="F1 Performance Intelligence API",
        version="1.0.0",
        description="Reproducible descriptive Formula 1 analytics engine (2022-2026).",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.exception_handler(EraMismatchError)
    async def era_mismatch_handler(_request, exc: EraMismatchError):
        return JSONResponse(
            status_code=400,
            content={"error": "era_mismatch", "detail": str(exc)},
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(_request, exc: ValueError):
        return JSONResponse(
            status_code=404,
            content={"error": "not_found", "detail": str(exc)},
        )

    @app.get("/api/health")
    def health(conn: sqlite3.Connection = Depends(get_db)):
        seasons = [r.season for r in list_seasons(conn)]
        return {
            "status": "ok",
            "db_exists": DEFAULT_DB_PATH.exists(),
            "seasons": seasons,
            "coverage": f"{START_YEAR}-{END_YEAR}",
            "eras": ERAS,
        }

    @app.get("/api/home")
    def api_home(
        season: int = Query(2026, ge=START_YEAR, le=END_YEAR),
        conn: sqlite3.Connection = Depends(get_db),
    ):
        return get_home_payload(conn, season)

    @app.get("/api/seasons")
    def api_seasons(conn: sqlite3.Connection = Depends(get_db)):
        return {
            "seasons": [asdict(s) for s in list_seasons(conn)],
            "eras": ERAS,
            "circuits": list_circuits(conn),
        }

    @app.get("/api/races")
    def api_races(
        season: int = Query(2026, ge=START_YEAR, le=END_YEAR),
        conn: sqlite3.Connection = Depends(get_db),
    ):
        return {
            "season": season,
            "races": [asdict(r) for r in list_races(conn, season)],
        }

    @app.get("/api/races/{race_id}")
    def api_race_detail(race_id: str, conn: sqlite3.Connection = Depends(get_db)):
        return get_race_analysis_payload(conn, race_id)

    @app.get("/api/races/{race_id}/telemetry")
    def api_race_telemetry(
        race_id: str,
        drivers: str | None = Query(None, description="Comma-separated driver_ids (max 3)."),
        lap: int | None = Query(None, ge=1, description="Optional lap number (defaults to fastest lap per driver)."),
        conn: sqlite3.Connection = Depends(get_db),
    ):
        driver_list = [d.strip() for d in drivers.split(",") if d.strip()] if drivers else None
        return get_race_telemetry_payload(conn, race_id, driver_ids=driver_list, lap=lap)

    @app.get("/api/standings")
    def api_standings(
        season: int = Query(2026, ge=START_YEAR, le=END_YEAR),
        conn: sqlite3.Connection = Depends(get_db),
    ):
        return get_standings_payload(conn, season)

    @app.get("/api/drivers")
    def api_drivers(
        season: int = Query(2026, ge=START_YEAR, le=END_YEAR),
        conn: sqlite3.Connection = Depends(get_db),
    ):
        standings = get_standings_payload(conn, season)
        results = get_cross_team_results_ranking(conn, season)
        return {
            "season": season,
            "era": standings["era"],
            "title": results["title"],
            "limit": results["limit"],
            "drivers": standings["drivers"],
        }

    @app.get("/api/drivers/{season}/{driver_id}")
    def api_driver_detail(
        season: int,
        driver_id: str,
        conn: sqlite3.Connection = Depends(get_db),
    ):
        return get_driver_detail_payload(conn, season, driver_id)

    @app.get("/api/teammates")
    def api_teammates(
        season: int = Query(2026, ge=START_YEAR, le=END_YEAR),
        conn: sqlite3.Connection = Depends(get_db),
    ):
        return get_teammates_payload(conn, season)

    @app.get("/api/constructors")
    def api_constructors(
        season: int = Query(2026, ge=START_YEAR, le=END_YEAR),
        include_flagged: bool = Query(True),
        conn: sqlite3.Connection = Depends(get_db),
    ):
        return get_constructors_payload(conn, season, include_flagged=include_flagged)

    @app.get("/api/h2h")
    def api_h2h(
        season: int = Query(2026, ge=START_YEAR, le=END_YEAR),
        driver_a: str | None = Query(None),
        driver_b: str | None = Query(None),
        conn: sqlite3.Connection = Depends(get_db),
    ):
        return get_h2h_payload(conn, season, driver_a=driver_a, driver_b=driver_b)

    @app.get("/api/pit-tyres")
    def api_pit_tyres(
        season: int = Query(2024, ge=START_YEAR, le=END_YEAR),
        conn: sqlite3.Connection = Depends(get_db),
    ):
        return get_pit_tyres_payload(conn, season)

    @app.get("/api/season-comparison")
    def api_season_comparison(
        seasons: str = Query("2022,2023,2024,2025"),
        drivers: str | None = Query(None),
        conn: sqlite3.Connection = Depends(get_db),
    ):
        try:
            season_nums = [int(s.strip()) for s in seasons.split(",") if s.strip()]
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid seasons query parameter") from exc
        driver_ids = [d.strip() for d in drivers.split(",") if d.strip()] if drivers else None
        return compare_seasons_report(conn, season_nums, driver_ids=driver_ids)

    # Serve built Vite SPA when present
    if FRONTEND_DIST_DIR.exists():
        assets_dir = FRONTEND_DIST_DIR / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API route not found")
            candidate = FRONTEND_DIST_DIR / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST_DIR / "index.html")

    return app


app = create_app()
