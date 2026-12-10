"""Pit-stop slow-stop cost, circuit/era clean median pit loss, and undercut/overcut success."""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import Any

from f1pi.metrics.tyres import _neutralized_laps


@dataclass(frozen=True)
class SlowStopCost:
    driver_number: int
    lap_number: int
    actual_lane_sec: float
    circuit_median_sec: float
    slow_stop_cost_sec: float  # Delta = L_actual - median(L_circuit)


@dataclass(frozen=True)
class PitStrategySummary:
    circuit_median_lane_sec: float | None
    clean_stops_count: int
    slow_stops: list[SlowStopCost]
    undercut_attempts: int
    undercut_successes: int
    undercut_success_rate: float | None
    overcut_attempts: int
    overcut_successes: int
    overcut_success_rate: float | None
    limit_note: str


@dataclass(frozen=True)
class CircuitEraPitBenchmark:
    era: str
    circuit_short_name: str
    clean_stops_count: int
    median_pit_loss_sec: float
    undercut_attempts: int
    undercut_successes: int
    undercut_success_rate: float | None
    overcut_attempts: int
    overcut_successes: int
    overcut_success_rate: float | None
    limit_note: str


def compute_pit_stop_metrics(
    pit: list[dict[str, Any]],
    race_control: list[dict[str, Any]],
    laps: list[dict[str, Any]],
    intervals: list[dict[str, Any]] | None = None,
    gap_threshold_sec: float = 3.0,
) -> PitStrategySummary:
    """Compute circuit median clean pit loss, slow-stop costs, and undercut/overcut rates."""
    sc_laps = _neutralized_laps(race_control)

    clean_lane_durations: list[float] = []
    clean_stops: list[tuple[int, int, float]] = []
    for p in pit:
        dn = p.get("driver_number")
        ln = p.get("lap_number")
        lane = p.get("lane_duration")
        if dn is None or ln is None or lane is None:
            continue
        dn, ln, lane = int(dn), int(ln), float(lane)
        if ln in sc_laps or lane <= 0:
            continue
        clean_lane_durations.append(lane)
        clean_stops.append((dn, ln, lane))

    med_lane = round(float(median(clean_lane_durations)), 3) if clean_lane_durations else None
    slow_stops: list[SlowStopCost] = []
    if med_lane is not None:
        for dn, ln, lane in clean_stops:
            slow_stops.append(
                SlowStopCost(
                    driver_number=dn,
                    lap_number=ln,
                    actual_lane_sec=round(lane, 3),
                    circuit_median_sec=med_lane,
                    slow_stop_cost_sec=round(lane - med_lane, 3),
                )
            )

    undercut_att = undercut_succ = 0
    overcut_att = overcut_succ = 0

    if laps:
        cum_time: dict[tuple[int, int], float] = {}
        by_drv: dict[int, list[tuple[int, float]]] = {}
        for lp in laps:
            dn = lp.get("driver_number")
            ln = lp.get("lap_number")
            dur = lp.get("lap_duration")
            if dn is not None and ln is not None and dur is not None:
                by_drv.setdefault(int(dn), []).append((int(ln), float(dur)))

        for dn, rows in by_drv.items():
            rows.sort()
            tot = 0.0
            for ln, dur in rows:
                tot += dur
                cum_time[(dn, ln)] = tot

        stops_sorted = sorted(clean_stops, key=lambda x: x[1])
        for i, (d_first, lap_first, _) in enumerate(stops_sorted):
            for d_second, lap_second, _ in stops_sorted[i + 1 :]:
                if d_first == d_second:
                    continue
                if not (1 <= (lap_second - lap_first) <= 3):
                    continue
                ref_lap = lap_first - 1
                t_first = cum_time.get((d_first, ref_lap))
                t_second = cum_time.get((d_second, ref_lap))
                after_lap = lap_second + 1
                a_first = cum_time.get((d_first, after_lap))
                a_second = cum_time.get((d_second, after_lap))
                if None in (t_first, t_second, a_first, a_second):
                    continue
                assert t_first is not None and t_second is not None and a_first is not None and a_second is not None
                gap_before = abs(t_first - t_second)
                if gap_before > gap_threshold_sec:
                    continue
                if t_first > t_second:
                    undercut_att += 1
                    if a_first < a_second:
                        undercut_succ += 1
                elif t_second > t_first:
                    overcut_att += 1
                    if a_second < a_first:
                        overcut_succ += 1

    return PitStrategySummary(
        circuit_median_lane_sec=med_lane,
        clean_stops_count=len(clean_stops),
        slow_stops=slow_stops,
        undercut_attempts=undercut_att,
        undercut_successes=undercut_succ,
        undercut_success_rate=round(undercut_succ / undercut_att, 4) if undercut_att > 0 else None,
        overcut_attempts=overcut_att,
        overcut_successes=overcut_succ,
        overcut_success_rate=round(overcut_succ / overcut_att, 4) if overcut_att > 0 else None,
        limit_note="Few attempts per circuit give wide ranges; SC/VSC/red-flag stops excluded.",
    )


def compute_circuit_era_pit_benchmarks(
    era: str,
    session_pit_summaries: list[tuple[str, PitStrategySummary]],
) -> list[CircuitEraPitBenchmark]:
    """Aggregate clean pit-stop medians and undercut/overcut attempts per circuit within an era."""
    grouped: dict[str, list[PitStrategySummary]] = {}
    for circuit_name, summary in session_pit_summaries:
        grouped.setdefault(circuit_name, []).append(summary)

    out: list[CircuitEraPitBenchmark] = []
    for circuit, items in sorted(grouped.items()):
        lanes = [s.actual_lane_sec for item in items for s in item.slow_stops]
        if not lanes:
            continue
        uc_att = sum(item.undercut_attempts for item in items)
        uc_succ = sum(item.undercut_successes for item in items)
        oc_att = sum(item.overcut_attempts for item in items)
        oc_succ = sum(item.overcut_successes for item in items)
        out.append(
            CircuitEraPitBenchmark(
                era=era,
                circuit_short_name=circuit,
                clean_stops_count=len(lanes),
                median_pit_loss_sec=round(float(median(lanes)), 3),
                undercut_attempts=uc_att,
                undercut_successes=uc_succ,
                undercut_success_rate=round(uc_succ / uc_att, 4) if uc_att > 0 else None,
                overcut_attempts=oc_att,
                overcut_successes=oc_succ,
                overcut_success_rate=round(oc_succ / oc_att, 4) if oc_att > 0 else None,
                limit_note="Few attempts per circuit give wide ranges; SC/VSC/red-flag stops excluded.",
            )
        )
    return out
