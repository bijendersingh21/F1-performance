"""Power-unit manufacturer results table (share, per-team average, mechanical retirements)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from f1pi.config import get_era_for_season


@dataclass(frozen=True)
class PowerUnitSeasonRow:
    season: int
    era: str
    supplier_name: str
    teams_count: int
    total_gp_points: float
    points_share: float
    avg_points_per_team: float
    car_starts: int
    mechanical_retirements: int
    mechanical_retirements_per_start: float
    limit_note: str


def compute_power_unit_table(
    conn: sqlite3.Connection, season: int
) -> list[PowerUnitSeasonRow]:
    """Compute descriptive Grand Prix results grouped by power-unit supplier."""
    era = get_era_for_season(season)
    rows = conn.execute(
        """
        SELECT
            es.supplier_name,
            r.constructor_id,
            SUM(r.points) AS team_gp_points,
            COUNT(CASE WHEN r.dnf_category != 'dns' THEN 1 END) AS starts,
            SUM(CASE WHEN r.dnf_category = 'mechanical' THEN 1 ELSE 0 END) AS mech_dnfs
        FROM results r
        JOIN races ra ON ra.race_id = r.race_id
        JOIN engine_supplier es
            ON es.season = ra.season AND es.constructor_id = r.constructor_id
        WHERE ra.season = ?
        GROUP BY es.supplier_name, r.constructor_id
        """,
        (season,),
    ).fetchall()

    if not rows:
        return []

    total_season_points = sum(row[2] for row in rows)
    by_supplier: dict[str, dict[str, float | int]] = {}
    for supplier, _cid, team_pts, starts, mech_dnfs in rows:
        bucket = by_supplier.setdefault(
            supplier,
            {"teams": 0, "points": 0.0, "starts": 0, "mech_dnfs": 0},
        )
        bucket["teams"] += 1
        bucket["points"] += float(team_pts)
        bucket["starts"] += int(starts)
        bucket["mech_dnfs"] += int(mech_dnfs)

    out: list[PowerUnitSeasonRow] = []
    for supplier, stats in by_supplier.items():
        teams = int(stats["teams"])
        pts = float(stats["points"])
        starts = int(stats["starts"])
        mech = int(stats["mech_dnfs"])
        share = (pts / total_season_points) if total_season_points > 0 else 0.0
        avg_per_team = (pts / teams) if teams > 0 else 0.0
        mech_rate = (mech / starts) if starts > 0 else 0.0
        out.append(
            PowerUnitSeasonRow(
                season=season,
                era=era,
                supplier_name=supplier,
                teams_count=teams,
                total_gp_points=round(pts, 2),
                points_share=round(share, 4),
                avg_points_per_team=round(avg_per_team, 2),
                car_starts=starts,
                mechanical_retirements=mech,
                mechanical_retirements_per_start=round(mech_rate, 4),
                limit_note="Results by supplier, not engine quality. Chassis and engine effects are combined.",
            )
        )

    out.sort(key=lambda r: (-r.avg_points_per_team, -r.total_gp_points))
    return out
