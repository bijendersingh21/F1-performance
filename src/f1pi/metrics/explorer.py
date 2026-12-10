"""Historical explorer: seasons, races, circuits, drivers, constructors, qualifying, pit stops, lap times."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from f1pi.config import START_YEAR, assert_single_era, get_era_for_season


@dataclass(frozen=True)
class SeasonOverviewRow:
    season: int
    era: str
    is_in_progress: bool
    races_count: int
    sprint_weekends_count: int
    drivers_count: int
    constructors_count: int


@dataclass(frozen=True)
class DriverResultsRankingRow:
    season: int
    era: str
    driver_id: str
    driver_name: str
    constructors: str
    starts: int
    wins: int
    poles: int
    podiums: int
    gp_points: float
    normalised_points: float
    best_finish: int | None


@dataclass(frozen=True)
class RaceSummaryRow:
    race_id: str
    season: int
    round: int
    race_name: str
    circuit_id: str
    circuit_name: str
    race_date: str
    weather_condition: str
    is_sprint_weekend: bool
    winner_name: str | None
    pole_sitter_name: str | None


def list_seasons(conn: sqlite3.Connection) -> list[SeasonOverviewRow]:
    """List all ingested seasons with coverage and counts."""
    rows = conn.execute(
        """
        SELECT
            s.season,
            s.era,
            s.is_in_progress,
            COUNT(DISTINCT ra.race_id) AS races_count,
            SUM(CASE WHEN ra.is_sprint_weekend = 1 THEN 1 ELSE 0 END) AS sprint_cnt,
            (SELECT COUNT(DISTINCT r.driver_id) FROM results r JOIN races r2 ON r2.race_id = r.race_id WHERE r2.season = s.season) AS drv_cnt,
            (SELECT COUNT(DISTINCT r.constructor_id) FROM results r JOIN races r2 ON r2.race_id = r.race_id WHERE r2.season = s.season) AS con_cnt
        FROM seasons s
        LEFT JOIN races ra ON ra.season = s.season
        GROUP BY s.season
        ORDER BY s.season ASC
        """
    ).fetchall()
    return [
        SeasonOverviewRow(
            season=r[0],
            era=r[1],
            is_in_progress=bool(r[2]),
            races_count=r[3],
            sprint_weekends_count=r[4] or 0,
            drivers_count=r[5] or 0,
            constructors_count=r[6] or 0,
        )
        for r in rows
    ]


def list_circuits(conn: sqlite3.Connection) -> list[dict[str, object]]:
    """List circuits with race count across the covered range."""
    rows = conn.execute(
        """
        SELECT c.circuit_id, c.name, c.locality, c.country, COUNT(ra.race_id) AS race_count
        FROM circuits c
        LEFT JOIN races ra ON ra.circuit_id = c.circuit_id
        GROUP BY c.circuit_id
        ORDER BY c.name ASC
        """
    ).fetchall()
    return [
        {"circuit_id": r[0], "name": r[1], "locality": r[2], "country": r[3], "races_hosted": r[4]}
        for r in rows
    ]


def list_races(conn: sqlite3.Connection, season: int) -> list[RaceSummaryRow]:
    """List races in one season with GP winner, pole sitter, and weather tag."""
    get_era_for_season(season)
    rows = conn.execute(
        """
        SELECT
            ra.race_id,
            ra.season,
            ra.round,
            ra.race_name,
            ra.circuit_id,
            c.name AS circuit_name,
            ra.race_date,
            ra.weather_condition,
            ra.is_sprint_weekend,
            (
                SELECT d.given_name || ' ' || d.family_name
                FROM results r
                JOIN drivers d ON d.driver_id = r.driver_id
                WHERE r.race_id = ra.race_id AND r.position = 1
                LIMIT 1
            ) AS winner_name,
            (
                SELECT d.given_name || ' ' || d.family_name
                FROM qualifying q
                JOIN drivers d ON d.driver_id = q.driver_id
                WHERE q.race_id = ra.race_id AND q.position = 1
                LIMIT 1
            ) AS pole_name
        FROM races ra
        JOIN circuits c ON c.circuit_id = ra.circuit_id
        WHERE ra.season = ?
        ORDER BY ra.round ASC
        """,
        (season,),
    ).fetchall()
    return [
        RaceSummaryRow(
            race_id=r[0],
            season=r[1],
            round=r[2],
            race_name=r[3],
            circuit_id=r[4],
            circuit_name=r[5],
            race_date=r[6],
            weather_condition=r[7],
            is_sprint_weekend=bool(r[8]),
            winner_name=r[9],
            pole_sitter_name=r[10],
        )
        for r in rows
    ]


def get_race_detail(conn: sqlite3.Connection, race_id: str) -> dict[str, object]:
    """Return full Grand Prix details (results, qualifying, pit stops, lap-time coverage) for one race."""
    meta = conn.execute(
        """
        SELECT ra.race_id, ra.season, ra.round, ra.race_name, c.name, ra.race_date, ra.weather_condition, ra.is_sprint_weekend
        FROM races ra
        JOIN circuits c ON c.circuit_id = ra.circuit_id
        WHERE ra.race_id = ?
        """,
        (race_id,),
    ).fetchone()
    if not meta:
        raise ValueError(f"Race '{race_id}' not found.")

    res = conn.execute(
        """
        SELECT r.position, r.position_text, d.given_name || ' ' || d.family_name, co.name,
               r.grid, r.laps, r.points, r.normalised_points, r.status, r.dnf_category, r.cause_uncertain
        FROM results r
        JOIN drivers d ON d.driver_id = r.driver_id
        JOIN constructors co ON co.constructor_id = r.constructor_id
        WHERE r.race_id = ?
        ORDER BY COALESCE(r.position, 999) ASC
        """,
        (race_id,),
    ).fetchall()

    quali = conn.execute(
        """
        SELECT q.position, d.given_name || ' ' || d.family_name, co.name,
               q.q1_ms, q.q2_ms, q.q3_ms, q.best_ms, q.session_reached
        FROM qualifying q
        JOIN drivers d ON d.driver_id = q.driver_id
        JOIN constructors co ON co.constructor_id = q.constructor_id
        WHERE q.race_id = ?
        ORDER BY COALESCE(q.position, 999) ASC
        """,
        (race_id,),
    ).fetchall()

    pits = conn.execute(
        """
        SELECT d.given_name || ' ' || d.family_name, p.stop_number, p.lap, p.duration_ms
        FROM pit_stops p
        JOIN drivers d ON d.driver_id = p.driver_id
        WHERE p.race_id = ?
        ORDER BY p.lap ASC, p.stop_number ASC
        """,
        (race_id,),
    ).fetchall()

    lap_count = conn.execute("SELECT COUNT(*) FROM lap_times WHERE race_id = ?", (race_id,)).fetchone()[0]

    return {
        "race_id": meta[0],
        "season": meta[1],
        "era": get_era_for_season(meta[1]),
        "round": meta[2],
        "race_name": meta[3],
        "circuit_name": meta[4],
        "race_date": meta[5],
        "weather_condition": meta[6],
        "is_sprint_weekend": bool(meta[7]),
        "lap_times_rows": lap_count,
        "results": [
            {
                "position": r[0],
                "position_text": r[1],
                "driver": r[2],
                "constructor": r[3],
                "grid": r[4],
                "laps": r[5],
                "gp_points": r[6],
                "normalised_points": r[7],
                "status": r[8],
                "dnf_category": r[9],
                "cause_uncertain": bool(r[10]),
            }
            for r in res
        ],
        "qualifying": [
            {
                "position": q[0],
                "driver": q[1],
                "constructor": q[2],
                "q1_ms": q[3],
                "q2_ms": q[4],
                "q3_ms": q[5],
                "best_ms": q[6],
                "session_reached": q[7],
            }
            for q in quali
        ],
        "pit_stops": [
            {"driver": p[0], "stop_number": p[1], "lap": p[2], "duration_ms": p[3]}
            for p in pits
        ],
        "limit": f"Coverage starts {START_YEAR}; Sprint sessions excluded from Grand Prix results.",
    }


def get_cross_team_results_ranking(
    conn: sqlite3.Connection, season: int
) -> dict[str, object]:
    """Cross-team driver results list (explicitly called 'results', never 'best driver')."""
    era = get_era_for_season(season)
    rows = conn.execute(
        """
        WITH q AS (
            SELECT q.driver_id, SUM(CASE WHEN q.position = 1 THEN 1 ELSE 0 END) AS poles
            FROM qualifying q
            JOIN races ra ON ra.race_id = q.race_id
            WHERE ra.season = ?
            GROUP BY q.driver_id
        )
        SELECT
            d.driver_id,
            d.given_name || ' ' || d.family_name AS driver_name,
            GROUP_CONCAT(DISTINCT c.name) AS constructors,
            COUNT(CASE WHEN r.dnf_category != 'dns' THEN 1 END) AS starts,
            SUM(CASE WHEN r.position = 1 THEN 1 ELSE 0 END) AS wins,
            COALESCE(q.poles, 0) AS poles,
            SUM(CASE WHEN r.position IN (1, 2, 3) THEN 1 ELSE 0 END) AS podiums,
            SUM(r.points) AS gp_points,
            SUM(r.normalised_points) AS normalised_points,
            MIN(CASE WHEN r.dnf_category = 'finished' THEN r.position END) AS best_finish
        FROM results r
        JOIN races ra ON ra.race_id = r.race_id
        JOIN drivers d ON d.driver_id = r.driver_id
        JOIN constructors c ON c.constructor_id = r.constructor_id
        LEFT JOIN q ON q.driver_id = r.driver_id
        WHERE ra.season = ?
        GROUP BY d.driver_id
        ORDER BY gp_points DESC, wins DESC, driver_name ASC
        """,
        (season, season),
    ).fetchall()

    items = [
        DriverResultsRankingRow(
            season=season,
            era=era,
            driver_id=r[0],
            driver_name=r[1],
            constructors=r[2],
            starts=r[3],
            wins=r[4],
            poles=r[5],
            podiums=r[6],
            gp_points=round(float(r[7]), 2),
            normalised_points=round(float(r[8]), 4),
            best_finish=r[9],
        )
        for r in rows
    ]
    return {
        "title": f"{season} Grand Prix Results (Cross-Team)",
        "coverage": f"{START_YEAR} onward (Era: {era})",
        "limit": "Results only across teams; does not measure or claim driver skill independent of car pace.",
        "rows": items,
    }


def compare_seasons_within_era(
    conn: sqlite3.Connection, seasons: list[int]
) -> dict[str, object]:
    """Compare season summaries strictly inside a single regulation era."""
    era = assert_single_era(seasons)
    per_season = {s: get_cross_team_results_ranking(conn, s)["rows"] for s in sorted(seasons)}
    return {
        "era": era,
        "seasons": sorted(seasons),
        "limit": f"Comparisons restricted strictly within era '{era}'.",
        "results_by_season": per_season,
    }
