"""Production API service layer transforming f1pi metrics & OpenF1 data into UI payloads."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from functools import lru_cache
from typing import Any

from f1pi.api.deps import load_openf1_endpoint, load_openf1_sessions_index
from f1pi.config import (
    DATA_DIR,
    ERAS,
    IN_PROGRESS_SEASONS,
    MIN_SHARED_STARTS,
    START_YEAR,
    assert_single_era,
    get_era_for_season,
)
from f1pi.ingest.openf1_sync import _build_driver_number_map
from f1pi.ingest.openf1_telemetry import (
    build_distance_telemetry_trace,
    get_or_fetch_lap_telemetry,
    summarize_race_sectors_and_traps,
)
from f1pi.metrics.car_pace import compute_car_pace, compute_car_pace_by_circuit
from f1pi.metrics.driver_components import get_driver_component_profile
from f1pi.metrics.explorer import (
    get_cross_team_results_ranking,
    list_circuits,
    list_races,
    list_seasons,
)
from f1pi.metrics.h2h import compare_head_to_head, get_top_two_head_to_head
from f1pi.metrics.overtakes import compare_teammate_overtakes, compute_overtake_metrics
from f1pi.metrics.pitstops import compute_pit_stop_metrics
from f1pi.metrics.points import get_driver_season_points
from f1pi.metrics.power_units import compute_power_unit_table
from f1pi.metrics.season_comparison import compare_seasons_report
from f1pi.metrics.teammates import compare_teammates
from f1pi.metrics.tyres import analyze_stint_tyre_trajectory

TEAM_COLORS: dict[str, str] = {
    "red_bull": "#3671C6",
    "ferrari": "#E80020",
    "mercedes": "#27F4D2",
    "mclaren": "#FF8000",
    "aston_martin": "#229971",
    "alpine": "#0093CC",
    "williams": "#64C4FF",
    "haas": "#B6BABD",
    "rb": "#6692FF",
    "alphatauri": "#5E8FAA",
    "sauber": "#52E252",
    "alfa": "#C92D4B",
    "audi": "#F50537",
    "cadillac": "#C9A84C",
}


def get_team_color(constructor_id: str) -> str:
    return TEAM_COLORS.get(constructor_id, "#9CA3AF")


def format_ms(ms: int | None) -> str | None:
    if ms is None:
        return None
    total_sec = ms / 1000.0
    mins = int(total_sec // 60)
    rem = total_sec - mins * 60
    if mins > 0:
        return f"{mins}:{rem:06.3f}"
    return f"{rem:.3f}s"


def _driver_code_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        "SELECT driver_id, code, given_name, family_name, nationality FROM drivers"
    ).fetchall()
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        code = r["code"] or r["family_name"][:3].upper()
        out[r["driver_id"]] = {
            "driver_id": r["driver_id"],
            "code": code,
            "name": f"{r['given_name']} {r['family_name']}",
            "nationality": r["nationality"],
        }
    return out


def get_home_payload(conn: sqlite3.Connection, season: int) -> dict[str, Any]:
    era = get_era_for_season(season)
    seasons_list = [asdict(s) for s in list_seasons(conn)]
    season_meta = next((s for s in seasons_list if s["season"] == season), None)
    races = list_races(conn, season)
    last_race = races[-1] if races else None

    last_race_detail: dict[str, Any] | None = None
    quali_grid_race: list[dict[str, Any]] = []
    if last_race:
        podium_rows = conn.execute(
            """
            SELECT r.position, r.driver_id, COALESCE(d.code, SUBSTR(UPPER(d.family_name),1,3)) AS code,
                   d.given_name || ' ' || d.family_name AS name, r.constructor_id, c.name AS team,
                   r.time_millis, r.status, r.fastest_lap_rank, r.fastest_lap_time_ms
            FROM results r
            JOIN drivers d ON d.driver_id = r.driver_id
            JOIN constructors c ON c.constructor_id = r.constructor_id
            WHERE r.race_id = ?
            ORDER BY COALESCE(r.position, 999) ASC
            """,
            (last_race.race_id,),
        ).fetchall()
        fl_row = next((r for r in podium_rows if r["fastest_lap_rank"] == 1), None)
        winner_ms = podium_rows[0]["time_millis"] if podium_rows else None

        podium = []
        for r in podium_rows[:3]:
            gap_str = None
            if r["position"] == 1 and r["time_millis"]:
                gap_str = format_ms(r["time_millis"])
            elif r["time_millis"] and winner_ms:
                gap_str = f"+{(r['time_millis'] - winner_ms) / 1000.0:.3f}s"
            else:
                gap_str = r["status"]
            podium.append(
                {
                    "position": r["position"],
                    "driver_id": r["driver_id"],
                    "code": r["code"],
                    "driver_name": r["name"],
                    "constructor_id": r["constructor_id"],
                    "constructor_name": r["team"],
                    "team_color": get_team_color(r["constructor_id"]),
                    "gap_or_time": gap_str,
                }
            )

        last_race_detail = {
            **asdict(last_race),
            "podium": podium,
            "fastest_lap": {
                "driver_name": fl_row["name"],
                "time": format_ms(fl_row["fastest_lap_time_ms"]),
            }
            if fl_row
            else None,
        }

        qgr_rows = conn.execute(
            """
            SELECT r.driver_id, COALESCE(d.code, SUBSTR(UPPER(d.family_name),1,3)) AS code,
                   d.given_name || ' ' || d.family_name AS name, r.constructor_id,
                   q.position AS quali_pos, r.grid AS grid_pos, r.position AS race_pos,
                   r.dnf_category, r.status
            FROM results r
            JOIN drivers d ON d.driver_id = r.driver_id
            LEFT JOIN qualifying q ON q.race_id = r.race_id AND q.driver_id = r.driver_id
            WHERE r.race_id = ? AND r.dnf_category != 'dns'
            ORDER BY COALESCE(q.position, r.grid, 99) ASC
            """,
            (last_race.race_id,),
        ).fetchall()
        for r in qgr_rows:
            g = r["grid_pos"] if (r["grid_pos"] and r["grid_pos"] > 0) else r["quali_pos"]
            rp = r["race_pos"]
            delta = (g - rp) if (g is not None and rp is not None and r["dnf_category"] == "finished") else None
            quali_grid_race.append(
                {
                    "driver_id": r["driver_id"],
                    "code": r["code"],
                    "driver_name": r["name"],
                    "constructor_id": r["constructor_id"],
                    "team_color": get_team_color(r["constructor_id"]),
                    "quali_pos": r["quali_pos"],
                    "grid_pos": g,
                    "race_pos": rp,
                    "dnf_category": r["dnf_category"],
                    "status": r["status"],
                    "delta_grid_to_race": delta,
                }
            )

    # Top 5 drivers (GP standings)
    standings_data = get_standings_payload(conn, season)
    top_drivers = standings_data["drivers"][:5]
    top_constructors = standings_data["constructors"][:5]
    car_pace = [asdict(c) for c in compute_car_pace(conn, [season])][:5]
    teammates = [asdict(t) for t in compare_teammates(conn, season) if t.detailed_available][:4]

    return {
        "season": season,
        "era": era,
        "is_in_progress": season in IN_PROGRESS_SEASONS,
        "coverage": f"{START_YEAR}-2026 (Era: {era})",
        "season_meta": season_meta,
        "last_race": last_race_detail,
        "quali_grid_race": quali_grid_race,
        "top_drivers": top_drivers,
        "top_constructors": top_constructors,
        "top_car_pace": car_pace,
        "featured_teammates": teammates,
        "limits": [
            "Descriptive historical analysis only — no race predictions or overall driver skill scores.",
            "Sprint sessions are excluded from Grand Prix points and results.",
            "Numbers are never compared across regulation eras (2022-2025 vs 2026).",
        ],
    }


def get_standings_payload(conn: sqlite3.Connection, season: int) -> dict[str, Any]:
    era = get_era_for_season(season)
    pts_rows = get_driver_season_points(conn, season)
    d_meta = _driver_code_map(conn)

    # Primary constructor per driver in season
    primary_team_rows = conn.execute(
        """
        SELECT r.driver_id, r.constructor_id, c.name, COUNT(*) AS cnt
        FROM results r
        JOIN races ra ON ra.race_id = r.race_id
        JOIN constructors c ON c.constructor_id = r.constructor_id
        WHERE ra.season = ?
        GROUP BY r.driver_id, r.constructor_id
        ORDER BY cnt DESC
        """,
        (season,),
    ).fetchall()
    team_by_driver: dict[str, tuple[str, str]] = {}
    for r in primary_team_rows:
        if r["driver_id"] not in team_by_driver:
            team_by_driver[r["driver_id"]] = (r["constructor_id"], r["name"])

    # Round-by-round GP points per driver
    rounds = conn.execute(
        "SELECT race_id, round, race_name, circuit_id FROM races WHERE season = ? ORDER BY round ASC",
        (season,),
    ).fetchall()
    round_list = [
        {"race_id": r["race_id"], "round": r["round"], "race_name": r["race_name"], "circuit_id": r["circuit_id"]}
        for r in rounds
    ]

    rr_rows = conn.execute(
        """
        SELECT ra.round, r.driver_id, r.constructor_id, r.points, r.position, r.dnf_category, r.cause_uncertain, r.status
        FROM results r
        JOIN races ra ON ra.race_id = r.race_id
        WHERE ra.season = ?
        ORDER BY ra.round ASC
        """,
        (season,),
    ).fetchall()

    drv_round_pts: dict[str, dict[int, float]] = {}
    con_round_pts: dict[str, dict[int, float]] = {}
    matrix_cells: dict[tuple[str, int], dict[str, Any]] = {}
    for r in rr_rows:
        rnd = int(r["round"])
        did = r["driver_id"]
        cid = r["constructor_id"]
        pts = float(r["points"])
        drv_round_pts.setdefault(did, {})[rnd] = drv_round_pts.get(did, {}).get(rnd, 0.0) + pts
        con_round_pts.setdefault(cid, {})[rnd] = con_round_pts.get(cid, {}).get(rnd, 0.0) + pts
        matrix_cells[(did, rnd)] = {
            "position": r["position"],
            "points": pts,
            "dnf_category": r["dnf_category"],
            "cause_uncertain": bool(r["cause_uncertain"]),
            "status": r["status"],
        }

    leader_pts = pts_rows[0].gp_points if pts_rows else 0.0
    drivers_out = []
    for idx, r in enumerate(pts_rows):
        cid, cname = team_by_driver.get(r.driver_id, ("", "Unknown"))
        cum = 0.0
        progression = []
        for rnd_info in round_list:
            rnd = rnd_info["round"]
            cum += drv_round_pts.get(r.driver_id, {}).get(rnd, 0.0)
            progression.append({"round": rnd, "points": round(cum, 2)})
        drivers_out.append(
            {
                "rank": idx + 1,
                "driver_id": r.driver_id,
                "code": d_meta.get(r.driver_id, {}).get("code", r.driver_id[:3].upper()),
                "driver_name": r.driver_name,
                "nationality": d_meta.get(r.driver_id, {}).get("nationality"),
                "constructor_id": cid,
                "constructor_name": cname,
                "team_color": get_team_color(cid),
                "starts": r.starts,
                "wins": r.wins,
                "podiums": r.podiums,
                "poles": r.poles,
                "gp_points": r.gp_points,
                "normalised_points": r.normalised_points,
                "sprint_points_excluded": r.sprint_points_excluded,
                "official_points": r.official_points,
                "gap_to_leader": round(leader_pts - r.gp_points, 2),
                "progression": progression,
            }
        )

    # Constructors GP standings (each constructor_id separate)
    con_rows = conn.execute(
        """
        SELECT
            r.constructor_id,
            c.name,
            COALESCE(es.supplier_name, 'Unknown') AS supplier_name,
            SUM(r.points) AS gp_points,
            SUM(r.normalised_points) AS norm_points,
            SUM(CASE WHEN r.position = 1 THEN 1 ELSE 0 END) AS wins,
            SUM(CASE WHEN r.position IN (1,2,3) THEN 1 ELSE 0 END) AS podiums,
            COUNT(CASE WHEN r.dnf_category != 'dns' THEN 1 END) AS starts
        FROM results r
        JOIN races ra ON ra.race_id = r.race_id
        JOIN constructors c ON c.constructor_id = r.constructor_id
        LEFT JOIN engine_supplier es ON es.season = ra.season AND es.constructor_id = r.constructor_id
        WHERE ra.season = ?
        GROUP BY r.constructor_id
        ORDER BY gp_points DESC, wins DESC, c.name ASC
        """,
        (season,),
    ).fetchall()

    drv_by_con: dict[str, list[dict[str, Any]]] = {}
    for d in drivers_out:
        if d["constructor_id"]:
            drv_by_con.setdefault(d["constructor_id"], []).append(
                {"driver_id": d["driver_id"], "code": d["code"], "driver_name": d["driver_name"], "gp_points": d["gp_points"]}
            )

    con_leader = float(con_rows[0]["gp_points"]) if con_rows else 0.0
    constructors_out = []
    for idx, c in enumerate(con_rows):
        cid = c["constructor_id"]
        cum = 0.0
        progression = []
        for rnd_info in round_list:
            rnd = rnd_info["round"]
            cum += con_round_pts.get(cid, {}).get(rnd, 0.0)
            progression.append({"round": rnd, "points": round(cum, 2)})
        pts_val = round(float(c["gp_points"]), 2)
        constructors_out.append(
            {
                "rank": idx + 1,
                "constructor_id": cid,
                "constructor_name": c["name"],
                "team_color": get_team_color(cid),
                "supplier_name": c["supplier_name"],
                "starts": c["starts"],
                "wins": c["wins"],
                "podiums": c["podiums"],
                "gp_points": pts_val,
                "normalised_points": round(float(c["norm_points"]), 4),
                "gap_to_leader": round(con_leader - pts_val, 2),
                "drivers": drv_by_con.get(cid, [])[:3],
                "progression": progression,
            }
        )

    # Reliability matrix
    reliability_rows = []
    total_dnfs = 0
    for d in drivers_out:
        did = d["driver_id"]
        cells = []
        dnfs = mech = inc = other = 0
        for rnd_info in round_list:
            cell = matrix_cells.get((did, rnd_info["round"]))
            if cell and cell["dnf_category"] in ("mechanical", "incident", "other", "dsq"):
                dnfs += 1
                total_dnfs += 1
                if cell["dnf_category"] == "mechanical":
                    mech += 1
                elif cell["dnf_category"] == "incident":
                    inc += 1
                else:
                    other += 1
            cells.append({"round": rnd_info["round"], "cell": cell})
        reliability_rows.append(
            {
                "driver_id": did,
                "code": d["code"],
                "driver_name": d["driver_name"],
                "constructor_id": d["constructor_id"],
                "team_color": d["team_color"],
                "starts": d["starts"],
                "dnfs": dnfs,
                "mechanical_dnfs": mech,
                "incident_dnfs": inc,
                "other_dnfs": other,
                "rounds": cells,
            }
        )

    return {
        "season": season,
        "era": era,
        "is_in_progress": season in IN_PROGRESS_SEASONS,
        "rounds": round_list,
        "drivers": drivers_out,
        "constructors": constructors_out,
        "reliability": {
            "total_retirements": total_dnfs,
            "races_count": len(round_list),
            "rows": reliability_rows,
        },
        "limits": [
            "Grand Prix results only — Sprint session points are excluded (official FIA totals shown for reference).",
            "Each team name is its own entry; no merging across rebrands.",
        ],
    }


def get_teammates_payload(conn: sqlite3.Connection, season: int) -> dict[str, Any]:
    era = get_era_for_season(season)
    comparisons = compare_teammates(conn, season)
    enriched = []
    for comp in comparisons:
        rows = conn.execute(
            """
            SELECT
                ra.race_id, ra.round, ra.race_name,
                q1.position AS qpos_a, q1.best_ms AS qbest_a, q1.session_reached AS qsess_a,
                q2.position AS qpos_b, q2.best_ms AS qbest_b, q2.session_reached AS qsess_b,
                r1.position AS rpos_a, r1.dnf_category AS dnf_a, r1.status AS stat_a,
                r2.position AS rpos_b, r2.dnf_category AS dnf_b, r2.status AS stat_b
            FROM races ra
            JOIN results r1 ON r1.race_id = ra.race_id AND r1.driver_id = ? AND r1.constructor_id = ?
            JOIN results r2 ON r2.race_id = ra.race_id AND r2.driver_id = ? AND r2.constructor_id = ?
            LEFT JOIN qualifying q1 ON q1.race_id = ra.race_id AND q1.driver_id = ?
            LEFT JOIN qualifying q2 ON q2.race_id = ra.race_id AND q2.driver_id = ?
            WHERE ra.season = ? AND r1.dnf_category != 'dns' AND r2.dnf_category != 'dns'
            ORDER BY ra.round ASC
            """,
            (
                comp.driver_a_id,
                comp.constructor_id,
                comp.driver_b_id,
                comp.constructor_id,
                comp.driver_a_id,
                comp.driver_b_id,
                season,
            ),
        ).fetchall()

        round_details = []
        for r in rows:
            q_gap_sec = (
                round((r["qbest_a"] - r["qbest_b"]) / 1000.0, 4)
                if (r["qbest_a"] is not None and r["qbest_b"] is not None)
                else None
            )
            round_details.append(
                {
                    "race_id": r["race_id"],
                    "round": r["round"],
                    "race_name": r["race_name"],
                    "quali_pos_a": r["qpos_a"],
                    "quali_pos_b": r["qpos_b"],
                    "quali_gap_sec": q_gap_sec,
                    "session_a": r["qsess_a"],
                    "session_b": r["qsess_b"],
                    "session_mismatch": (
                        r["qsess_a"] != r["qsess_b"]
                        if (r["qsess_a"] and r["qsess_b"])
                        else False
                    ),
                    "race_pos_a": r["rpos_a"],
                    "race_pos_b": r["rpos_b"],
                    "dnf_a": r["dnf_a"],
                    "dnf_b": r["dnf_b"],
                    "excluded_mechanical": r["dnf_a"] in ("mechanical", "dsq")
                    or r["dnf_b"] in ("mechanical", "dsq"),
                }
            )

        item = asdict(comp)
        item["team_color"] = get_team_color(comp.constructor_id)
        item["rounds"] = round_details
        enriched.append(item)

    return {
        "season": season,
        "era": era,
        "min_shared_starts": MIN_SHARED_STARTS,
        "pairs": enriched,
        "limits": [
            f"Single-season intra-team comparison only. Detailed metrics require >= {MIN_SHARED_STARTS} shared starts.",
            "Qualifying gap uses each driver's own best time; cross-session pairs are tagged and counted.",
            "Mechanical retirements are excluded from race finishing comparisons; incident retirements stay with cause uncertain.",
        ],
    }


def get_race_analysis_payload(conn: sqlite3.Connection, race_id: str) -> dict[str, Any]:
    meta = conn.execute(
        """
        SELECT ra.race_id, ra.season, ra.round, ra.race_name, ra.circuit_id, c.name AS circuit_name,
               c.country, c.locality, ra.race_date, ra.weather_condition, ra.is_sprint_weekend,
               ra.flagged_unequal_or_orders
        FROM races ra
        JOIN circuits c ON c.circuit_id = ra.circuit_id
        WHERE ra.race_id = ?
        """,
        (race_id,),
    ).fetchone()
    if not meta:
        raise ValueError(f"Race '{race_id}' not found.")

    season = int(meta["season"])
    era = get_era_for_season(season)

    res_rows = conn.execute(
        """
        SELECT r.position, r.position_text, r.driver_id,
               COALESCE(d.code, SUBSTR(UPPER(d.family_name),1,3)) AS code,
               d.given_name || ' ' || d.family_name AS driver_name,
               r.constructor_id, c.name AS constructor_name,
               r.grid, r.laps, r.points, r.normalised_points,
               r.status, r.dnf_category, r.cause_uncertain, r.time_millis,
               r.fastest_lap_rank, r.fastest_lap_time_ms
        FROM results r
        JOIN drivers d ON d.driver_id = r.driver_id
        JOIN constructors c ON c.constructor_id = r.constructor_id
        WHERE r.race_id = ?
        ORDER BY COALESCE(r.position, 999) ASC
        """,
        (race_id,),
    ).fetchall()

    quali_rows = conn.execute(
        """
        SELECT q.position, q.driver_id,
               COALESCE(d.code, SUBSTR(UPPER(d.family_name),1,3)) AS code,
               d.given_name || ' ' || d.family_name AS driver_name,
               q.constructor_id, c.name AS constructor_name,
               q.q1_ms, q.q2_ms, q.q3_ms, q.best_ms, q.session_reached
        FROM qualifying q
        JOIN drivers d ON d.driver_id = q.driver_id
        JOIN constructors c ON c.constructor_id = q.constructor_id
        WHERE q.race_id = ?
        ORDER BY COALESCE(q.position, 999) ASC
        """,
        (race_id,),
    ).fetchall()

    pit_rows = conn.execute(
        """
        SELECT p.driver_id, COALESCE(d.code, SUBSTR(UPPER(d.family_name),1,3)) AS code,
               d.given_name || ' ' || d.family_name AS driver_name,
               p.stop_number, p.lap, p.duration_ms
        FROM pit_stops p
        JOIN drivers d ON d.driver_id = p.driver_id
        WHERE p.race_id = ?
        ORDER BY p.lap ASC, p.stop_number ASC
        """,
        (race_id,),
    ).fetchall()

    # Lap times from SQLite (populated via OpenF1 sync for 2023+)
    lap_rows = conn.execute(
        """
        SELECT l.driver_id, l.lap, l.time_ms
        FROM lap_times l
        WHERE l.race_id = ? AND l.time_ms IS NOT NULL
        ORDER BY l.driver_id, l.lap ASC
        """,
        (race_id,),
    ).fetchall()

    # Build lap traces + position by lap
    laps_by_drv: dict[str, list[dict[str, Any]]] = {}
    cum_by_lap: dict[int, list[tuple[float, str]]] = {}
    drv_info = {r["driver_id"]: {"code": r["code"], "name": r["driver_name"], "color": get_team_color(r["constructor_id"])} for r in res_rows}
    cum_acc: dict[str, int] = {}
    for row in lap_rows:
        did = row["driver_id"]
        ln = int(row["lap"])
        tms = int(row["time_ms"])
        cum_acc[did] = cum_acc.get(did, 0) + tms
        laps_by_drv.setdefault(did, []).append({"lap": ln, "time_sec": round(tms / 1000.0, 3)})
        cum_by_lap.setdefault(ln, []).append((cum_acc[did], did))

    positions_by_drv: dict[str, list[dict[str, Any]]] = {}
    for ln in sorted(cum_by_lap.keys()):
        ordered = sorted(cum_by_lap[ln], key=lambda x: x[0])
        for pos_idx, (_, did) in enumerate(ordered, start=1):
            positions_by_drv.setdefault(did, []).append({"lap": ln, "position": pos_idx})

    lap_traces = [
        {
            "driver_id": did,
            **drv_info.get(did, {"code": did[:3].upper(), "name": did, "color": "#9CA3AF"}),
            "laps": lps,
            "positions": positions_by_drv.get(did, []),
        }
        for did, lps in laps_by_drv.items()
    ]

    # OpenF1 rich session data if cached
    openf1_idx = load_openf1_sessions_index(season)
    openf1_entry = openf1_idx.get(race_id)
    tyres_data: dict[str, Any] | None = None
    pit_strategy: dict[str, Any] | None = None
    overtakes_data: dict[str, Any] | None = None
    weather_series: list[dict[str, Any]] = []
    race_control_msgs: list[dict[str, Any]] = []
    sector_traps: list[dict[str, Any]] = []

    if openf1_entry:
        sdir = openf1_entry["dir"]
        of1_drivers = load_openf1_endpoint(sdir, "drivers")
        num_to_did = _build_driver_number_map(conn, race_id, of1_drivers)
        stints = load_openf1_endpoint(sdir, "stints")
        laps_raw = load_openf1_endpoint(sdir, "laps")
        sector_traps = summarize_race_sectors_and_traps(laps_raw, num_to_did, drv_info)
        rc_raw = load_openf1_endpoint(sdir, "race_control")
        pit_raw = load_openf1_endpoint(sdir, "pit")
        ov_raw = load_openf1_endpoint(sdir, "overtakes")
        iv_raw = load_openf1_endpoint(sdir, "intervals")
        wx_raw = load_openf1_endpoint(sdir, "weather")

        stint_slopes = analyze_stint_tyre_trajectory(stints, laps_raw, rc_raw, pit_raw)
        tyre_bars = []
        for st in stints:
            dn = st.get("driver_number")
            if dn is None:
                continue
            did = num_to_did.get(int(dn), str(dn))
            info = drv_info.get(did, {"code": str(dn), "name": str(dn), "color": "#9CA3AF"})
            tyre_bars.append(
                {
                    "driver_number": int(dn),
                    "driver_id": did,
                    "code": info["code"],
                    "driver_name": info["name"],
                    "team_color": info["color"],
                    "stint_number": st.get("stint_number"),
                    "compound": st.get("compound"),
                    "lap_start": st.get("lap_start"),
                    "lap_end": st.get("lap_end"),
                    "tyre_age_at_start": st.get("tyre_age_at_start"),
                }
            )
        tyres_data = {
            "stints": tyre_bars,
            "degradation_slopes": [
                {
                    **asdict(s),
                    "driver_id": num_to_did.get(s.driver_number, str(s.driver_number)),
                    "code": drv_info.get(num_to_did.get(s.driver_number, ""), {}).get("code", str(s.driver_number)),
                }
                for s in stint_slopes
            ],
            "limit": "No fuel correction yet (2022 onward). Fuel burn offsets tyre wear.",
        }

        pit_sum = compute_pit_stop_metrics(pit_raw, rc_raw, laps_raw, iv_raw)
        pit_strategy = {
            "circuit_median_lane_sec": pit_sum.circuit_median_lane_sec,
            "clean_stops_count": pit_sum.clean_stops_count,
            "undercut_attempts": pit_sum.undercut_attempts,
            "undercut_successes": pit_sum.undercut_successes,
            "undercut_success_rate": pit_sum.undercut_success_rate,
            "overcut_attempts": pit_sum.overcut_attempts,
            "overcut_successes": pit_sum.overcut_successes,
            "overcut_success_rate": pit_sum.overcut_success_rate,
            "slow_stops": [
                {
                    **asdict(ss),
                    "driver_id": num_to_did.get(ss.driver_number, str(ss.driver_number)),
                    "code": drv_info.get(num_to_did.get(ss.driver_number, ""), {}).get("code", str(ss.driver_number)),
                }
                for ss in pit_sum.slow_stops
            ],
            "limit": pit_sum.limit_note,
        }

        if ov_raw:
            ov_sum = compute_overtake_metrics(ov_raw, iv_raw, pit=pit_raw)
            overtakes_data = {
                "calibrated_threshold_sec": ov_sum.calibrated_threshold_sec,
                "passes_with_gap_count": ov_sum.passes_with_gap_count,
                "pit_passes_filtered": ov_sum.pit_passes_filtered,
                "driver_stats": [
                    {
                        **asdict(ds),
                        "driver_id": num_to_did.get(ds.driver_number, str(ds.driver_number)),
                        "code": drv_info.get(num_to_did.get(ds.driver_number, ""), {}).get("code", str(ds.driver_number)),
                    }
                    for ds in ov_sum.driver_stats
                ],
                "limit": ov_sum.limit_note,
            }

        # Subsample weather to ~35 points
        step = max(1, len(wx_raw) // 35)
        weather_series = [
            {
                "date": w.get("date"),
                "air_temp": w.get("air_temperature"),
                "track_temp": w.get("track_temperature"),
                "humidity": w.get("humidity"),
                "wind_speed": w.get("wind_speed"),
                "rainfall": w.get("rainfall"),
            }
            for w in wx_raw[::step]
        ]

        race_control_msgs = [
            {
                "lap": rc.get("lap_number"),
                "category": rc.get("category"),
                "flag": rc.get("flag"),
                "message": rc.get("message"),
                "date": rc.get("date"),
            }
            for rc in rc_raw
            if rc.get("flag") or rc.get("category") in ("SafetyCar", "Flag", "Drs") or "PENALTY" in str(rc.get("message") or "").upper()
        ][:40]

    q_by_drv = {q["driver_id"]: q for q in quali_rows}
    winner_ms = res_rows[0]["time_millis"] if res_rows else None
    quali_grid_race = []
    results_out = []
    for r in res_rows:
        q = q_by_drv.get(r["driver_id"])
        q_pos = q["position"] if q else None
        g_pos = r["grid"] if (r["grid"] and r["grid"] > 0) else q_pos
        r_pos = r["position"]
        if r["position"] == 1 and r["time_millis"]:
            time_str = format_ms(r["time_millis"])
        elif r["time_millis"] and winner_ms:
            time_str = f"+{(r['time_millis'] - winner_ms) / 1000.0:.3f}s"
        else:
            time_str = r["status"]

        results_out.append(
            {
                "position": r["position"],
                "position_text": r["position_text"],
                "driver_id": r["driver_id"],
                "code": r["code"],
                "driver_name": r["driver_name"],
                "constructor_id": r["constructor_id"],
                "constructor_name": r["constructor_name"],
                "team_color": get_team_color(r["constructor_id"]),
                "grid": r["grid"],
                "laps": r["laps"],
                "gp_points": r["points"],
                "normalised_points": r["normalised_points"],
                "status": r["status"],
                "dnf_category": r["dnf_category"],
                "cause_uncertain": bool(r["cause_uncertain"]),
                "time_or_gap": time_str,
                "fastest_lap_rank": r["fastest_lap_rank"],
                "fastest_lap_time": format_ms(r["fastest_lap_time_ms"]),
            }
        )
        if r["dnf_category"] != "dns":
            quali_grid_race.append(
                {
                    "driver_id": r["driver_id"],
                    "code": r["code"],
                    "driver_name": r["driver_name"],
                    "team_color": get_team_color(r["constructor_id"]),
                    "quali_pos": q_pos,
                    "grid_pos": g_pos,
                    "race_pos": r_pos,
                    "dnf_category": r["dnf_category"],
                    "delta": (g_pos - r_pos) if (g_pos and r_pos and r["dnf_category"] == "finished") else None,
                }
            )

    pole_row = quali_rows[0] if quali_rows else None
    fl_row = next((r for r in results_out if r["fastest_lap_rank"] == 1), None)
    biggest_mover = max(
        (x for x in quali_grid_race if x["delta"] is not None),
        key=lambda x: x["delta"],
        default=None,
    )

    return {
        "race": {
            "race_id": meta["race_id"],
            "season": season,
            "era": era,
            "round": meta["round"],
            "race_name": meta["race_name"],
            "circuit_id": meta["circuit_id"],
            "circuit_name": meta["circuit_name"],
            "country": meta["country"],
            "locality": meta["locality"],
            "race_date": meta["race_date"],
            "weather_condition": meta["weather_condition"],
            "is_sprint_weekend": bool(meta["is_sprint_weekend"]),
            "flagged_unequal_or_orders": bool(meta["flagged_unequal_or_orders"]),
        },
        "overview_kpis": {
            "winner": results_out[0] if results_out else None,
            "pole": {
                "driver_name": pole_row["driver_name"],
                "code": pole_row["code"],
                "constructor_name": pole_row["constructor_name"],
                "team_color": get_team_color(pole_row["constructor_id"]),
                "best_time": format_ms(pole_row["best_ms"]),
            }
            if pole_row
            else None,
            "fastest_lap": fl_row,
            "biggest_mover": biggest_mover,
            "dnfs_count": sum(1 for r in results_out if r["dnf_category"] in ("mechanical", "incident", "other")),
        },
        "results": results_out,
        "qualifying": [
            {
                "position": q["position"],
                "driver_id": q["driver_id"],
                "code": q["code"],
                "driver_name": q["driver_name"],
                "constructor_id": q["constructor_id"],
                "constructor_name": q["constructor_name"],
                "team_color": get_team_color(q["constructor_id"]),
                "q1": format_ms(q["q1_ms"]),
                "q2": format_ms(q["q2_ms"]),
                "q3": format_ms(q["q3_ms"]),
                "best": format_ms(q["best_ms"]),
                "best_ms": q["best_ms"],
                "session_reached": q["session_reached"],
            }
            for q in quali_rows
        ],
        "quali_grid_race": quali_grid_race,
        "pit_stops": [dict(p) for p in pit_rows],
        "lap_traces": lap_traces,
        "tyres": tyres_data,
        "pit_strategy": pit_strategy,
        "overtakes": overtakes_data,
        "weather_series": weather_series,
        "race_control": race_control_msgs,
        "sector_traps": sector_traps,
        "limits": [
            "Sprint session excluded from Grand Prix results and points.",
            "Tyre analysis has no fuel correction yet (2022 onward).",
            "OpenF1 overtakes and pit-lane telemetry cover 2023 onward.",
        ],
    }


@lru_cache(maxsize=8)
def load_openf1_export_report(year: int) -> dict[str, Any] | None:
    p = DATA_DIR / "exports" / f"openf1_report_{year}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def get_pit_tyres_payload(conn: sqlite3.Connection, season: int) -> dict[str, Any]:
    era = get_era_for_season(season)
    report = load_openf1_export_report(season)
    ov_tm = [asdict(r) for r in compare_teammate_overtakes(conn, season)]
    d_meta = _driver_code_map(conn)

    # DB overtakes aggregate per driver
    ov_rows = conn.execute(
        """
        SELECT o.driver_id, r.constructor_id, c.name AS team,
               COUNT(*) AS races_cov,
               SUM(o.completed_overtakes) AS total_ov,
               SUM(COALESCE(o.close_attempts_count, 0)) AS close_att,
               SUM(COALESCE(o.opportunities_count, 0)) AS opps,
               AVG(o.threshold_sec) AS avg_tau
        FROM overtakes o
        JOIN races ra ON ra.race_id = o.race_id
        JOIN results r ON r.race_id = o.race_id AND r.driver_id = o.driver_id
        JOIN constructors c ON c.constructor_id = r.constructor_id
        WHERE ra.season = ?
        GROUP BY o.driver_id, r.constructor_id
        ORDER BY total_ov DESC
        """,
        (season,),
    ).fetchall()

    driver_overtakes = []
    for r in ov_rows:
        opps = r["opps"] or 0
        ov_cnt = r["total_ov"] or 0
        driver_overtakes.append(
            {
                "driver_id": r["driver_id"],
                "code": d_meta.get(r["driver_id"], {}).get("code", r["driver_id"][:3].upper()),
                "driver_name": d_meta.get(r["driver_id"], {}).get("name", r["driver_id"]),
                "constructor_id": r["constructor_id"],
                "constructor_name": r["team"],
                "team_color": get_team_color(r["constructor_id"]),
                "races_covered": r["races_cov"],
                "completed_overtakes": ov_cnt,
                "close_attempts": r["close_att"] or 0,
                "opportunities": opps,
                "conversion_rate": round(ov_cnt / opps, 4) if opps > 0 else None,
                "threshold_sec": round(float(r["avg_tau"]), 3) if r["avg_tau"] else None,
            }
        )

    return {
        "season": season,
        "era": era,
        "openf1_available": season >= 2023 and report is not None,
        "overtake_calibration": report["overtake_calibration"] if report else None,
        "pit_benchmarks": report["pit_benchmarks"] if report else [],
        "tyre_benchmarks": report["tyre_benchmarks"] if report else [],
        "driver_overtakes": driver_overtakes,
        "teammate_overtakes": ov_tm,
        "limits": [
            "OpenF1 pit-lane, stint, and overtake coverage starts in 2023 (beta).",
            "Tyre slopes have no fuel correction yet; negative slopes indicate fuel burn exceeding wear.",
            "Pit undercut/overcut sample counts per circuit are small, giving wide uncertainty ranges.",
        ],
    }


def get_constructors_payload(
    conn: sqlite3.Connection, season: int, include_flagged: bool = True
) -> dict[str, Any]:
    era = get_era_for_season(season)
    pace = []
    for c in compute_car_pace(conn, [season], include_flagged=include_flagged):
        d = asdict(c)
        d["team_color"] = get_team_color(c.constructor_id)
        pace.append(d)
    pu = [asdict(p) for p in compute_power_unit_table(conn, season)]
    by_circuit = [
        {**asdict(row), "team_color": get_team_color(row.constructor_id)}
        for row in compute_car_pace_by_circuit(conn, [season])
    ]
    return {
        "season": season,
        "era": era,
        "include_flagged": include_flagged,
        "car_pace": pace,
        "power_units": pu,
        "by_circuit": by_circuit,
        "limits": [
            "Car pace scores use qualifying and finish positions (0 to 1 scale); positions hide gap magnitudes.",
            "Dry sessions (1.0) and mixed sessions (0.5) feed main car pace; wet sessions are shown separately.",
            "Power unit table reports results by supplier, not isolated engine quality.",
        ],
    }


def get_driver_detail_payload(conn: sqlite3.Connection, season: int, driver_id: str) -> dict[str, Any]:
    prof = get_driver_component_profile(conn, season, driver_id)
    d_meta = _driver_code_map(conn).get(driver_id, {})
    race_log = conn.execute(
        """
        SELECT ra.race_id, ra.round, ra.race_name, ra.weather_condition,
               r.constructor_id, c.name AS team, q.position AS quali_pos,
               r.grid, r.position AS finish_pos, r.points, r.normalised_points,
               r.status, r.dnf_category, r.cause_uncertain
        FROM results r
        JOIN races ra ON ra.race_id = r.race_id
        JOIN constructors c ON c.constructor_id = r.constructor_id
        LEFT JOIN qualifying q ON q.race_id = r.race_id AND q.driver_id = r.driver_id
        WHERE ra.season = ? AND r.driver_id = ?
        ORDER BY ra.round ASC
        """,
        (season, driver_id),
    ).fetchall()
    team_id = race_log[0]["constructor_id"] if race_log else ""
    return {
        "profile": asdict(prof),
        "code": d_meta.get("code", driver_id[:3].upper()),
        "nationality": d_meta.get("nationality"),
        "team_color": get_team_color(team_id),
        "races": [
            {
                **dict(r),
                "cause_uncertain": bool(r["cause_uncertain"]),
                "team_color": get_team_color(r["constructor_id"]),
            }
            for r in race_log
        ],
    }


def get_h2h_payload(
    conn: sqlite3.Connection,
    season: int,
    driver_a: str | None = None,
    driver_b: str | None = None,
) -> dict[str, Any]:
    if driver_a and driver_b:
        comp = compare_head_to_head(conn, season, driver_a, driver_b, reason="Custom comparison")
    else:
        comp = get_top_two_head_to_head(conn, season)
    payload = asdict(comp)
    # Add team colors
    standings = get_standings_payload(conn, season)
    d_colors = {d["driver_id"]: d["team_color"] for d in standings["drivers"]}
    payload["driver_a_color"] = d_colors.get(comp.driver_a_id, "#E10800")
    payload["driver_b_color"] = d_colors.get(comp.driver_b_id, "#3671C6")
    return payload


def get_race_telemetry_payload(
    conn: sqlite3.Connection,
    race_id: str,
    driver_ids: list[str] | None = None,
    lap: int | None = None,
) -> dict[str, Any]:
    """Load or fetch on-demand car_data + track location telemetry for up to 3 drivers."""
    meta = conn.execute("SELECT season FROM races WHERE race_id = ?", (race_id,)).fetchone()
    if not meta:
        raise ValueError(f"Race '{race_id}' not found.")
    season = int(meta["season"])
    if season < 2023:
        return {
            "race_id": race_id,
            "available": False,
            "message": "High-frequency car telemetry (OpenF1) is available from 2023 onward.",
            "traces": [],
            "track_map": [],
        }

    openf1_entry = load_openf1_sessions_index(season).get(race_id)
    if not openf1_entry:
        return {
            "race_id": race_id,
            "available": False,
            "message": f"No OpenF1 session cached for {race_id}.",
            "traces": [],
            "track_map": [],
        }

    sdir = openf1_entry["dir"]
    sk = int(openf1_entry["session_key"])
    of1_drivers = load_openf1_endpoint(sdir, "drivers")
    num_to_did = _build_driver_number_map(conn, race_id, of1_drivers)
    did_to_num = {did: dn for dn, did in num_to_did.items()}
    laps_raw = load_openf1_endpoint(sdir, "laps")

    res_rows = conn.execute(
        """
        SELECT r.driver_id, COALESCE(d.code, SUBSTR(UPPER(d.family_name),1,3)) AS code,
               d.given_name || ' ' || d.family_name AS name, r.constructor_id
        FROM results r
        JOIN drivers d ON d.driver_id = r.driver_id
        WHERE r.race_id = ?
        ORDER BY COALESCE(r.position, 999) ASC
        """,
        (race_id,),
    ).fetchall()
    drv_info = {
        r["driver_id"]: {"code": r["code"], "name": r["name"], "color": get_team_color(r["constructor_id"])}
        for r in res_rows
    }
    sector_traps = summarize_race_sectors_and_traps(laps_raw, num_to_did, drv_info)
    trap_by_did = {t["driver_id"]: t for t in sector_traps}

    targets = (driver_ids or [r["driver_id"] for r in res_rows[:2]])[:3]
    traces = []
    track_map: list[dict[str, Any]] = []

    for idx, did in enumerate(targets):
        dn = did_to_num.get(did)
        if dn is None:
            continue
        target_lap = lap or (trap_by_did.get(did, {}).get("fastest_lap_number"))
        if target_lap is None:
            continue
        lap_row = next(
            (l for l in laps_raw if int(l.get("driver_number") or -1) == dn and int(l.get("lap_number") or -1) == int(target_lap)),
            None,
        )
        if not lap_row:
            continue
        raw_lap = get_or_fetch_lap_telemetry(sdir, sk, dn, lap_row)
        parsed = build_distance_telemetry_trace(raw_lap)
        if not parsed["samples"]:
            continue

        info = drv_info.get(did, {"code": str(dn), "name": did, "color": "#E10800"})
        traces.append(
            {
                "driver_id": did,
                "driver_number": dn,
                "code": info["code"],
                "driver_name": info["name"],
                "color": info["color"],
                "lap_number": int(target_lap),
                "lap_duration": parsed["lap_duration"],
                "total_distance_m": parsed["total_distance_m"],
                "samples": parsed["samples"],
            }
        )
        if idx == 0 and parsed["track_points"]:
            track_map = parsed["track_points"]

    # Compute Time Delta vs Reference (traces[0]) aligned by dist_pct
    if len(traces) >= 1:
        ref_samples = traces[0]["samples"]
        for t_idx, tr in enumerate(traces):
            for s_idx, sm in enumerate(tr["samples"]):
                if t_idx == 0:
                    sm["delta_sec"] = 0.0
                else:
                    ref_t = ref_samples[min(s_idx, len(ref_samples) - 1)]["time_sec"]
                    sm["delta_sec"] = round(sm["time_sec"] - ref_t, 3)

    return {
        "race_id": race_id,
        "available": len(traces) > 0,
        "message": "OK" if traces else "No telemetry samples available for selected lap.",
        "traces": traces,
        "track_map": track_map,
    }
