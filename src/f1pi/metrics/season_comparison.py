"""Season comparison: per-component comparisons and results rankings inside one era."""

from __future__ import annotations

import sqlite3
from dataclasses import asdict

from f1pi.config import assert_single_era
from f1pi.metrics.car_pace import compute_car_pace
from f1pi.metrics.driver_components import get_driver_component_profile
from f1pi.metrics.explorer import get_cross_team_results_ranking
from f1pi.metrics.power_units import compute_power_unit_table


def compare_seasons_report(
    conn: sqlite3.Connection,
    seasons: list[int],
    driver_ids: list[str] | None = None,
) -> dict[str, object]:
    """Compare cross-team results, car pace, power units, and driver components inside one era."""
    era = assert_single_era(seasons)
    ordered = sorted(seasons)

    results_by_season = {
        s: [asdict(r) for r in get_cross_team_results_ranking(conn, s)["rows"]]  # type: ignore[index]
        for s in ordered
    }
    car_pace = [asdict(r) for r in compute_car_pace(conn, ordered)]
    power_units = {s: [asdict(r) for r in compute_power_unit_table(conn, s)] for s in ordered}

    component_profiles: dict[int, list[dict[str, object]]] = {}
    if driver_ids:
        for s in ordered:
            prof_list = []
            for did in driver_ids:
                try:
                    prof_list.append(asdict(get_driver_component_profile(conn, s, did)))
                except ValueError:
                    continue
            component_profiles[s] = prof_list

    return {
        "era": era,
        "seasons": ordered,
        "cross_team_results": results_by_season,
        "car_pace": car_pace,
        "power_units": power_units,
        "driver_components": component_profiles,
        "limits": [
            f"No comparison across regulation eras (restricted to {era}).",
            "Cross-team lists are results only, never 'best driver' rankings.",
        ],
    }
