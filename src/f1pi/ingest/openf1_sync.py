"""Sync cached OpenF1 session data into SQLite (weather, pit_stops, lap_times, overtakes)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from f1pi.ingest.openf1 import RAW_OPENF1_DIR
from f1pi.metrics.overtakes import compute_overtake_metrics


def _load_openf1_file(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        return payload.get("data") or payload.get("sessions") or []
    return payload if isinstance(payload, list) else []


def classify_race_weather(
    weather_rows: list[dict[str, Any]], stint_rows: list[dict[str, Any]]
) -> str:
    """Classify a race into 'dry', 'wet', 'mixed', or 'unknown'."""
    if not weather_rows and not stint_rows:
        return "unknown"

    wet_compounds = {"INTERMEDIATE", "WET"}
    stint_compounds = [str(s.get("compound") or "").upper() for s in stint_rows if s.get("compound")]
    wet_stints = sum(1 for c in stint_compounds if c in wet_compounds)
    wet_stint_ratio = (wet_stints / len(stint_compounds)) if stint_compounds else 0.0

    rain_samples = [int(w.get("rainfall") or 0) for w in weather_rows if w.get("rainfall") is not None]
    rain_ratio = (sum(1 for r in rain_samples if r > 0) / len(rain_samples)) if rain_samples else 0.0

    if wet_stint_ratio >= 0.6 or rain_ratio >= 0.6:
        return "wet"
    if wet_stints > 0 or rain_ratio > 0.0:
        return "mixed"
    return "dry"


def _match_race_id(
    conn: sqlite3.Connection, year: int, session: dict[str, Any]
) -> str | None:
    """Match an OpenF1 Race session to a Jolpica race_id in SQLite."""
    date_str = str(session.get("date_start") or "")[:10]
    if not date_str:
        return None
    row = conn.execute(
        """
        SELECT race_id FROM races
        WHERE season = ? AND ABS(julianday(race_date) - julianday(?)) <= 1.0
        ORDER BY ABS(julianday(race_date) - julianday(?)) ASC
        LIMIT 1
        """,
        (year, date_str, date_str),
    ).fetchone()
    return row[0] if row else None


def _build_driver_number_map(
    conn: sqlite3.Connection, race_id: str, openf1_drivers: list[dict[str, Any]]
) -> dict[int, str]:
    """Map OpenF1 driver_number -> canonical driver_id using race results + driver metadata."""
    # 1. Direct match from car_number in results for this race
    car_map: dict[int, str] = {}
    for did, car_num in conn.execute(
        "SELECT driver_id, car_number FROM results WHERE race_id = ? AND car_number IS NOT NULL",
        (race_id,),
    ).fetchall():
        car_map[int(car_num)] = did

    # 2. Fallback / verify by driver code or last name
    code_map: dict[str, str] = {}
    name_map: dict[str, str] = {}
    for did, code, fam in conn.execute(
        "SELECT driver_id, code, family_name FROM drivers"
    ).fetchall():
        if code:
            code_map[code.upper()] = did
        if fam:
            name_map[fam.lower()] = did

    resolved: dict[int, str] = {}
    for drv in openf1_drivers:
        dn = drv.get("driver_number")
        if dn is None:
            continue
        dn = int(dn)
        if dn in car_map:
            resolved[dn] = car_map[dn]
            continue
        acronym = str(drv.get("name_acronym") or "").upper()
        last = str(drv.get("last_name") or "").lower()
        if acronym in code_map:
            resolved[dn] = code_map[acronym]
        elif last in name_map:
            resolved[dn] = name_map[last]

    return resolved


def sync_openf1_to_db(
    conn: sqlite3.Connection,
    raw_root: Path = RAW_OPENF1_DIR,
    opportunity_threshold_sec: float | None = None,
) -> dict[str, int]:
    """Ingest cached OpenF1 weather, pit_stops, lap_times, and overtakes into SQLite."""
    stats = {"sessions_synced": 0, "weather_updated": 0, "pit_stops_added": 0, "lap_times_added": 0, "overtakes_added": 0}
    if not raw_root.exists():
        return stats

    for year_dir in sorted(raw_root.iterdir()):
        if not year_dir.is_dir() or not year_dir.name.isdigit():
            continue
        year = int(year_dir.name)
        sessions = _load_openf1_file(year_dir / "sessions.json")
        sess_by_key = {int(s["session_key"]): s for s in sessions if s.get("session_key")}

        for sess_dir in sorted(year_dir.iterdir()):
            if not sess_dir.is_dir() or not sess_dir.name.isdigit():
                continue
            sk = int(sess_dir.name)
            sess_meta = sess_by_key.get(sk)
            if not sess_meta:
                continue
            race_id = _match_race_id(conn, year, sess_meta)
            if not race_id:
                continue

            stats["sessions_synced"] += 1
            openf1_drivers = _load_openf1_file(sess_dir / "drivers.json")
            drv_map = _build_driver_number_map(conn, race_id, openf1_drivers)
            for dn, did in drv_map.items():
                conn.execute(
                    "INSERT OR IGNORE INTO driver_source_map (source, source_driver_id, driver_id) VALUES ('openf1', ?, ?)",
                    (str(dn), did),
                )

            # 1. Weather classification
            weather_rows = _load_openf1_file(sess_dir / "weather.json")
            stint_rows = _load_openf1_file(sess_dir / "stints.json")
            w_cond = classify_race_weather(weather_rows, stint_rows)
            if w_cond != "unknown":
                conn.execute(
                    "UPDATE races SET weather_condition = ? WHERE race_id = ?",
                    (w_cond, race_id),
                )
                stats["weather_updated"] += 1

            # 2. Pit stops (lane_duration in ms)
            pit_rows = _load_openf1_file(sess_dir / "pit.json")
            stop_counter: dict[str, int] = {}
            for p in sorted(pit_rows, key=lambda x: (int(x.get("driver_number") or 0), int(x.get("lap_number") or 0))):
                dn = p.get("driver_number")
                ln = p.get("lap_number")
                if dn is None or ln is None or int(dn) not in drv_map:
                    continue
                did = drv_map[int(dn)]
                stop_counter[did] = stop_counter.get(did, 0) + 1
                dur_sec = p.get("lane_duration") or p.get("pit_duration")
                dur_ms = int(round(float(dur_sec) * 1000)) if dur_sec is not None else None
                conn.execute(
                    """
                    INSERT OR REPLACE INTO pit_stops (race_id, driver_id, stop_number, lap, time_of_day, duration_ms)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (race_id, did, stop_counter[did], int(ln), p.get("date"), dur_ms),
                )
                stats["pit_stops_added"] += 1

            # 3. Lap times
            lap_rows = _load_openf1_file(sess_dir / "laps.json")
            for lp in lap_rows:
                dn = lp.get("driver_number")
                ln = lp.get("lap_number")
                dur = lp.get("lap_duration")
                if dn is None or ln is None or int(dn) not in drv_map:
                    continue
                did = drv_map[int(dn)]
                dur_ms = int(round(float(dur) * 1000)) if dur is not None else None
                conn.execute(
                    """
                    INSERT OR REPLACE INTO lap_times (race_id, driver_id, lap, position, time_ms)
                    VALUES (?, ?, ?, NULL, ?)
                    """,
                    (race_id, did, int(ln), dur_ms),
                )
                stats["lap_times_added"] += 1

            # 4. Overtakes
            ov_rows = _load_openf1_file(sess_dir / "overtakes.json")
            iv_rows = _load_openf1_file(sess_dir / "intervals.json")
            if ov_rows:
                ov_summary = compute_overtake_metrics(
                    ov_rows,
                    iv_rows,
                    pit=pit_rows,
                    opportunity_threshold_sec=opportunity_threshold_sec,
                )
                for ds in ov_summary.driver_stats:
                    did = drv_map.get(ds.driver_number)
                    if not did:
                        continue
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO overtakes (
                            race_id, driver_id, source, completed_overtakes,
                            opportunities_count, close_attempts_count, threshold_sec
                        )
                        VALUES (?, ?, 'openf1', ?, ?, ?, ?)
                        """,
                        (
                            race_id,
                            did,
                            ds.completed_overtakes,
                            ds.opportunities_count if iv_rows else None,
                            ds.close_attempts_count if iv_rows else None,
                            ov_summary.calibrated_threshold_sec,
                        ),
                    )
                    stats["overtakes_added"] += 1

    conn.commit()
    return stats
