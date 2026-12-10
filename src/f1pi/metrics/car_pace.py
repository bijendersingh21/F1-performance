"""Position-based Car Pace Score (per season & circuit, dry/wet split) and separate Reliability Score."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from f1pi.config import assert_single_era, get_era_for_season

MIXED_WEATHER_WEIGHT = 0.5
FLAGGED_RACE_DEFAULT_WEIGHT = 0.5


@dataclass(frozen=True)
class ConstructorPaceSummary:
    season: int
    era: str
    constructor_id: str
    constructor_name: str
    races_entered: int
    car_starts: int
    quali_pace_score: float | None  # Dry (1.0) + Mixed (0.5) weighted; Wet excluded
    race_pace_score: float | None   # Dry (1.0) + Mixed (0.5) weighted; Wet excluded
    wet_quali_pace_score: float | None
    wet_race_pace_score: float | None
    wet_races_count: int
    mechanical_dnfs: int
    reliability_rate: float | None  # 1 - mechanical_dnfs / car_starts
    limits: list[str]


@dataclass(frozen=True)
class CircuitConstructorPace:
    season: int
    era: str
    circuit_id: str
    circuit_name: str
    weather_condition: str
    constructor_id: str
    constructor_name: str
    quali_pace_score: float | None
    race_pace_score: float | None
    car_starts: int
    mechanical_dnfs: int


def _pos_score(mean_pos: float, field_size: int) -> float:
    if field_size <= 1:
        return 1.0
    score = 1.0 - ((mean_pos - 1.0) / (field_size - 1.0))
    return max(0.0, min(1.0, score))


def _weighted_mean(pairs: list[tuple[float, float]]) -> float | None:
    total_w = sum(w for _, w in pairs)
    if total_w <= 0:
        return None
    return sum(v * w for v, w in pairs) / total_w


def compute_car_pace(
    conn: sqlite3.Connection,
    seasons: list[int],
    include_flagged: bool = True,
    flagged_weight: float = FLAGGED_RACE_DEFAULT_WEIGHT,
) -> list[ConstructorPaceSummary]:
    """Compute position-based car pace (dry/mixed weighted, wet separate) & reliability inside one era."""
    era = assert_single_era(seasons)
    placeholders = ",".join("?" for _ in seasons)

    race_meta = {
        r[0]: (r[1], r[2], bool(r[3]))
        for r in conn.execute(
            f"""
            SELECT race_id, season, weather_condition, flagged_unequal_or_orders
            FROM races
            WHERE season IN ({placeholders})
            """,
            seasons,
        ).fetchall()
    }

    field_by_race = {
        r[0]: r[1]
        for r in conn.execute(
            f"""
            SELECT r.race_id, COUNT(CASE WHEN r.dnf_category != 'dns' THEN 1 END) AS starters
            FROM results r
            JOIN races ra ON ra.race_id = r.race_id
            WHERE ra.season IN ({placeholders})
            GROUP BY r.race_id
            """,
            seasons,
        ).fetchall()
        if r[1] > 1
    }

    qfield_by_race = {
        r[0]: r[1]
        for r in conn.execute(
            f"""
            SELECT q.race_id, COUNT(*) AS q_entries
            FROM qualifying q
            JOIN races ra ON ra.race_id = q.race_id
            WHERE ra.season IN ({placeholders}) AND q.position IS NOT NULL
            GROUP BY q.race_id
            """,
            seasons,
        ).fetchall()
        if r[1] > 1
    }

    res_rows = conn.execute(
        f"""
        SELECT ra.season, r.race_id, r.constructor_id, c.name, r.position, r.dnf_category
        FROM results r
        JOIN races ra ON ra.race_id = r.race_id
        JOIN constructors c ON c.constructor_id = r.constructor_id
        WHERE ra.season IN ({placeholders}) AND r.dnf_category != 'dns'
        """,
        seasons,
    ).fetchall()

    qual_rows = conn.execute(
        f"""
        SELECT ra.season, q.race_id, q.constructor_id, q.position
        FROM qualifying q
        JOIN races ra ON ra.race_id = q.race_id
        WHERE ra.season IN ({placeholders}) AND q.position IS NOT NULL
        """,
        seasons,
    ).fetchall()

    team_names: dict[tuple[int, str], str] = {}
    race_pos_by_team_race: dict[tuple[int, str], dict[str, list[int]]] = {}
    quali_pos_by_team_race: dict[tuple[int, str], dict[str, list[int]]] = {}
    starts_count: dict[tuple[int, str], int] = {}
    mech_dnfs_count: dict[tuple[int, str], int] = {}
    races_entered: dict[tuple[int, str], set[str]] = {}

    for season, race_id, cid, cname, pos, dnf_cat in res_rows:
        _, _, is_flagged = race_meta[race_id]
        if is_flagged and not include_flagged:
            continue
        key = (season, cid)
        team_names[key] = cname
        starts_count[key] = starts_count.get(key, 0) + 1
        races_entered.setdefault(key, set()).add(race_id)
        if dnf_cat == "mechanical":
            mech_dnfs_count[key] = mech_dnfs_count.get(key, 0) + 1
            continue
        if dnf_cat != "dsq" and pos is not None:
            race_pos_by_team_race.setdefault(key, {}).setdefault(race_id, []).append(pos)

    for season, race_id, cid, qpos in qual_rows:
        _, _, is_flagged = race_meta[race_id]
        if is_flagged and not include_flagged:
            continue
        key = (season, cid)
        quali_pos_by_team_race.setdefault(key, {}).setdefault(race_id, []).append(qpos)

    summaries: list[ConstructorPaceSummary] = []
    for key in sorted(team_names.keys()):
        season, cid = key
        dry_r_scores: list[tuple[float, float]] = []
        wet_r_scores: list[float] = []
        wet_race_ids: set[str] = set()

        for race_id, positions in race_pos_by_team_race.get(key, {}).items():
            n_cars = field_by_race.get(race_id)
            if not n_cars or not positions:
                continue
            score = _pos_score(sum(positions) / len(positions), n_cars)
            _, weather, is_flagged = race_meta[race_id]
            flag_w = flagged_weight if is_flagged else 1.0
            if weather == "wet":
                wet_r_scores.append(score)
                wet_race_ids.add(race_id)
            elif weather == "mixed":
                dry_r_scores.append((score, MIXED_WEATHER_WEIGHT * flag_w))
            else:
                dry_r_scores.append((score, 1.0 * flag_w))

        dry_q_scores: list[tuple[float, float]] = []
        wet_q_scores: list[float] = []
        for race_id, positions in quali_pos_by_team_race.get(key, {}).items():
            n_cars = qfield_by_race.get(race_id)
            if not n_cars or not positions:
                continue
            score = _pos_score(sum(positions) / len(positions), n_cars)
            _, weather, is_flagged = race_meta[race_id]
            flag_w = flagged_weight if is_flagged else 1.0
            if weather == "wet":
                wet_q_scores.append(score)
                wet_race_ids.add(race_id)
            elif weather == "mixed":
                dry_q_scores.append((score, MIXED_WEATHER_WEIGHT * flag_w))
            else:
                dry_q_scores.append((score, 1.0 * flag_w))

        starts = starts_count.get(key, 0)
        mech_dnfs = mech_dnfs_count.get(key, 0)
        rel = round(1.0 - (mech_dnfs / starts), 4) if starts > 0 else None
        r_pace = _weighted_mean(dry_r_scores)
        q_pace = _weighted_mean(dry_q_scores)

        summaries.append(
            ConstructorPaceSummary(
                season=season,
                era=get_era_for_season(season),
                constructor_id=cid,
                constructor_name=team_names[key],
                races_entered=len(races_entered.get(key, set())),
                car_starts=starts,
                quali_pace_score=round(q_pace, 4) if q_pace is not None else None,
                race_pace_score=round(r_pace, 4) if r_pace is not None else None,
                wet_quali_pace_score=round(sum(wet_q_scores) / len(wet_q_scores), 4) if wet_q_scores else None,
                wet_race_pace_score=round(sum(wet_r_scores) / len(wet_r_scores), 4) if wet_r_scores else None,
                wet_races_count=len(wet_race_ids),
                mechanical_dnfs=mech_dnfs,
                reliability_rate=rel,
                limits=[
                    f"Era-isolated ({era}). Positions hide the size of time gaps.",
                    "Dry sessions feed main score (weight 1.0); mixed sessions get lower weight (0.5); wet sessions shown separately.",
                    "Mechanical retirements are excluded from race pace and tracked separately in reliability.",
                ],
            )
        )

    summaries.sort(
        key=lambda x: (x.season, -(x.race_pace_score or 0.0), -(x.quali_pace_score or 0.0))
    )
    return summaries


def compute_car_pace_by_circuit(
    conn: sqlite3.Connection,
    seasons: list[int],
    circuit_id: str | None = None,
) -> list[CircuitConstructorPace]:
    """Per-circuit and per-season car pace score inside one regulation era."""
    era = assert_single_era(seasons)
    placeholders = ",".join("?" for _ in seasons)
    circuit_filter = " AND ra.circuit_id = ?" if circuit_id else ""
    params: list[object] = list(seasons) + ([circuit_id] if circuit_id else [])

    rows = conn.execute(
        f"""
        WITH race_fields AS (
            SELECT race_id, COUNT(CASE WHEN dnf_category != 'dns' THEN 1 END) AS n_starters
            FROM results
            GROUP BY race_id
        ),
        q_fields AS (
            SELECT race_id, COUNT(CASE WHEN position IS NOT NULL THEN 1 END) AS n_quali
            FROM qualifying
            GROUP BY race_id
        )
        SELECT
            ra.season,
            ra.circuit_id,
            ci.name AS circuit_name,
            ra.weather_condition,
            r.constructor_id,
            co.name AS constructor_name,
            AVG(CASE WHEN r.dnf_category NOT IN ('dns', 'mechanical', 'dsq') AND r.position IS NOT NULL THEN r.position END) AS avg_rpos,
            MAX(rf.n_starters) AS n_starters,
            AVG(CASE WHEN q.position IS NOT NULL THEN q.position END) AS avg_qpos,
            MAX(qf.n_quali) AS n_quali,
            COUNT(CASE WHEN r.dnf_category != 'dns' THEN 1 END) AS starts,
            SUM(CASE WHEN r.dnf_category = 'mechanical' THEN 1 ELSE 0 END) AS mech_dnfs
        FROM results r
        JOIN races ra ON ra.race_id = r.race_id
        JOIN circuits ci ON ci.circuit_id = ra.circuit_id
        JOIN constructors co ON co.constructor_id = r.constructor_id
        LEFT JOIN qualifying q ON q.race_id = r.race_id AND q.driver_id = r.driver_id
        LEFT JOIN race_fields rf ON rf.race_id = ra.race_id
        LEFT JOIN q_fields qf ON qf.race_id = ra.race_id
        WHERE ra.season IN ({placeholders}) {circuit_filter}
        GROUP BY ra.race_id, r.constructor_id
        ORDER BY ra.season, ra.round, avg_rpos ASC
        """,
        params,
    ).fetchall()

    out: list[CircuitConstructorPace] = []
    for (s, cid_circ, cname_circ, weather, cid, cname, avg_r, n_r, avg_q, n_q, starts, mech) in rows:
        out.append(
            CircuitConstructorPace(
                season=s,
                era=era,
                circuit_id=cid_circ,
                circuit_name=cname_circ,
                weather_condition=weather,
                constructor_id=cid,
                constructor_name=cname,
                quali_pace_score=round(_pos_score(avg_q, n_q), 4) if (avg_q and n_q and n_q > 1) else None,
                race_pace_score=round(_pos_score(avg_r, n_r), 4) if (avg_r and n_r and n_r > 1) else None,
                car_starts=starts,
                mechanical_dnfs=mech,
            )
        )
    return out
