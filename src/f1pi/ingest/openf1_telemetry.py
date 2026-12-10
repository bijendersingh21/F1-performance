"""On-demand OpenF1 car telemetry (car_data + location) and cached sector/speed-trap analysis."""

from __future__ import annotations

import json
import math
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from f1pi.ingest.openf1 import OPENF1_BASE_URL

REQUEST_DELAY_SEC = 0.12


def _parse_iso(dt_str: str) -> datetime:
    return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))


def _fetch_openf1_literal(endpoint: str, query_str: str) -> list[dict[str, Any]]:
    """Query OpenF1 preserving literal >= and <= operators."""
    url = f"{OPENF1_BASE_URL}/{endpoint}?{query_str}"
    backoff = 1.0
    with httpx.Client(headers={"User-Agent": "f1pi/1.0.0"}) as client:
        for attempt in range(4):
            time.sleep(REQUEST_DELAY_SEC)
            resp = client.get(url, timeout=20.0)
            if resp.status_code == 200:
                data = resp.json()
                return data if isinstance(data, list) else []
            if resp.status_code == 404:
                return []
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(backoff)
                backoff *= 2
                continue
            resp.raise_for_status()
    return []


def summarize_race_sectors_and_traps(
    laps_raw: list[dict[str, Any]], num_to_did: dict[int, str], drv_info: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Extract best sectors, speed traps, and fastest lap number per driver from cached laps.json."""
    by_drv: dict[int, dict[str, Any]] = {}
    for lp in laps_raw:
        dn = lp.get("driver_number")
        ln = lp.get("lap_number")
        if dn is None or ln is None:
            continue
        dn = int(dn)
        did = num_to_did.get(dn, str(dn))
        info = drv_info.get(did, {"code": str(dn), "name": str(dn), "color": "#9CA3AF"})
        bucket = by_drv.setdefault(
            dn,
            {
                "driver_number": dn,
                "driver_id": did,
                "code": info["code"],
                "driver_name": info["name"],
                "team_color": info["color"],
                "best_s1": None,
                "best_s2": None,
                "best_s3": None,
                "best_i1": None,
                "best_i2": None,
                "best_st": None,
                "fastest_lap_number": None,
                "fastest_lap_sec": None,
                "available_laps": [],
            },
        )
        if lp.get("date_start") and lp.get("lap_duration"):
            bucket["available_laps"].append(int(ln))
        for k, col in (("best_s1", "duration_sector_1"), ("best_s2", "duration_sector_2"), ("best_s3", "duration_sector_3")):
            val = lp.get(col)
            if val is not None and (bucket[k] is None or float(val) < bucket[k]):
                bucket[k] = round(float(val), 3)
        for k, col in (("best_i1", "i1_speed"), ("best_i2", "i2_speed"), ("best_st", "st_speed")):
            val = lp.get(col)
            if val is not None and (bucket[k] is None or int(val) > bucket[k]):
                bucket[k] = int(val)
        dur = lp.get("lap_duration")
        if dur is not None and not lp.get("is_pit_out_lap") and float(dur) > 0:
            if bucket["fastest_lap_sec"] is None or float(dur) < bucket["fastest_lap_sec"]:
                bucket["fastest_lap_sec"] = round(float(dur), 3)
                bucket["fastest_lap_number"] = int(ln)

    rows = list(by_drv.values())
    for r in rows:
        r["available_laps"].sort()
    rows.sort(key=lambda r: (r["fastest_lap_sec"] is None, r["fastest_lap_sec"] or 9999.0))
    return rows


def get_or_fetch_lap_telemetry(
    session_dir: Path,
    session_key: int,
    driver_number: int,
    lap_row: dict[str, Any],
) -> dict[str, Any]:
    """Return cached or freshly fetched car_data + location for one driver lap."""
    lap_num = int(lap_row["lap_number"])
    fname = f"drv_{driver_number}_lap_{lap_num}.json"
    cache_path = session_dir / "telemetry" / fname
    tmp_cache_path = Path(tempfile.gettempdir()) / "f1pi_telemetry" / str(session_key) / fname

    for candidate in (cache_path, tmp_cache_path):
        if candidate.exists():
            return json.loads(candidate.read_text(encoding="utf-8"))

    date_start_str = lap_row.get("date_start")
    lap_dur = lap_row.get("lap_duration")
    if not date_start_str or not lap_dur:
        return {"car_data": [], "location": []}

    t0 = _parse_iso(str(date_start_str))
    t1 = t0 + timedelta(seconds=float(lap_dur) + 0.5)
    s0 = t0.strftime("%Y-%m-%dT%H:%M:%S")
    s1 = t1.strftime("%Y-%m-%dT%H:%M:%S")
    q = f"session_key={session_key}&driver_number={driver_number}&date>={s0}&date<={s1}"

    car_data = _fetch_openf1_literal("car_data", q)
    location = _fetch_openf1_literal("location", q)

    payload = {
        "session_key": session_key,
        "driver_number": driver_number,
        "lap_number": lap_num,
        "lap_duration": float(lap_dur),
        "car_data": car_data,
        "location": location,
    }
    serialized = json.dumps(payload, separators=(",", ":"))
    for target in (cache_path, tmp_cache_path):
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(serialized, encoding="utf-8")
            break
        except OSError:
            continue
    return payload


def _interp_1d(xs: list[float], ys: list[float], target_x: float) -> float:
    if not xs:
        return 0.0
    if target_x <= xs[0]:
        return ys[0]
    if target_x >= xs[-1]:
        return ys[-1]
    # Binary search
    lo, hi = 0, len(xs) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if xs[mid] <= target_x:
            lo = mid
        else:
            hi = mid
    span = xs[hi] - xs[lo]
    if span <= 0:
        return ys[lo]
    frac = (target_x - xs[lo]) / span
    return ys[lo] + frac * (ys[hi] - ys[lo])


def build_distance_telemetry_trace(
    raw_lap: dict[str, Any], n_grid: int = 160
) -> dict[str, Any]:
    """Convert time-series car_data + location into distance-resampled channels & track coords."""
    car_data = sorted(
        [c for c in raw_lap.get("car_data", []) if c.get("date") and c.get("speed") is not None],
        key=lambda c: str(c["date"]),
    )
    if len(car_data) < 5:
        return {"total_distance_m": 0.0, "samples": [], "track_points": []}

    t0 = _parse_iso(str(car_data[0]["date"]))
    times: list[float] = []
    speeds: list[float] = []
    throttles: list[float] = []
    brakes: list[float] = []
    gears: list[float] = []
    rpms: list[float] = []
    drs_vals: list[float] = []
    dists: list[float] = [0.0]

    for idx, c in enumerate(car_data):
        t_sec = (_parse_iso(str(c["date"])) - t0).total_seconds()
        spd = float(c["speed"])
        times.append(t_sec)
        speeds.append(spd)
        throttles.append(float(c.get("throttle") or 0.0))
        brakes.append(100.0 if float(c.get("brake") or 0.0) > 0 else 0.0)
        gears.append(float(c.get("n_gear") or 0))
        rpms.append(float(c.get("rpm") or 0))
        drs_vals.append(1.0 if int(c.get("drs") or 0) >= 10 else 0.0)
        if idx > 0:
            dt = max(0.0, t_sec - times[idx - 1])
            avg_mps = ((spd + speeds[idx - 1]) * 0.5) / 3.6
            dists.append(dists[-1] + avg_mps * dt)

    total_dist = dists[-1]
    if total_dist <= 10.0:
        return {"total_distance_m": 0.0, "samples": [], "track_points": []}

    # Uniform distance grid (0..total_dist)
    step = total_dist / (n_grid - 1)
    samples = []
    for i in range(n_grid):
        d = i * step
        samples.append(
            {
                "dist_m": round(d, 1),
                "dist_pct": round((d / total_dist) * 100.0, 2),
                "time_sec": round(_interp_1d(dists, times, d), 4),
                "speed": round(_interp_1d(dists, speeds, d), 1),
                "throttle": round(_interp_1d(dists, throttles, d), 1),
                "brake": round(_interp_1d(dists, brakes, d), 0),
                "gear": int(round(_interp_1d(dists, gears, d))),
                "rpm": int(round(_interp_1d(dists, rpms, d))),
                "drs": 1 if _interp_1d(dists, drs_vals, d) >= 0.5 else 0,
            }
        )

    # Track map points with interpolated speed
    loc_rows = sorted(
        [l for l in raw_lap.get("location", []) if l.get("date") and l.get("x") is not None and l.get("y") is not None],
        key=lambda l: str(l["date"]),
    )
    track_points = []
    for l in loc_rows:
        lt = (_parse_iso(str(l["date"])) - t0).total_seconds()
        spd = _interp_1d(times, speeds, lt)
        track_points.append(
            {
                "x": float(l["x"]),
                "y": float(l["y"]),
                "speed": round(spd, 1),
            }
        )

    return {
        "total_distance_m": round(total_dist, 1),
        "lap_duration": raw_lap.get("lap_duration"),
        "samples": samples,
        "track_points": track_points,
    }
