"""Deterministic single-command database rebuild from cached raw JSON."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from f1pi.config import (
    DEFAULT_DB_PATH,
    IN_PROGRESS_SEASONS,
    RAW_JOLPICA_DIR,
    WIN_POINTS_BY_SEASON,
    get_era_for_season,
)
from f1pi.db.schema import init_schema
from f1pi.ingest.engine_suppliers import get_engine_supplier
from f1pi.ingest.status import classify_status, parse_time_ms


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _upsert_driver(conn: sqlite3.Connection, drv: dict[str, Any]) -> str:
    driver_id = drv["driverId"]
    perm_num = int(drv["permanentNumber"]) if drv.get("permanentNumber") else None
    conn.execute(
        """
        INSERT INTO drivers (driver_id, code, permanent_number, given_name, family_name, date_of_birth, nationality, url)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(driver_id) DO UPDATE SET
            code = COALESCE(excluded.code, drivers.code),
            permanent_number = COALESCE(excluded.permanent_number, drivers.permanent_number),
            url = COALESCE(excluded.url, drivers.url)
        """,
        (
            driver_id,
            drv.get("code"),
            perm_num,
            drv["givenName"],
            drv["familyName"],
            drv.get("dateOfBirth"),
            drv.get("nationality"),
            drv.get("url"),
        ),
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO driver_source_map (source, source_driver_id, driver_id)
        VALUES ('jolpica', ?, ?)
        """,
        (driver_id, driver_id),
    )
    return driver_id


def _upsert_constructor(
    conn: sqlite3.Connection, season: int, con: dict[str, Any]
) -> str:
    cid = con["constructorId"]
    conn.execute(
        """
        INSERT INTO constructors (constructor_id, name, nationality, url)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(constructor_id) DO UPDATE SET
            name = excluded.name,
            nationality = COALESCE(excluded.nationality, constructors.nationality),
            url = COALESCE(excluded.url, constructors.url)
        """,
        (cid, con["name"], con.get("nationality"), con.get("url")),
    )
    supplier = get_engine_supplier(season, cid)
    conn.execute(
        """
        INSERT INTO engine_supplier (season, constructor_id, supplier_name)
        VALUES (?, ?, ?)
        ON CONFLICT(season, constructor_id) DO UPDATE SET
            supplier_name = excluded.supplier_name
        """,
        (season, cid, supplier),
    )
    return cid


def _ingest_season(conn: sqlite3.Connection, season_dir: Path) -> None:
    sched = _load_json(season_dir / "schedule.json")
    season = int(sched["season"])
    era = get_era_for_season(season)
    win_pts = WIN_POINTS_BY_SEASON.get(season, 25.0)
    is_in_progress = 1 if season in IN_PROGRESS_SEASONS else 0

    conn.execute(
        """
        INSERT INTO seasons (season, era, is_in_progress, win_points)
        VALUES (?, ?, ?, ?)
        """,
        (season, era, is_in_progress, win_pts),
    )

    sprint_file = season_dir / "sprint.json"
    sprint_rounds: set[int] = set()
    sprint_races = []
    if sprint_file.exists():
        sprint_races = _load_json(sprint_file).get("races", [])
        sprint_rounds = {int(r["round"]) for r in sprint_races if r.get("SprintResults")}

    # Circuits & Races
    for race in sched.get("races", []):
        rnd = int(race["round"])
        race_id = f"{season}_{rnd:02d}"
        circ = race["Circuit"]
        loc = circ.get("Location", {})
        conn.execute(
            """
            INSERT OR IGNORE INTO circuits (circuit_id, name, locality, country, lat, long)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                circ["circuitId"],
                circ["circuitName"],
                loc.get("locality"),
                loc.get("country"),
                float(loc["lat"]) if loc.get("lat") else None,
                float(loc["long"]) if loc.get("long") else None,
            ),
        )
        is_sprint = 1 if (rnd in sprint_rounds or "Sprint" in race) else 0
        conn.execute(
            """
            INSERT INTO races (race_id, season, round, race_name, circuit_id, race_date, race_time, is_sprint_weekend)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                race_id,
                season,
                rnd,
                race["raceName"],
                circ["circuitId"],
                race["date"],
                race.get("time"),
                is_sprint,
            ),
        )

    # Grand Prix Results
    results_file = season_dir / "results.json"
    if results_file.exists():
        for race in _load_json(results_file).get("races", []):
            race_id = f"{season}_{int(race['round']):02d}"
            for row in race.get("Results", []):
                did = _upsert_driver(conn, row["Driver"])
                cid = _upsert_constructor(conn, season, row["Constructor"])
                status_text = row.get("status", "")
                pos_text = row.get("positionText", "")
                cls = classify_status(status_text, pos_text)
                pts = float(row.get("points", 0.0))
                norm_pts = pts / win_pts if win_pts > 0 else 0.0
                pos = int(row["position"]) if str(row.get("position", "")).isdigit() else None
                grid = int(row["grid"]) if row.get("grid") is not None else None
                car_num = int(row["number"]) if row.get("number") else None
                time_ms = (
                    int(row["Time"]["millis"])
                    if row.get("Time") and row["Time"].get("millis")
                    else None
                )
                fl = row.get("FastestLap") or {}
                fl_rank = int(fl["rank"]) if fl.get("rank") else None
                fl_ms = parse_time_ms((fl.get("Time") or {}).get("time"))

                conn.execute(
                    """
                    INSERT INTO results (
                        race_id, driver_id, constructor_id, car_number, grid,
                        position, position_text, points, normalised_points, laps,
                        status, dnf_category, cause_uncertain, missing_reason,
                        time_millis, fastest_lap_rank, fastest_lap_time_ms
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        race_id,
                        did,
                        cid,
                        car_num,
                        grid,
                        pos,
                        pos_text,
                        pts,
                        norm_pts,
                        int(row.get("laps", 0)),
                        status_text,
                        cls.dnf_category,
                        1 if cls.cause_uncertain else 0,
                        cls.missing_reason,
                        time_ms,
                        fl_rank,
                        fl_ms,
                    ),
                )

    # Qualifying
    qual_file = season_dir / "qualifying.json"
    if qual_file.exists():
        for race in _load_json(qual_file).get("races", []):
            race_id = f"{season}_{int(race['round']):02d}"
            for row in race.get("QualifyingResults", []):
                did = _upsert_driver(conn, row["Driver"])
                cid = _upsert_constructor(conn, season, row["Constructor"])
                q1_ms = parse_time_ms(row.get("Q1"))
                q2_ms = parse_time_ms(row.get("Q2"))
                q3_ms = parse_time_ms(row.get("Q3"))
                times = [t for t in (q1_ms, q2_ms, q3_ms) if t is not None]
                best_ms = min(times) if times else None
                if q3_ms is not None:
                    session_reached = "Q3"
                elif q2_ms is not None:
                    session_reached = "Q2"
                elif q1_ms is not None:
                    session_reached = "Q1"
                else:
                    session_reached = None
                missing_reason = "No qualifying time recorded" if best_ms is None else None
                pos = int(row["position"]) if row.get("position") else None

                conn.execute(
                    """
                    INSERT INTO qualifying (
                        race_id, driver_id, constructor_id, position,
                        q1_ms, q2_ms, q3_ms, best_ms, session_reached, missing_reason
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        race_id,
                        did,
                        cid,
                        pos,
                        q1_ms,
                        q2_ms,
                        q3_ms,
                        best_ms,
                        session_reached,
                        missing_reason,
                    ),
                )

    # Sprint results (for verification reconciliation only)
    for race in sprint_races:
        race_id = f"{season}_{int(race['round']):02d}"
        for row in race.get("SprintResults", []):
            did = _upsert_driver(conn, row["Driver"])
            cid = _upsert_constructor(conn, season, row["Constructor"])
            pos = int(row["position"]) if str(row.get("position", "")).isdigit() else None
            conn.execute(
                """
                INSERT INTO sprint_results (race_id, driver_id, constructor_id, position, points, status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (race_id, did, cid, pos, float(row.get("points", 0.0)), row.get("status", "")),
            )

    # Official Standings (for verification tests)
    stand_file = season_dir / "driver_standings.json"
    if stand_file.exists():
        for row in _load_json(stand_file).get("standings", []):
            did = _upsert_driver(conn, row["Driver"])
            pos = int(row["position"]) if str(row.get("position", "")).isdigit() else None
            conn.execute(
                """
                INSERT INTO official_standings (season, driver_id, position, points, wins)
                VALUES (?, ?, ?, ?, ?)
                """,
                (season, did, pos, float(row["points"]), int(row["wins"])),
            )

    # Pit stops (if cached)
    pit_dir = season_dir / "pitstops"
    if pit_dir.exists():
        for pit_file in sorted(pit_dir.glob("round_*.json")):
            pit_data = _load_json(pit_file)
            race_id = f"{season}_{int(pit_data['round']):02d}"
            for stop in pit_data.get("pitstops", []):
                dur_ms = parse_time_ms(stop.get("duration"))
                conn.execute(
                    """
                    INSERT OR IGNORE INTO pit_stops (race_id, driver_id, stop_number, lap, time_of_day, duration_ms)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        race_id,
                        stop["driverId"],
                        int(stop["stop"]),
                        int(stop["lap"]),
                        stop.get("time"),
                        dur_ms,
                    ),
                )


def rebuild_database(
    raw_root: Path = RAW_JOLPICA_DIR,
    db_path: Path = DEFAULT_DB_PATH,
) -> list[int]:
    """Rebuild the SQLite database deterministically from cached raw JSON files."""
    if not raw_root.exists():
        raise FileNotFoundError(f"Raw data directory does not exist: {raw_root}")

    season_dirs = sorted(
        [d for d in raw_root.iterdir() if d.is_dir() and d.name.isdigit() and (d / "schedule.json").exists()],
        key=lambda d: int(d.name),
    )
    if not season_dirs:
        raise FileNotFoundError(f"No cached season directories found in {raw_root}")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.with_suffix(".sqlite.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    conn = sqlite3.connect(tmp_path)
    try:
        init_schema(conn)
        ingested_seasons: list[int] = []
        for sdir in season_dirs:
            _ingest_season(conn, sdir)
            ingested_seasons.append(int(sdir.name))
        conn.commit()
    finally:
        conn.close()

    if db_path.exists():
        db_path.unlink()
    tmp_path.replace(db_path)
    return ingested_seasons
