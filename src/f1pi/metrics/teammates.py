"""Single-season teammate comparison with >= 15 shared starts gate and stability check."""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass

from scipy.stats import t as student_t

from f1pi.config import MIN_SHARED_STARTS, get_era_for_season


@dataclass(frozen=True)
class QualifyingGapStats:
    """Mean qualifying gap (t_A - t_B in seconds) with 95% t-distribution range."""

    n_races: int
    mean_gap_sec: float  # Negative => Driver A faster than Driver B
    std_sec: float
    margin_95_sec: float
    range_low_sec: float
    range_high_sec: float
    session_mismatch_count: int
    session_mismatch_races: list[str]
    stability_checked: bool
    stability_warning: bool
    first_half_mean_sec: float | None
    second_half_mean_sec: float | None


@dataclass(frozen=True)
class TeammateComparison:
    """Simple and (when >= 15 shared starts) detailed intra-team, single-season comparison."""

    season: int
    era: str
    is_in_progress: bool
    constructor_id: str
    constructor_name: str
    driver_a_id: str
    driver_a_name: str
    driver_b_id: str
    driver_b_name: str
    shared_starts: int
    # Simple view (always available)
    wins_a: int
    wins_b: int
    poles_a: int
    poles_b: int
    podiums_a: int
    podiums_b: int
    quali_h2h_a: int
    quali_h2h_b: int
    race_h2h_a: int
    race_h2h_b: int
    mechanical_dnfs_excluded: int
    incident_retirements_included: int
    # Detailed view (gated at >= 15 shared starts)
    detailed_available: bool
    status_message: str
    qualifying_gap: QualifyingGapStats | None
    mean_race_pos_diff: float | None  # (pos_A - pos_B), negative => A finished higher
    race_pos_races_used: int
    limits: list[str]


def _compute_qualifying_gap(
    paired_quali_rows: list[tuple[str, int | None, str | None, int | None, str | None]]
) -> QualifyingGapStats | None:
    """Compute qualifying gap stats from (race_id, best_a, sess_a, best_b, sess_b)."""
    gaps_sec: list[float] = []
    mismatch_races: list[str] = []

    for race_id, best_a, sess_a, best_b, sess_b in paired_quali_rows:
        if best_a is None or best_b is None:
            continue
        gaps_sec.append((best_a - best_b) / 1000.0)
        if sess_a != sess_b:
            mismatch_races.append(race_id)

    n = len(gaps_sec)
    if n < 2:
        return None

    mean_g = sum(gaps_sec) / n
    variance = sum((g - mean_g) ** 2 for g in gaps_sec) / (n - 1)
    std_s = math.sqrt(variance)
    t_crit = float(student_t.ppf(0.975, df=n - 1))
    margin = t_crit * (std_s / math.sqrt(n))
    ci_low = mean_g - margin
    ci_high = mean_g + margin

    # Proposed stability check: compare 1st-half mean vs 2nd-half mean
    mid = n // 2
    first_half_mean: float | None = None
    second_half_mean: float | None = None
    stability_warning = False
    range_low = ci_low
    range_high = ci_high

    if mid >= 3 and (n - mid) >= 3:
        first_half_mean = sum(gaps_sec[:mid]) / mid
        second_half_mean = sum(gaps_sec[mid:]) / (n - mid)
        if abs(first_half_mean - second_half_mean) > margin:
            stability_warning = True
            range_low = min(ci_low, first_half_mean, second_half_mean)
            range_high = max(ci_high, first_half_mean, second_half_mean)

    return QualifyingGapStats(
        n_races=n,
        mean_gap_sec=round(mean_g, 4),
        std_sec=round(std_s, 4),
        margin_95_sec=round(margin, 4),
        range_low_sec=round(range_low, 4),
        range_high_sec=round(range_high, 4),
        session_mismatch_count=len(mismatch_races),
        session_mismatch_races=mismatch_races,
        stability_checked=(first_half_mean is not None),
        stability_warning=stability_warning,
        first_half_mean_sec=round(first_half_mean, 4) if first_half_mean is not None else None,
        second_half_mean_sec=round(second_half_mean, 4) if second_half_mean is not None else None,
    )


def compare_teammates(
    conn: sqlite3.Connection,
    season: int,
    constructor_id: str | None = None,
) -> list[TeammateComparison]:
    """Compare all same-season teammate pairs, enforcing >= 15 shared starts for detail."""
    era = get_era_for_season(season)
    season_row = conn.execute(
        "SELECT is_in_progress FROM seasons WHERE season = ?", (season,)
    ).fetchone()
    if season_row is None:
        raise ValueError(f"Season {season} not found in database.")
    is_in_progress = bool(season_row[0])

    # Find distinct teammate pairs who started at least 1 GP together for the same constructor
    pair_sql = """
        SELECT
            ra.season,
            r1.constructor_id,
            c.name AS constructor_name,
            r1.driver_id AS driver_a_id,
            d1.given_name || ' ' || d1.family_name AS driver_a_name,
            r2.driver_id AS driver_b_id,
            d2.given_name || ' ' || d2.family_name AS driver_b_name,
            COUNT(*) AS shared_starts
        FROM results r1
        JOIN results r2
            ON r1.race_id = r2.race_id
            AND r1.constructor_id = r2.constructor_id
            AND r1.driver_id < r2.driver_id
        JOIN races ra ON ra.race_id = r1.race_id
        JOIN constructors c ON c.constructor_id = r1.constructor_id
        JOIN drivers d1 ON d1.driver_id = r1.driver_id
        JOIN drivers d2 ON d2.driver_id = r2.driver_id
        WHERE ra.season = ?
          AND r1.dnf_category != 'dns'
          AND r2.dnf_category != 'dns'
    """
    params: list[object] = [season]
    if constructor_id is not None:
        pair_sql += " AND r1.constructor_id = ?"
        params.append(constructor_id)

    pair_sql += """
        GROUP BY ra.season, r1.constructor_id, r1.driver_id, r2.driver_id
        ORDER BY r1.constructor_id, shared_starts DESC
    """
    pairs = conn.execute(pair_sql, params).fetchall()

    comparisons: list[TeammateComparison] = []
    for (_, cid, cname, da_id, da_name, db_id, db_name, shared_starts) in pairs:
        # Shared race rows ordered by round
        race_rows = conn.execute(
            """
            SELECT
                ra.race_id,
                r1.position AS pos_a,
                r1.dnf_category AS dnf_a,
                r2.position AS pos_b,
                r2.dnf_category AS dnf_b,
                q1.position AS qpos_a,
                q1.best_ms AS qbest_a,
                q1.session_reached AS qsess_a,
                q2.position AS qpos_b,
                q2.best_ms AS qbest_b,
                q2.session_reached AS qsess_b
            FROM races ra
            JOIN results r1 ON r1.race_id = ra.race_id AND r1.driver_id = ? AND r1.constructor_id = ?
            JOIN results r2 ON r2.race_id = ra.race_id AND r2.driver_id = ? AND r2.constructor_id = ?
            LEFT JOIN qualifying q1 ON q1.race_id = ra.race_id AND q1.driver_id = ?
            LEFT JOIN qualifying q2 ON q2.race_id = ra.race_id AND q2.driver_id = ?
            WHERE ra.season = ?
              AND r1.dnf_category != 'dns'
              AND r2.dnf_category != 'dns'
            ORDER BY ra.round ASC
            """,
            (da_id, cid, db_id, cid, da_id, db_id, season),
        ).fetchall()

        wins_a = wins_b = poles_a = poles_b = podiums_a = podiums_b = 0
        quali_h2h_a = quali_h2h_b = race_h2h_a = race_h2h_b = 0
        mech_excluded = 0
        inc_included = 0
        race_pos_diffs: list[int] = []
        quali_pairs: list[tuple[str, int | None, str | None, int | None, str | None]] = []

        for (
            race_id,
            pos_a,
            dnf_a,
            pos_b,
            dnf_b,
            qpos_a,
            qbest_a,
            qsess_a,
            qpos_b,
            qbest_b,
            qsess_b,
        ) in race_rows:
            if pos_a == 1:
                wins_a += 1
            if pos_b == 1:
                wins_b += 1
            if pos_a in (1, 2, 3):
                podiums_a += 1
            if pos_b in (1, 2, 3):
                podiums_b += 1
            if qpos_a == 1:
                poles_a += 1
            if qpos_b == 1:
                poles_b += 1

            if qpos_a is not None and qpos_b is not None:
                if qpos_a < qpos_b:
                    quali_h2h_a += 1
                elif qpos_b < qpos_a:
                    quali_h2h_b += 1

            quali_pairs.append((race_id, qbest_a, qsess_a, qbest_b, qsess_b))

            # Finishing comparison rule: mechanical retirements and DSQs excluded;
            # incident retirements stay with cause marked uncertain.
            if dnf_a in ("mechanical", "dsq") or dnf_b in ("mechanical", "dsq"):
                mech_excluded += 1
                continue

            if dnf_a == "incident" or dnf_b == "incident":
                inc_included += 1

            if pos_a is not None and pos_b is not None:
                if pos_a < pos_b:
                    race_h2h_a += 1
                elif pos_b < pos_a:
                    race_h2h_b += 1
                race_pos_diffs.append(pos_a - pos_b)

        detailed_available = shared_starts >= MIN_SHARED_STARTS
        limits = [
            "Single-season intra-team comparison only; no cross-team or cross-era claims.",
            f"Detailed view requires at least {MIN_SHARED_STARTS} shared Grand Prix starts.",
            "Mechanical retirements are excluded from race finishing comparisons; incident retirements stay with cause uncertain.",
        ]
        if is_in_progress:
            limits.append(f"Season {season} is marked in progress.")

        if detailed_available:
            q_gap = _compute_qualifying_gap(quali_pairs)
            mean_pos_diff = (
                round(sum(race_pos_diffs) / len(race_pos_diffs), 3)
                if race_pos_diffs
                else None
            )
            status_msg = "OK"
            if q_gap and q_gap.stability_warning:
                limits.append(
                    "First-half and second-half qualifying gaps diverge; reported range has been widened."
                )
        else:
            q_gap = None
            mean_pos_diff = None
            status_msg = "Not enough data to compare"

        comparisons.append(
            TeammateComparison(
                season=season,
                era=era,
                is_in_progress=is_in_progress,
                constructor_id=cid,
                constructor_name=cname,
                driver_a_id=da_id,
                driver_a_name=da_name,
                driver_b_id=db_id,
                driver_b_name=db_name,
                shared_starts=shared_starts,
                wins_a=wins_a,
                wins_b=wins_b,
                poles_a=poles_a,
                poles_b=poles_b,
                podiums_a=podiums_a,
                podiums_b=podiums_b,
                quali_h2h_a=quali_h2h_a,
                quali_h2h_b=quali_h2h_b,
                race_h2h_a=race_h2h_a,
                race_h2h_b=race_h2h_b,
                mechanical_dnfs_excluded=mech_excluded,
                incident_retirements_included=inc_included,
                detailed_available=detailed_available,
                status_message=status_msg,
                qualifying_gap=q_gap,
                mean_race_pos_diff=mean_pos_diff,
                race_pos_races_used=len(race_pos_diffs),
                limits=limits,
            )
        )

    return comparisons
