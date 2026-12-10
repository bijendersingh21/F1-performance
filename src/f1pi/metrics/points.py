"""Points calculations (actual Grand Prix points & normalised points) and standings checks."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from f1pi.config import get_era_for_season


@dataclass(frozen=True)
class DriverSeasonPoints:
    season: int
    era: str
    driver_id: str
    driver_name: str
    starts: int
    wins: int
    podiums: int
    poles: int
    gp_points: float
    normalised_points: float
    sprint_points_excluded: float
    official_points: float | None
    reconciles_with_official: bool | None


def get_driver_season_points(
    conn: sqlite3.Connection, season: int
) -> list[DriverSeasonPoints]:
    """Compute actual Grand Prix points (sprint excluded) and normalised points per driver."""
    era = get_era_for_season(season)
    rows = conn.execute(
        """
        WITH gp AS (
            SELECT
                r.driver_id,
                COUNT(CASE WHEN r.dnf_category != 'dns' THEN 1 END) AS starts,
                SUM(CASE WHEN r.position = 1 THEN 1 ELSE 0 END) AS wins,
                SUM(CASE WHEN r.position IN (1, 2, 3) THEN 1 ELSE 0 END) AS podiums,
                SUM(r.points) AS gp_points,
                SUM(r.normalised_points) AS normalised_points
            FROM results r
            JOIN races ra ON ra.race_id = r.race_id
            WHERE ra.season = ?
            GROUP BY r.driver_id
        ),
        quali AS (
            SELECT
                q.driver_id,
                SUM(CASE WHEN q.position = 1 THEN 1 ELSE 0 END) AS poles
            FROM qualifying q
            JOIN races ra ON ra.race_id = q.race_id
            WHERE ra.season = ?
            GROUP BY q.driver_id
        ),
        sp AS (
            SELECT
                s.driver_id,
                SUM(s.points) AS sprint_points
            FROM sprint_results s
            JOIN races ra ON ra.race_id = s.race_id
            WHERE ra.season = ?
            GROUP BY s.driver_id
        )
        SELECT
            d.driver_id,
            d.given_name || ' ' || d.family_name AS driver_name,
            COALESCE(gp.starts, 0) AS starts,
            COALESCE(gp.wins, 0) AS wins,
            COALESCE(gp.podiums, 0) AS podiums,
            COALESCE(quali.poles, 0) AS poles,
            COALESCE(gp.gp_points, 0.0) AS gp_points,
            COALESCE(gp.normalised_points, 0.0) AS normalised_points,
            COALESCE(sp.sprint_points, 0.0) AS sprint_points,
            os.points AS official_points
        FROM gp
        JOIN drivers d ON d.driver_id = gp.driver_id
        LEFT JOIN quali ON quali.driver_id = gp.driver_id
        LEFT JOIN sp ON sp.driver_id = gp.driver_id
        LEFT JOIN official_standings os ON os.season = ? AND os.driver_id = gp.driver_id
        ORDER BY gp_points DESC, wins DESC, driver_name ASC
        """,
        (season, season, season, season),
    ).fetchall()

    results: list[DriverSeasonPoints] = []
    for row in rows:
        (
            did,
            name,
            starts,
            wins,
            podiums,
            poles,
            gp_pts,
            norm_pts,
            sp_pts,
            off_pts,
        ) = row
        reconciles = None
        if off_pts is not None:
            reconciles = abs((gp_pts + sp_pts) - off_pts) < 1e-6
        results.append(
            DriverSeasonPoints(
                season=season,
                era=era,
                driver_id=did,
                driver_name=name,
                starts=starts,
                wins=wins,
                podiums=podiums,
                poles=poles,
                gp_points=round(gp_pts, 2),
                normalised_points=round(norm_pts, 4),
                sprint_points_excluded=round(sp_pts, 2),
                official_points=off_pts,
                reconciles_with_official=reconciles,
            )
        )
    return results


def verify_official_standings_reconciliation(
    conn: sqlite3.Connection, season: int
) -> list[dict[str, object]]:
    """Return any drivers whose (GP + Sprint) points differ from official standings."""
    rows = get_driver_season_points(conn, season)
    mismatches = []
    for r in rows:
        if r.reconciles_with_official is False:
            mismatches.append(
                {
                    "driver_id": r.driver_id,
                    "gp_points": r.gp_points,
                    "sprint_points": r.sprint_points_excluded,
                    "computed_total": round(r.gp_points + r.sprint_points_excluded, 2),
                    "official_points": r.official_points,
                }
            )
    return mismatches
