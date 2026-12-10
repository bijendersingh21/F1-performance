"""Unit and integration tests for f1pi core rules and formulas."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from f1pi.config import DEFAULT_DB_PATH, EraMismatchError, assert_single_era, get_era_for_season
from f1pi.db.schema import init_schema
from f1pi.export import export_all_analytics
from f1pi.ingest.openf1_sync import classify_race_weather
from f1pi.ingest.status import classify_status, parse_time_ms
from f1pi.metrics.car_pace import compute_car_pace, compute_car_pace_by_circuit
from f1pi.metrics.driver_components import get_driver_component_profile
from f1pi.metrics.explorer import (
    compare_seasons_within_era,
    get_cross_team_results_ranking,
    get_race_detail,
    list_circuits,
    list_seasons,
)
from f1pi.metrics.h2h import compare_head_to_head, get_top_two_head_to_head
from f1pi.metrics.overtakes import calibrate_opportunity_threshold, compute_overtake_metrics
from f1pi.metrics.pitstops import compute_circuit_era_pit_benchmarks, compute_pit_stop_metrics
from f1pi.metrics.points import (
    get_driver_season_points,
    verify_official_standings_reconciliation,
)
from f1pi.metrics.power_units import compute_power_unit_table
from f1pi.metrics.season_comparison import compare_seasons_report
from f1pi.metrics.teammates import compare_teammates
from f1pi.metrics.tyres import aggregate_tyre_by_circuit_compound, analyze_stint_tyre_trajectory


def test_status_classification() -> None:
    assert classify_status("Finished", "1").dnf_category == "finished"
    assert classify_status("+1 Lap", "12").dnf_category == "finished"

    mech = classify_status("Engine", "R")
    assert mech.dnf_category == "mechanical"
    assert mech.cause_uncertain is False

    inc = classify_status("Collision", "R")
    assert inc.dnf_category == "incident"
    assert inc.cause_uncertain is True

    dsq = classify_status("Disqualified", "D")
    assert dsq.dnf_category == "dsq"

    dns = classify_status("Did not start", "W")
    assert dns.dnf_category == "dns"


def test_parse_time_ms() -> None:
    assert parse_time_ms("1:29.179") == 89179
    assert parse_time_ms("24.899") == 24899
    assert parse_time_ms(None) is None
    assert parse_time_ms("") is None


def test_era_isolation_guard() -> None:
    assert get_era_for_season(2022) == "ground_effect_2022_2025"
    assert get_era_for_season(2026) == "regs_2026"
    assert assert_single_era([2022, 2024, 2025]) == "ground_effect_2022_2025"
    with pytest.raises(EraMismatchError):
        assert_single_era([2024, 2026])


def _seed_synthetic_season(
    n_races: int,
    quali_gaps_ms: list[int] | None = None,
    mech_dnf_round: int | None = None,
    incident_round: int | None = None,
    session_mismatch_round: int | None = None,
) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    init_schema(conn)
    conn.execute("INSERT INTO seasons VALUES (2024, 'ground_effect_2022_2025', 0, 25.0)")
    conn.execute("INSERT INTO circuits VALUES ('bahrain', 'Bahrain', 'Sakhir', 'Bahrain', 26.0, 50.5)")
    conn.execute("INSERT INTO constructors VALUES ('team_x', 'Team X', 'British', NULL)")
    conn.execute("INSERT INTO constructors VALUES ('team_y', 'Team Y', 'Italian', NULL)")
    conn.execute("INSERT INTO engine_supplier VALUES (2024, 'team_x', 'Mercedes')")
    conn.execute("INSERT INTO engine_supplier VALUES (2024, 'team_y', 'Ferrari')")

    for did, name in [("alpha", "Alpha"), ("beta", "Beta"), ("gamma", "Gamma"), ("delta", "Delta")]:
        conn.execute(
            "INSERT INTO drivers VALUES (?, ?, NULL, ?, 'Driver', NULL, NULL, NULL)",
            (did, did[:3].upper(), name),
        )

    for rnd in range(1, n_races + 1):
        rid = f"2024_{rnd:02d}"
        conn.execute(
            "INSERT INTO races VALUES (?, 2024, ?, ?, 'bahrain', '2024-03-01', NULL, 0, 'dry', 0)",
            (rid, rnd, f"GP {rnd}"),
        )

        # Team X: alpha vs beta
        pos_a, pos_b = 1, 2
        dnf_a, dnf_b = "finished", "finished"
        stat_a, stat_b = "Finished", "Finished"
        if mech_dnf_round == rnd:
            pos_b = 20
            dnf_b = "mechanical"
            stat_b = "Gearbox"
        elif incident_round == rnd:
            pos_b = 19
            dnf_b = "incident"
            stat_b = "Collision"

        conn.execute(
            "INSERT INTO results VALUES (?, 'alpha', 'team_x', 1, 1, ?, ?, 25.0, 1.0, 57, ?, ?, 0, NULL, NULL, NULL, NULL)",
            (rid, pos_a, str(pos_a), stat_a, dnf_a),
        )
        conn.execute(
            "INSERT INTO results VALUES (?, 'beta', 'team_x', 2, 2, ?, ?, 18.0, 0.72, 57, ?, ?, ?, NULL, NULL, NULL, NULL)",
            (rid, pos_b, str(pos_b), stat_b, dnf_b, 1 if dnf_b == "incident" else 0),
        )
        # Team Y: gamma vs delta (provides field size N=4 and PU comparison)
        conn.execute(
            "INSERT INTO results VALUES (?, 'gamma', 'team_y', 3, 3, 3, '3', 15.0, 0.6, 57, 'Finished', 'finished', 0, NULL, NULL, NULL, NULL)",
            (rid,),
        )
        conn.execute(
            "INSERT INTO results VALUES (?, 'delta', 'team_y', 4, 4, 4, '4', 12.0, 0.48, 57, 'Finished', 'finished', 0, NULL, NULL, NULL, NULL)",
            (rid,),
        )

        gap_ms = quali_gaps_ms[rnd - 1] if quali_gaps_ms else -200
        best_a = 90000 + gap_ms
        best_b = 90000
        sess_b = "Q1" if session_mismatch_round == rnd else "Q3"
        conn.execute(
            "INSERT INTO qualifying VALUES (?, 'alpha', 'team_x', 1, ?, ?, ?, ?, 'Q3', NULL)",
            (rid, best_a + 300, best_a + 150, best_a, best_a),
        )
        conn.execute(
            "INSERT INTO qualifying VALUES (?, 'beta', 'team_x', 2, ?, NULL, NULL, ?, ?, NULL)",
            (rid, best_b, best_b, sess_b),
        )
        conn.execute(
            "INSERT INTO qualifying VALUES (?, 'gamma', 'team_y', 3, 90500, 90500, 90500, 90500, 'Q3', NULL)",
            (rid,),
        )
        conn.execute(
            "INSERT INTO qualifying VALUES (?, 'delta', 'team_y', 4, 90800, 90800, 90800, 90800, 'Q3', NULL)",
            (rid,),
        )

    return conn


def test_teammates_15_start_gate_and_rules() -> None:
    # 14 starts -> gated out
    conn14 = _seed_synthetic_season(14)
    res14 = compare_teammates(conn14, 2024, constructor_id="team_x")
    assert len(res14) == 1
    assert res14[0].shared_starts == 14
    assert res14[0].detailed_available is False
    assert res14[0].status_message == "Not enough data to compare"
    assert res14[0].qualifying_gap is None

    # 15 starts -> detailed available; mechanical DNF excluded, incident kept, mismatch counted
    conn15 = _seed_synthetic_season(
        15,
        mech_dnf_round=3,
        incident_round=5,
        session_mismatch_round=7,
    )
    res15 = compare_teammates(conn15, 2024, constructor_id="team_x")
    comp = res15[0]
    assert comp.shared_starts == 15
    assert comp.detailed_available is True
    assert comp.mechanical_dnfs_excluded == 1
    assert comp.incident_retirements_included == 1
    assert comp.race_h2h_a == 14  # 15 - 1 mechanical DNF excluded
    assert comp.qualifying_gap is not None
    assert comp.qualifying_gap.session_mismatch_count == 1
    assert comp.qualifying_gap.session_mismatch_races == ["2024_07"]
    assert comp.qualifying_gap.mean_gap_sec == pytest.approx(-0.2, abs=1e-4)


def test_stability_check_widens_range() -> None:
    # First 8 races alpha faster by 0.6s, next 8 races beta faster by 0.2s -> halves diverge
    gaps = [-600] * 8 + [200] * 8
    conn = _seed_synthetic_season(16, quali_gaps_ms=gaps)
    comp = compare_teammates(conn, 2024, constructor_id="team_x")[0]
    qg = comp.qualifying_gap
    assert qg is not None
    assert qg.stability_checked is True
    assert qg.stability_warning is True
    assert qg.range_low_sec <= -0.6
    assert qg.range_high_sec >= 0.2


def test_car_pace_and_power_units() -> None:
    conn = _seed_synthetic_season(4, mech_dnf_round=2)
    pace_rows = compute_car_pace(conn, [2024])
    by_id = {r.constructor_id: r for r in pace_rows}
    # Team X has 8 car starts and 1 mechanical DNF -> reliability = 7/8 = 0.875
    assert by_id["team_x"].mechanical_dnfs == 1
    assert by_id["team_x"].reliability_rate == pytest.approx(0.875, abs=1e-4)
    # In normal races (1,3,4) Team X has positions 1,2 -> mean 1.5 in N=4 -> 1 - 0.5/3 = 0.8333;
    # In round 2 (beta mech DNF), alpha has pos 1 -> 1.0 -> mean = (3*0.8333 + 1.0)/4 = 0.875
    assert by_id["team_x"].race_pace_score == pytest.approx(0.875, abs=1e-3)

    pu_rows = compute_power_unit_table(conn, 2024)
    assert sum(r.points_share for r in pu_rows) == pytest.approx(1.0, abs=1e-3)


@pytest.mark.skipif(not DEFAULT_DB_PATH.exists(), reason="Real DB not yet built")
def test_real_seasons_official_standings_reconciliation() -> None:
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        seasons = [r[0] for r in conn.execute("SELECT season FROM seasons ORDER BY season").fetchall()]
        assert seasons == [2022, 2023, 2024, 2025, 2026]
        for s in seasons:
            mismatches = verify_official_standings_reconciliation(conn, s)
            assert mismatches == [], f"Standings mismatch in {s}: {mismatches}"
            pts = get_driver_season_points(conn, s)
            assert len(pts) >= 20

        # Verify OpenF1 sync populated weather, pit_stops, lap_times, and overtakes
        weather_cnt = conn.execute(
            "SELECT COUNT(*) FROM races WHERE weather_condition IN ('dry', 'wet', 'mixed')"
        ).fetchone()[0]
        pit_cnt = conn.execute("SELECT COUNT(*) FROM pit_stops").fetchone()[0]
        lap_cnt = conn.execute("SELECT COUNT(*) FROM lap_times").fetchone()[0]
        ov_cnt = conn.execute("SELECT COUNT(*) FROM overtakes").fetchone()[0]
        assert weather_cnt >= 90
        assert pit_cnt >= 3000
        assert lap_cnt >= 100000
        assert ov_cnt >= 1800


def test_h2h_components_and_explorer() -> None:
    conn = _seed_synthetic_season(16)
    h2h = get_top_two_head_to_head(conn, 2024)
    assert h2h.available is True
    assert h2h.driver_a_id == "alpha"
    assert h2h.driver_b_id == "beta"
    assert h2h.driver_a_team_race_pace is not None

    non_overlap = compare_head_to_head(conn, 2024, "alpha", "unknown_driver")
    assert non_overlap.available is False
    assert non_overlap.status_message == "Not available"

    prof = get_driver_component_profile(conn, 2024, "alpha")
    assert prof.qualifying.status == "OK"
    assert prof.teammate_relative.status == "OK"
    assert prof.wet_weather.status == "Insufficient wet/mixed sessions"

    ranking = get_cross_team_results_ranking(conn, 2024)
    assert "best driver" not in str(ranking["title"]).lower()
    era_cmp = compare_seasons_within_era(conn, [2024])
    assert era_cmp["era"] == "ground_effect_2022_2025"


def test_tyres_pitstops_and_overtakes() -> None:
    stints = [{"driver_number": 1, "stint_number": 1, "compound": "MEDIUM", "lap_start": 1, "lap_end": 8, "tyre_age_at_start": 0}]
    laps = [
        {"driver_number": 1, "lap_number": i, "lap_duration": 90.0 + 0.1 * i, "is_pit_out_lap": (i == 1)}
        for i in range(1, 9)
    ] + [
        {"driver_number": 2, "lap_number": i, "lap_duration": 90.2, "is_pit_out_lap": False}
        for i in range(1, 9)
    ]
    rc = [{"lap_number": 4, "category": "SafetyCar", "flag": "YELLOW", "message": "SAFETY CAR DEPLOYED"}]
    pit = [
        {"driver_number": 1, "lap_number": 8, "lane_duration": 22.0},
        {"driver_number": 2, "lap_number": 2, "lane_duration": 23.0},
        {"driver_number": 1, "lap_number": 4, "lane_duration": 18.0},  # SC lap -> excluded
    ]

    tyre_res = analyze_stint_tyre_trajectory(stints, laps, rc, pit, min_clean_laps=4)
    assert len(tyre_res) == 1
    assert tyre_res[0].slope_sec_per_lap == pytest.approx(0.1, abs=1e-3)
    assert "No fuel correction" in tyre_res[0].limit_note

    pit_res = compute_pit_stop_metrics(pit, rc, laps)
    assert pit_res.clean_stops_count == 2
    assert pit_res.circuit_median_lane_sec == pytest.approx(22.5, abs=1e-3)

    overtakes = [
        {"overtaking_driver_number": 1, "overtaken_driver_number": 2, "date": "2024-03-02T15:10:05"},
        {"overtaking_driver_number": 1, "overtaken_driver_number": 3, "date": "2024-03-02T15:20:05"},
    ]
    intervals = [
        {"driver_number": 1, "date": "2024-03-02T15:10:00", "interval": 0.40},
        {"driver_number": 1, "date": "2024-03-02T15:10:05", "interval": 0.10},
        {"driver_number": 1, "date": "2024-03-02T15:20:00", "interval": 0.80},
        {"driver_number": 1, "date": "2024-03-02T15:20:05", "interval": 0.12},
    ]
    tau, matched = calibrate_opportunity_threshold(overtakes, intervals)
    assert matched == 2
    assert tau == pytest.approx(0.8, abs=1e-3)
    ov_summary = compute_overtake_metrics(overtakes, intervals)
    assert ov_summary.calibrated_threshold_sec == pytest.approx(0.8, abs=1e-3)
    assert ov_summary.driver_stats[0].completed_overtakes == 2

    # Pit-pass filtering on overtakes
    pit_ov = [{"driver_number": 3, "date": "2024-03-02T15:20:02"}]
    ov_filtered = compute_overtake_metrics(overtakes, intervals, pit=pit_ov)
    assert ov_filtered.pit_passes_filtered == 1
    assert ov_filtered.calibrated_threshold_sec == pytest.approx(0.4, abs=1e-3)

    # Era aggregation helpers for tyres & pit benchmarks
    tyre_agg = aggregate_tyre_by_circuit_compound([("Sakhir", tyre_res)])
    assert len(tyre_agg) == 1
    assert tyre_agg[0].compound == "MEDIUM"
    pit_bench = compute_circuit_era_pit_benchmarks("ground_effect_2022_2025", [("Sakhir", pit_res)])
    assert len(pit_bench) == 1
    assert pit_bench[0].median_pit_loss_sec == pytest.approx(22.5, abs=1e-3)


def test_weather_split_circuit_pace_explorer_and_export(tmp_path: Path) -> None:
    assert classify_race_weather([{"rainfall": 0}], [{"compound": "MEDIUM"}]) == "dry"
    assert classify_race_weather([{"rainfall": 1}, {"rainfall": 0}], [{"compound": "INTERMEDIATE"}, {"compound": "MEDIUM"}]) == "mixed"
    assert classify_race_weather([{"rainfall": 1}], [{"compound": "WET"}]) == "wet"

    conn = _seed_synthetic_season(6)
    # Mark round 1 wet and round 2 flagged
    conn.execute("UPDATE races SET weather_condition = 'wet' WHERE race_id = '2024_01'")
    conn.execute("UPDATE races SET flagged_unequal_or_orders = 1 WHERE race_id = '2024_02'")

    pace_with = compute_car_pace(conn, [2024], include_flagged=True)
    pace_without = compute_car_pace(conn, [2024], include_flagged=False)
    tx_with = next(r for r in pace_with if r.constructor_id == "team_x")
    tx_without = next(r for r in pace_without if r.constructor_id == "team_x")
    assert tx_with.wet_races_count == 1
    assert tx_with.wet_race_pace_score is not None
    assert tx_with.car_starts == 12
    assert tx_without.car_starts == 10

    circ_pace = compute_car_pace_by_circuit(conn, [2024])
    assert len(circ_pace) == 12

    seasons = list_seasons(conn)
    assert len(seasons) == 1
    assert len(list_circuits(conn)) == 1
    detail = get_race_detail(conn, "2024_01")
    assert detail["weather_condition"] == "wet"
    assert len(detail["results"]) == 4  # type: ignore[arg-type]

    h2h = get_top_two_head_to_head(conn, 2024)
    assert len(h2h.shared_circuit_results) == 6
    assert h2h.driver_a_team_position == 1

    rep = compare_seasons_report(conn, [2024], driver_ids=["alpha"])
    assert rep["era"] == "ground_effect_2022_2025"
    assert 2024 in rep["driver_components"]  # type: ignore[operator]

    exp_summary = export_all_analytics(conn, out_dir=tmp_path / "exports")
    assert (tmp_path / "exports" / "overview.json").exists()
    assert (tmp_path / "exports" / "2024" / "teammates.json").exists()
    assert (tmp_path / "exports" / "era_ground_effect_2022_2025.json").exists()
    assert exp_summary["files_written"] >= 10
