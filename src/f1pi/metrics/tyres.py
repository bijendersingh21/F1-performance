"""Tyre analysis on clean stint laps (2022 onward, no fuel correction yet)."""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import Any

from scipy.stats import linregress


@dataclass(frozen=True)
class StintDegradationResult:
    driver_number: int
    stint_number: int
    compound: str
    tyre_age_start: int
    clean_laps_count: int
    slope_sec_per_lap: float  # Positive => slower with age; negative => fuel burn dominates
    r_squared: float
    limit_note: str


@dataclass(frozen=True)
class CircuitCompoundTyreSummary:
    circuit_short_name: str
    compound: str
    stints_count: int
    median_slope_sec_per_lap: float
    min_slope: float
    max_slope: float
    limit_note: str


def _neutralized_laps(race_control: list[dict[str, Any]]) -> set[int]:
    """Identify lap numbers affected by Safety Car, VSC, or Red Flag."""
    bad: set[int] = set()
    for ev in race_control:
        lap = ev.get("lap_number")
        if lap is None:
            continue
        cat = (ev.get("category") or "").upper()
        flag = (ev.get("flag") or "").upper()
        msg = (ev.get("message") or "").upper()
        if (
            "SAFETYCAR" in cat
            or "SAFETY CAR" in msg
            or "VIRTUAL SAFETY CAR" in msg
            or flag == "RED"
            or "RED FLAG" in msg
        ):
            bad.add(int(lap))
    return bad


def analyze_stint_tyre_trajectory(
    stints: list[dict[str, Any]],
    laps: list[dict[str, Any]],
    race_control: list[dict[str, Any]],
    pit: list[dict[str, Any]],
    min_clean_laps: int = 5,
) -> list[StintDegradationResult]:
    """Fit lap-time change with tyre age on clean laps within each stint (no fuel correction)."""
    sc_laps = _neutralized_laps(race_control)
    pit_in_laps = {
        (int(p["driver_number"]), int(p["lap_number"]))
        for p in pit
        if p.get("lap_number") is not None
    }

    laps_by_drv_lap: dict[tuple[int, int], dict[str, Any]] = {}
    for lp in laps:
        dn = lp.get("driver_number")
        ln = lp.get("lap_number")
        if dn is not None and ln is not None:
            laps_by_drv_lap[(int(dn), int(ln))] = lp

    results: list[StintDegradationResult] = []
    for st in stints:
        dn = st.get("driver_number")
        lap_start = st.get("lap_start")
        lap_end = st.get("lap_end")
        if dn is None or lap_start is None or lap_end is None:
            continue
        dn = int(dn)
        age_start = int(st.get("tyre_age_at_start") or 0)
        compound = str(st.get("compound") or "UNKNOWN")
        stint_num = int(st.get("stint_number") or 0)

        ages: list[float] = []
        durations: list[float] = []
        for lap_num in range(int(lap_start), int(lap_end) + 1):
            if lap_num in sc_laps or (dn, lap_num) in pit_in_laps:
                continue
            lp = laps_by_drv_lap.get((dn, lap_num))
            if not lp or lp.get("is_pit_out_lap") or lp.get("lap_duration") is None:
                continue
            dur = float(lp["lap_duration"])
            if dur <= 0:
                continue
            tyre_age = age_start + (lap_num - int(lap_start))
            ages.append(float(tyre_age))
            durations.append(dur)

        if len(ages) < min_clean_laps:
            continue

        sorted_d = sorted(durations)
        med = sorted_d[len(sorted_d) // 2]
        filtered = [(a, d) for a, d in zip(ages, durations) if d <= med * 1.15]
        if len(filtered) < min_clean_laps:
            continue

        f_ages = [a for a, _ in filtered]
        f_durs = [d for _, d in filtered]
        if len(set(f_ages)) < 2:
            continue

        reg = linregress(f_ages, f_durs)
        results.append(
            StintDegradationResult(
                driver_number=dn,
                stint_number=stint_num,
                compound=compound,
                tyre_age_start=age_start,
                clean_laps_count=len(filtered),
                slope_sec_per_lap=round(float(reg.slope), 4),
                r_squared=round(float(reg.rvalue ** 2), 4),
                limit_note="No fuel correction yet (2022 onward). Fuel burn can offset tyre wear.",
            )
        )

    return results


def aggregate_tyre_by_circuit_compound(
    session_stints: list[tuple[str, list[StintDegradationResult]]],
) -> list[CircuitCompoundTyreSummary]:
    """Aggregate clean-stint slopes by circuit and compound across sessions in one era."""
    grouped: dict[tuple[str, str], list[float]] = {}
    for circuit_name, stints in session_stints:
        for st in stints:
            grouped.setdefault((circuit_name, st.compound), []).append(st.slope_sec_per_lap)

    out: list[CircuitCompoundTyreSummary] = []
    for (circuit, compound), slopes in sorted(grouped.items()):
        out.append(
            CircuitCompoundTyreSummary(
                circuit_short_name=circuit,
                compound=compound,
                stints_count=len(slopes),
                median_slope_sec_per_lap=round(float(median(slopes)), 4),
                min_slope=round(min(slopes), 4),
                max_slope=round(max(slopes), 4),
                limit_note="No fuel correction yet (2022 onward).",
            )
        )
    return out
