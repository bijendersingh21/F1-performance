"""Overtake close attempts, empirical threshold calibration, and teammate-relative conversion."""

from __future__ import annotations

import sqlite3
from bisect import bisect_right
from dataclasses import dataclass
from typing import Any

CLOSE_ATTEMPT_THRESHOLD_SEC = 0.15


@dataclass(frozen=True)
class DriverOvertakeStats:
    driver_number: int
    completed_overtakes: int
    close_attempts_count: int  # tau = 0.15 s
    opportunities_count: int     # tau = wider calibrated threshold
    close_conversion: float | None
    opportunity_conversion: float | None


@dataclass(frozen=True)
class OvertakeSessionSummary:
    calibrated_threshold_sec: float | None
    passes_with_gap_count: int
    pit_passes_filtered: int
    driver_stats: list[DriverOvertakeStats]
    limit_note: str


@dataclass(frozen=True)
class TeammateOvertakeComparison:
    season: int
    constructor_id: str
    driver_a_id: str
    driver_a_overtakes: int
    driver_a_opportunities: int
    driver_a_conversion: float | None
    driver_b_id: str
    driver_b_overtakes: int
    driver_b_opportunities: int
    driver_b_conversion: float | None
    threshold_sec: float | None
    races_covered: int
    limit_note: str


def _parse_numeric_interval(val: Any) -> float | None:
    if val is None or isinstance(val, str):
        return None
    try:
        f = float(val)
        return f if f >= 0 else None
    except (TypeError, ValueError):
        return None


def _build_pit_time_windows(pit: list[dict[str, Any]] | None) -> dict[int, list[str]]:
    """Index ISO pit timestamps per driver_number to exclude pit-cycle passes."""
    windows: dict[int, list[str]] = {}
    if not pit:
        return windows
    for row in pit:
        dn = row.get("driver_number")
        dt = row.get("date")
        if dn is not None and dt:
            windows.setdefault(int(dn), []).append(str(dt))
    for dn in windows:
        windows[dn].sort()
    return windows


def _is_near_pit_event(
    driver_num: int, pass_date: str, pit_times: dict[int, list[str]], window_sec: float = 45.0
) -> bool:
    """Check if pass_date falls within +/- window_sec of a driver's pit timestamp."""
    from datetime import datetime

    dts = pit_times.get(driver_num)
    if not dts:
        return False
    try:
        t_pass = datetime.fromisoformat(pass_date.replace("Z", "+00:00"))
    except ValueError:
        return False
    for p_str in dts:
        try:
            t_pit = datetime.fromisoformat(p_str.replace("Z", "+00:00"))
            if abs((t_pass - t_pit).total_seconds()) <= window_sec:
                return True
        except ValueError:
            continue
    return False


def collect_pre_pass_gaps(
    overtakes: list[dict[str, Any]],
    intervals: list[dict[str, Any]],
    pit: list[dict[str, Any]] | None = None,
) -> tuple[list[float], int]:
    """Collect pre-pass intervals g_before for on-track passes (pit-cycle passes excluded)."""
    if not overtakes or not intervals:
        return [], 0

    pit_times = _build_pit_time_windows(pit)
    raw_by_drv: dict[int, list[tuple[str, float]]] = {}
    for row in intervals:
        dn = row.get("driver_number")
        dt = row.get("date")
        iv = _parse_numeric_interval(row.get("interval"))
        if dn is not None and dt and iv is not None:
            raw_by_drv.setdefault(int(dn), []).append((str(dt), iv))

    by_drv: dict[int, tuple[list[str], list[float]]] = {}
    for dn, items in raw_by_drv.items():
        items.sort(key=lambda x: x[0])
        by_drv[dn] = ([x[0] for x in items], [x[1] for x in items])

    pre_pass_gaps: list[float] = []
    pit_filtered = 0
    for ov in overtakes:
        dn_ing = ov.get("overtaking_driver_number")
        dn_ed = ov.get("overtaken_driver_number")
        dt = ov.get("date")
        if dn_ing is None or not dt:
            continue
        dn_ing = int(dn_ing)
        if _is_near_pit_event(dn_ing, str(dt), pit_times) or (
            dn_ed is not None and _is_near_pit_event(int(dn_ed), str(dt), pit_times)
        ):
            pit_filtered += 1
            continue
        if dn_ing not in by_drv:
            continue
        times, gaps = by_drv[dn_ing]
        idx = bisect_right(times, str(dt)) - 1
        if idx >= 1:
            g_before = gaps[idx - 1]
            if 0.0 <= g_before <= 5.0:
                pre_pass_gaps.append(g_before)

    return pre_pass_gaps, pit_filtered


def calibrate_opportunity_threshold(
    overtakes: list[dict[str, Any]],
    intervals: list[dict[str, Any]],
    pit: list[dict[str, Any]] | None = None,
    target_quantile: float = 0.90,
) -> tuple[float | None, int]:
    """Choose wider threshold tau so P(g_before < tau) >= 0.90 across on-track passes."""
    pre_pass_gaps, _ = collect_pre_pass_gaps(overtakes, intervals, pit=pit)
    if not pre_pass_gaps:
        return None, 0
    pre_pass_gaps.sort()
    q_idx = min(len(pre_pass_gaps) - 1, int(target_quantile * (len(pre_pass_gaps) - 1) + 0.9999))
    return round(pre_pass_gaps[q_idx], 3), len(pre_pass_gaps)


def compute_overtake_metrics(
    overtakes: list[dict[str, Any]],
    intervals: list[dict[str, Any]],
    pit: list[dict[str, Any]] | None = None,
    opportunity_threshold_sec: float | None = None,
) -> OvertakeSessionSummary:
    """Compute close attempts (0.15s), opportunities (tau), and conversion rates per driver."""
    pre_pass_gaps, pit_filtered = collect_pre_pass_gaps(overtakes, intervals, pit=pit)
    calibrated_tau = None
    if pre_pass_gaps:
        sorted_gaps = sorted(pre_pass_gaps)
        q_idx = min(len(sorted_gaps) - 1, int(0.90 * (len(sorted_gaps) - 1) + 0.9999))
        calibrated_tau = round(sorted_gaps[q_idx], 3)

    tau = opportunity_threshold_sec if opportunity_threshold_sec is not None else calibrated_tau
    pit_times = _build_pit_time_windows(pit)

    pass_counts: dict[int, int] = {}
    for ov in overtakes:
        dn_ing = ov.get("overtaking_driver_number")
        dn_ed = ov.get("overtaken_driver_number")
        dt = ov.get("date")
        if dn_ing is None:
            continue
        dn_ing = int(dn_ing)
        if dt and (
            _is_near_pit_event(dn_ing, str(dt), pit_times)
            or (dn_ed is not None and _is_near_pit_event(int(dn_ed), str(dt), pit_times))
        ):
            continue
        pass_counts[dn_ing] = pass_counts.get(dn_ing, 0) + 1

    close_counts: dict[int, int] = {}
    opp_counts: dict[int, int] = {}
    all_drivers = set(pass_counts.keys())

    for row in intervals:
        dn = row.get("driver_number")
        iv = _parse_numeric_interval(row.get("interval"))
        if dn is None or iv is None:
            continue
        dn = int(dn)
        all_drivers.add(dn)
        if iv < CLOSE_ATTEMPT_THRESHOLD_SEC:
            close_counts[dn] = close_counts.get(dn, 0) + 1
        if tau is not None and iv < tau:
            opp_counts[dn] = opp_counts.get(dn, 0) + 1

    stats: list[DriverOvertakeStats] = []
    for dn in sorted(all_drivers):
        passes = pass_counts.get(dn, 0)
        closes = close_counts.get(dn, 0)
        opps = opp_counts.get(dn, 0)
        stats.append(
            DriverOvertakeStats(
                driver_number=dn,
                completed_overtakes=passes,
                close_attempts_count=closes,
                opportunities_count=opps,
                close_conversion=round(passes / closes, 4) if closes > 0 else None,
                opportunity_conversion=round(passes / opps, 4) if opps > 0 else None,
            )
        )

    return OvertakeSessionSummary(
        calibrated_threshold_sec=tau,
        passes_with_gap_count=len(pre_pass_gaps),
        pit_passes_filtered=pit_filtered,
        driver_stats=stats,
        limit_note="OpenF1 overtakes (2023 onward, beta); pit-cycle passes filtered; sources disagree on pass definitions.",
    )


def compare_teammate_overtakes(
    conn: sqlite3.Connection, season: int
) -> list[TeammateOvertakeComparison]:
    """Compare overtake volume and conversion against teammates across cached OpenF1 races."""
    rows = conn.execute(
        """
        SELECT
            r1.constructor_id,
            r1.driver_id,
            r2.driver_id,
            COUNT(*) AS races_cov,
            SUM(o1.completed_overtakes),
            SUM(COALESCE(o1.opportunities_count, 0)),
            SUM(o2.completed_overtakes),
            SUM(COALESCE(o2.opportunities_count, 0)),
            AVG(o1.threshold_sec)
        FROM results r1
        JOIN results r2
            ON r1.race_id = r2.race_id
            AND r1.constructor_id = r2.constructor_id
            AND r1.driver_id < r2.driver_id
        JOIN races ra ON ra.race_id = r1.race_id
        JOIN overtakes o1 ON o1.race_id = r1.race_id AND o1.driver_id = r1.driver_id
        JOIN overtakes o2 ON o2.race_id = r2.race_id AND o2.driver_id = r2.driver_id
        WHERE ra.season = ?
        GROUP BY r1.constructor_id, r1.driver_id, r2.driver_id
        ORDER BY r1.constructor_id
        """,
        (season,),
    ).fetchall()

    out: list[TeammateOvertakeComparison] = []
    for cid, da, db, cov, ov_a, opp_a, ov_b, opp_b, avg_tau in rows:
        out.append(
            TeammateOvertakeComparison(
                season=season,
                constructor_id=cid,
                driver_a_id=da,
                driver_a_overtakes=ov_a or 0,
                driver_a_opportunities=opp_a or 0,
                driver_a_conversion=round(ov_a / opp_a, 4) if opp_a else None,
                driver_b_id=db,
                driver_b_overtakes=ov_b or 0,
                driver_b_opportunities=opp_b or 0,
                driver_b_conversion=round(ov_b / opp_b, 4) if opp_b else None,
                threshold_sec=round(float(avg_tau), 3) if avg_tau is not None else None,
                races_covered=cov,
                limit_note="OpenF1 overtakes (2023 onward, beta); coverage depends on cached sessions.",
            )
        )
    return out
