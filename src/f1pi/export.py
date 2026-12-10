"""Self-describing JSON & Parquet export pipeline (no website/backend required)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from f1pi.config import DATA_DIR, ERAS, get_era_for_season
from f1pi.metrics.car_pace import compute_car_pace, compute_car_pace_by_circuit
from f1pi.metrics.driver_components import get_driver_component_profile
from f1pi.metrics.explorer import (
    get_cross_team_results_ranking,
    list_circuits,
    list_races,
    list_seasons,
)
from f1pi.metrics.h2h import get_top_two_head_to_head
from f1pi.metrics.overtakes import compare_teammate_overtakes
from f1pi.metrics.points import get_driver_season_points
from f1pi.metrics.power_units import compute_power_unit_table
from f1pi.metrics.season_comparison import compare_seasons_report
from f1pi.metrics.teammates import compare_teammates

EXPORTS_DIR = DATA_DIR / "exports"


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def export_all_analytics(
    conn: sqlite3.Connection,
    out_dir: Path = EXPORTS_DIR,
) -> dict[str, object]:
    """Materialize validated JSON outputs for every ingested season and era."""
    generated_at = datetime.now(timezone.utc).isoformat()
    seasons = [r.season for r in list_seasons(conn)]

    _write_json(
        out_dir / "overview.json",
        {
            "generated_at": generated_at,
            "seasons": [asdict(r) for r in list_seasons(conn)],
            "circuits": list_circuits(conn),
        },
    )

    exported_files = 1
    for season in seasons:
        s_dir = out_dir / str(season)
        era = get_era_for_season(season)

        # 1. Cross-team results & races
        _write_json(s_dir / "races.json", [asdict(r) for r in list_races(conn, season)])
        results_ranking = get_cross_team_results_ranking(conn, season)
        _write_json(
            s_dir / "results_ranking.json",
            {
                "title": results_ranking["title"],
                "coverage": results_ranking["coverage"],
                "limit": results_ranking["limit"],
                "rows": [asdict(r) for r in results_ranking["rows"]],  # type: ignore[attr-defined]
            },
        )
        _write_json(s_dir / "points.json", [asdict(r) for r in get_driver_season_points(conn, season)])

        # 2. Teammate comparison
        _write_json(s_dir / "teammates.json", [asdict(r) for r in compare_teammates(conn, season)])

        # 3. Car pace (season & circuit)
        _write_json(s_dir / "car_pace.json", [asdict(r) for r in compute_car_pace(conn, [season])])
        _write_json(
            s_dir / "car_pace_by_circuit.json",
            [asdict(r) for r in compute_car_pace_by_circuit(conn, [season])],
        )

        # 4. Power units
        _write_json(s_dir / "power_units.json", [asdict(r) for r in compute_power_unit_table(conn, season)])

        # 5. Head-to-head (top 2 championship pair)
        try:
            h2h = get_top_two_head_to_head(conn, season)
            _write_json(s_dir / "head_to_head_top2.json", asdict(h2h))
        except ValueError:
            pass

        # 6. Driver component profiles
        driver_ids = [r.driver_id for r in get_driver_season_points(conn, season)]
        profiles = [asdict(get_driver_component_profile(conn, season, did)) for did in driver_ids]
        _write_json(
            s_dir / "driver_components.json",
            {
                "season": season,
                "era": era,
                "limit": "No overall driver rating; ratings are analytical results, not objective truth.",
                "drivers": profiles,
            },
        )

        # 7. Overtakes teammate comparison (if OpenF1 overtakes synced)
        ov_tm = compare_teammate_overtakes(conn, season)
        if ov_tm:
            _write_json(s_dir / "overtakes_teammates.json", [asdict(r) for r in ov_tm])

        exported_files += 9

    # Era-level season comparisons
    for era_name, (start, end) in ERAS.items():
        era_seasons = [s for s in seasons if start <= s <= end]
        if era_seasons:
            _write_json(
                out_dir / f"era_{era_name}.json",
                compare_seasons_report(conn, era_seasons),
            )
            exported_files += 1

    return {"generated_at": generated_at, "seasons": seasons, "files_written": exported_files, "out_dir": str(out_dir)}
