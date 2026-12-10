"""Head-to-head comparison (top-two championship pairs + custom pairs with shared-circuit results)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from f1pi.config import assert_single_era, get_era_for_season
from f1pi.metrics.car_pace import compute_car_pace
from f1pi.metrics.points import get_driver_season_points


@dataclass(frozen=True)
class SharedCircuitResult:
    race_id: str
    round: int
    circuit_id: str
    circuit_name: str
    quali_pos_a: int | None
    quali_pos_b: int | None
    race_pos_a: int | None
    race_pos_b: int | None
    status_a: str
    status_b: str


@dataclass(frozen=True)
class HeadToHeadComparison:
    season: int
    era: str
    driver_a_id: str
    driver_a_name: str
    driver_a_team: str
    driver_a_team_position: int | None
    driver_a_team_race_pace: float | None
    driver_b_id: str
    driver_b_name: str
    driver_b_team: str
    driver_b_team_position: int | None
    driver_b_team_race_pace: float | None
    reason: str
    available: bool
    status_message: str
    shared_races: int
    quali_h2h_a: int
    quali_h2h_b: int
    race_h2h_a: int
    race_h2h_b: int
    wins_a: int
    wins_b: int
    podiums_a: int
    podiums_b: int
    gp_points_a: float
    gp_points_b: float
    normalised_points_a: float
    normalised_points_b: float
    shared_circuit_results: list[SharedCircuitResult]
    limits: list[str]


def _constructor_standings_rank(conn: sqlite3.Connection, season: int) -> dict[str, int]:
    rows = conn.execute(
        """
        SELECT r.constructor_id, SUM(r.points) AS pts
        FROM results r
        JOIN races ra ON ra.race_id = r.race_id
        WHERE ra.season = ?
        GROUP BY r.constructor_id
        ORDER BY pts DESC, r.constructor_id ASC
        """,
        (season,),
    ).fetchall()
    return {cid: idx + 1 for idx, (cid, _) in enumerate(rows)}


def compare_head_to_head(
    conn: sqlite3.Connection,
    season: int,
    driver_a_id: str,
    driver_b_id: str,
    reason: str = "Manual comparison",
) -> HeadToHeadComparison:
    """Compare two drivers head-to-head within one season, with team context & shared-circuit results."""
    era = get_era_for_season(season)
    pts_rows = {r.driver_id: r for r in get_driver_season_points(conn, season)}
    pace_rows = {r.constructor_id: r for r in compute_car_pace(conn, [season])}
    team_ranks = _constructor_standings_rank(conn, season)

    def _primary_team(did: str) -> tuple[str, str]:
        row = conn.execute(
            """
            SELECT r.constructor_id, c.name, COUNT(*) AS cnt
            FROM results r
            JOIN races ra ON ra.race_id = r.race_id
            JOIN constructors c ON c.constructor_id = r.constructor_id
            WHERE ra.season = ? AND r.driver_id = ?
            GROUP BY r.constructor_id
            ORDER BY cnt DESC
            LIMIT 1
            """,
            (season, did),
        ).fetchone()
        return (row[0], row[1]) if row else ("", "Unknown")

    team_a_id, team_a_name = _primary_team(driver_a_id)
    team_b_id, team_b_name = _primary_team(driver_b_id)
    pa_row = pts_rows.get(driver_a_id)
    pb_row = pts_rows.get(driver_b_id)

    shared = conn.execute(
        """
        SELECT
            ra.race_id, ra.round, ra.circuit_id, ci.name,
            r1.position, r1.dnf_category, r1.status,
            r2.position, r2.dnf_category, r2.status,
            q1.position, q2.position
        FROM races ra
        JOIN circuits ci ON ci.circuit_id = ra.circuit_id
        JOIN results r1 ON r1.race_id = ra.race_id AND r1.driver_id = ?
        JOIN results r2 ON r2.race_id = ra.race_id AND r2.driver_id = ?
        LEFT JOIN qualifying q1 ON q1.race_id = ra.race_id AND q1.driver_id = ?
        LEFT JOIN qualifying q2 ON q2.race_id = ra.race_id AND q2.driver_id = ?
        WHERE ra.season = ?
          AND r1.dnf_category != 'dns'
          AND r2.dnf_category != 'dns'
        ORDER BY ra.round ASC
        """,
        (driver_a_id, driver_b_id, driver_a_id, driver_b_id, season),
    ).fetchall()

    if not shared or pa_row is None or pb_row is None:
        return HeadToHeadComparison(
            season=season,
            era=era,
            driver_a_id=driver_a_id,
            driver_a_name=pa_row.driver_name if pa_row else driver_a_id,
            driver_a_team=team_a_name,
            driver_a_team_position=team_ranks.get(team_a_id),
            driver_a_team_race_pace=pace_rows[team_a_id].race_pace_score if team_a_id in pace_rows else None,
            driver_b_id=driver_b_id,
            driver_b_name=pb_row.driver_name if pb_row else driver_b_id,
            driver_b_team=team_b_name,
            driver_b_team_position=team_ranks.get(team_b_id),
            driver_b_team_race_pace=pace_rows[team_b_id].race_pace_score if team_b_id in pace_rows else None,
            reason=reason,
            available=False,
            status_message="Not available",
            shared_races=0,
            quali_h2h_a=0,
            quali_h2h_b=0,
            race_h2h_a=0,
            race_h2h_b=0,
            wins_a=0,
            wins_b=0,
            podiums_a=0,
            podiums_b=0,
            gp_points_a=0.0,
            gp_points_b=0.0,
            normalised_points_a=0.0,
            normalised_points_b=0.0,
            shared_circuit_results=[],
            limits=["Drivers did not overlap in this season."],
        )

    qh_a = qh_b = rh_a = rh_b = 0
    circuit_rows: list[SharedCircuitResult] = []
    for (
        race_id,
        rnd,
        cid,
        cname,
        pos_a,
        dnf_a,
        stat_a,
        pos_b,
        dnf_b,
        stat_b,
        qpos_a,
        qpos_b,
    ) in shared:
        if qpos_a is not None and qpos_b is not None:
            if qpos_a < qpos_b:
                qh_a += 1
            elif qpos_b < qpos_a:
                qh_b += 1
        if dnf_a not in ("mechanical", "dsq") and dnf_b not in ("mechanical", "dsq"):
            if pos_a is not None and pos_b is not None:
                if pos_a < pos_b:
                    rh_a += 1
                elif pos_b < pos_a:
                    rh_b += 1
        circuit_rows.append(
            SharedCircuitResult(
                race_id=race_id,
                round=rnd,
                circuit_id=cid,
                circuit_name=cname,
                quali_pos_a=qpos_a,
                quali_pos_b=qpos_b,
                race_pos_a=pos_a,
                race_pos_b=pos_b,
                status_a=stat_a,
                status_b=stat_b,
            )
        )

    return HeadToHeadComparison(
        season=season,
        era=era,
        driver_a_id=driver_a_id,
        driver_a_name=pa_row.driver_name,
        driver_a_team=team_a_name,
        driver_a_team_position=team_ranks.get(team_a_id),
        driver_a_team_race_pace=pace_rows[team_a_id].race_pace_score if team_a_id in pace_rows else None,
        driver_b_id=driver_b_id,
        driver_b_name=pb_row.driver_name,
        driver_b_team=team_b_name,
        driver_b_team_position=team_ranks.get(team_b_id),
        driver_b_team_race_pace=pace_rows[team_b_id].race_pace_score if team_b_id in pace_rows else None,
        reason=reason,
        available=True,
        status_message="OK",
        shared_races=len(shared),
        quali_h2h_a=qh_a,
        quali_h2h_b=qh_b,
        race_h2h_a=rh_a,
        race_h2h_b=rh_b,
        wins_a=pa_row.wins,
        wins_b=pb_row.wins,
        podiums_a=pa_row.podiums,
        podiums_b=pb_row.podiums,
        gp_points_a=pa_row.gp_points,
        gp_points_b=pb_row.gp_points,
        normalised_points_a=pa_row.normalised_points,
        normalised_points_b=pb_row.normalised_points,
        shared_circuit_results=circuit_rows,
        limits=[
            "Cross-team head-to-head reflects combined car and driver results, not pure driver skill.",
            "Context columns show each driver's constructor standings position and car pace score.",
        ],
    )


def get_top_two_head_to_head(conn: sqlite3.Connection, season: int) -> HeadToHeadComparison:
    """Compare the top two drivers in a season's standings."""
    assert_single_era([season])
    pts_rows = get_driver_season_points(conn, season)
    if len(pts_rows) < 2:
        raise ValueError(f"Not enough drivers in season {season} for top-two comparison.")
    return compare_head_to_head(
        conn,
        season,
        pts_rows[0].driver_id,
        pts_rows[1].driver_id,
        reason=f"Top two in {season} Grand Prix standings",
    )
