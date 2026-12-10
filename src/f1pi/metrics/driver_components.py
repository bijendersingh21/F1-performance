"""Driver component ratings (no overall rating; each component states its metrics and limits)."""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass

from f1pi.config import get_era_for_season
from f1pi.metrics.points import get_driver_season_points
from f1pi.metrics.teammates import compare_teammates


@dataclass(frozen=True)
class ComponentMetric:
    name: str
    value: float | None
    unit: str
    range_low: float | None
    range_high: float | None
    sample_size: int
    status: str  # OK | Insufficient data


@dataclass(frozen=True)
class DriverComponentProfile:
    season: int
    era: str
    driver_id: str
    driver_name: str
    starts: int
    qualifying: ComponentMetric
    race: ComponentMetric
    consistency: ComponentMetric
    racecraft: ComponentMetric
    wet_weather: ComponentMetric
    teammate_relative: ComponentMetric
    limits: list[str]


def get_driver_component_profile(
    conn: sqlite3.Connection, season: int, driver_id: str
) -> DriverComponentProfile:
    """Compute component ratings for one driver in one season (no overall composite rating)."""
    era = get_era_for_season(season)
    pts_map = {r.driver_id: r for r in get_driver_season_points(conn, season)}
    if driver_id not in pts_map:
        raise ValueError(f"Driver '{driver_id}' has no records in season {season}.")
    p_row = pts_map[driver_id]

    # Qualifying & race finish rows
    rows = conn.execute(
        """
        SELECT
            ra.weather_condition,
            r.grid,
            r.position,
            r.dnf_category,
            r.normalised_points,
            q.position AS qpos
        FROM results r
        JOIN races ra ON ra.race_id = r.race_id
        LEFT JOIN qualifying q ON q.race_id = r.race_id AND q.driver_id = r.driver_id
        WHERE ra.season = ? AND r.driver_id = ? AND r.dnf_category != 'dns'
        ORDER BY ra.round ASC
        """,
        (season, driver_id),
    ).fetchall()

    # 1. Qualifying component: mean qualifying position (and 95% range)
    q_positions = [r[5] for r in rows if r[5] is not None]
    if len(q_positions) >= 2:
        q_mean = sum(q_positions) / len(q_positions)
        q_se = math.sqrt(sum((x - q_mean) ** 2 for x in q_positions) / (len(q_positions) - 1)) / math.sqrt(len(q_positions))
        quali_comp = ComponentMetric(
            name="qualifying",
            value=round(q_mean, 2),
            unit="mean_grid_pos",
            range_low=round(max(1.0, q_mean - 1.96 * q_se), 2),
            range_high=round(q_mean + 1.96 * q_se, 2),
            sample_size=len(q_positions),
            status="OK",
        )
    else:
        quali_comp = ComponentMetric("qualifying", None, "mean_grid_pos", None, None, len(q_positions), "Insufficient data")

    # 2. Race component: mean normalised GP points per start
    norm_pts = [float(r[4]) for r in rows]
    if len(norm_pts) >= 2:
        r_mean = sum(norm_pts) / len(norm_pts)
        r_se = math.sqrt(sum((x - r_mean) ** 2 for x in norm_pts) / (len(norm_pts) - 1)) / math.sqrt(len(norm_pts))
        race_comp = ComponentMetric(
            name="race",
            value=round(r_mean, 4),
            unit="normalised_pts_per_start",
            range_low=round(max(0.0, r_mean - 1.96 * r_se), 4),
            range_high=round(min(1.04, r_mean + 1.96 * r_se), 4),
            sample_size=len(norm_pts),
            status="OK",
        )
    else:
        race_comp = ComponentMetric("race", None, "normalised_pts_per_start", None, None, len(norm_pts), "Insufficient data")

    # 3. Consistency: std dev of finishing positions on non-mechanical starts
    clean_finishes = [r[2] for r in rows if r[2] is not None and r[3] not in ("mechanical", "dsq")]
    if len(clean_finishes) >= 3:
        c_mean = sum(clean_finishes) / len(clean_finishes)
        c_std = math.sqrt(sum((x - c_mean) ** 2 for x in clean_finishes) / (len(clean_finishes) - 1))
        cons_comp = ComponentMetric(
            name="consistency",
            value=round(c_std, 2),
            unit="finish_pos_std",
            range_low=round(min(clean_finishes), 1),
            range_high=round(max(clean_finishes), 1),
            sample_size=len(clean_finishes),
            status="OK",
        )
    else:
        cons_comp = ComponentMetric("consistency", None, "finish_pos_std", None, None, len(clean_finishes), "Insufficient data")

    # 4. Racecraft: mean net positions gained (grid - finish) on clean finishes with valid grid > 0
    pos_gains = [r[1] - r[2] for r in rows if r[1] and r[1] > 0 and r[2] is not None and r[3] == "finished"]
    if len(pos_gains) >= 2:
        g_mean = sum(pos_gains) / len(pos_gains)
        g_se = math.sqrt(sum((x - g_mean) ** 2 for x in pos_gains) / (len(pos_gains) - 1)) / math.sqrt(len(pos_gains))
        craft_comp = ComponentMetric(
            name="racecraft",
            value=round(g_mean, 2),
            unit="net_positions_gained",
            range_low=round(g_mean - 1.96 * g_se, 2),
            range_high=round(g_mean + 1.96 * g_se, 2),
            sample_size=len(pos_gains),
            status="OK",
        )
    else:
        craft_comp = ComponentMetric("racecraft", None, "net_positions_gained", None, None, len(pos_gains), "Insufficient data")

    # 5. Wet weather: mean normalised points in wet/mixed sessions
    wet_pts = [float(r[4]) for r in rows if r[0] in ("wet", "mixed")]
    if len(wet_pts) >= 2:
        w_mean = sum(wet_pts) / len(wet_pts)
        wet_comp = ComponentMetric(
            name="wet_weather",
            value=round(w_mean, 4),
            unit="wet_normalised_pts",
            range_low=round(min(wet_pts), 4),
            range_high=round(max(wet_pts), 4),
            sample_size=len(wet_pts),
            status="OK",
        )
    else:
        wet_comp = ComponentMetric("wet_weather", None, "wet_normalised_pts", None, None, len(wet_pts), "Insufficient wet/mixed sessions")

    # 6. Teammate-relative component (uses primary teammate pair >= 15 shared starts)
    tm_rows = [
        t for t in compare_teammates(conn, season)
        if driver_id in (t.driver_a_id, t.driver_b_id) and t.detailed_available and t.qualifying_gap is not None
    ]
    if tm_rows:
        tm = max(tm_rows, key=lambda t: t.shared_starts)
        qg = tm.qualifying_gap
        assert qg is not None
        sign = 1.0 if tm.driver_a_id == driver_id else -1.0
        val = round(sign * qg.mean_gap_sec, 4)
        low = round(min(sign * qg.range_low_sec, sign * qg.range_high_sec), 4)
        high = round(max(sign * qg.range_low_sec, sign * qg.range_high_sec), 4)
        tm_comp = ComponentMetric(
            name="teammate_relative",
            value=val,
            unit="quali_gap_vs_teammate_sec",
            range_low=low,
            range_high=high,
            sample_size=qg.n_races,
            status="OK",
        )
    else:
        tm_comp = ComponentMetric("teammate_relative", None, "quali_gap_vs_teammate_sec", None, None, 0, "Not enough data to compare (<15 shared starts)")

    return DriverComponentProfile(
        season=season,
        era=era,
        driver_id=driver_id,
        driver_name=p_row.driver_name,
        starts=p_row.starts,
        qualifying=quali_comp,
        race=race_comp,
        consistency=cons_comp,
        racecraft=craft_comp,
        wet_weather=wet_comp,
        teammate_relative=tm_comp,
        limits=[
            "No overall driver rating is produced.",
            "Ratings are analytical results, not objective truth.",
            "Qualifying, race, consistency, and racecraft reflect combined car + driver outcomes unless teammate-relative.",
        ],
    )
