"""Command-line interface for F1 Performance Intelligence."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from f1pi.config import DEFAULT_DB_PATH, END_YEAR, RAW_JOLPICA_DIR, START_YEAR
from f1pi.export import EXPORTS_DIR, export_all_analytics
from f1pi.ingest.jolpica import fetch_season
from f1pi.ingest.openf1 import (
    RAW_OPENF1_DIR,
    fetch_openf1_season_sessions,
    fetch_openf1_session_bundle,
)
from f1pi.ingest.openf1_sync import sync_openf1_to_db
from f1pi.ingest.rebuild import rebuild_database
from f1pi.metrics.car_pace import compute_car_pace
from f1pi.metrics.driver_components import get_driver_component_profile
from f1pi.metrics.explorer import get_cross_team_results_ranking
from f1pi.metrics.h2h import compare_head_to_head, get_top_two_head_to_head
from f1pi.metrics.overtakes import calibrate_opportunity_threshold, collect_pre_pass_gaps, compute_overtake_metrics
from f1pi.metrics.pitstops import compute_circuit_era_pit_benchmarks, compute_pit_stop_metrics
from f1pi.metrics.points import (
    get_driver_season_points,
    verify_official_standings_reconciliation,
)
from f1pi.metrics.power_units import compute_power_unit_table
from f1pi.metrics.season_comparison import compare_seasons_report
from f1pi.metrics.teammates import compare_teammates
from f1pi.metrics.tyres import aggregate_tyre_by_circuit_compound, analyze_stint_tyre_trajectory

app = typer.Typer(help="F1 Performance Intelligence CLI (2022-2026 descriptive analytics).")
console = Console(width=140)


@app.command()
def fetch(
    season: int = typer.Argument(..., help="Season year to fetch (2022-2026)."),
    force: bool = typer.Option(False, help="Re-fetch even if raw cache exists."),
    pitstops: bool = typer.Option(False, help="Also fetch per-round pit stops (slower, rate-limited)."),
) -> None:
    """Fetch and cache one season's raw JSON data from the Jolpica API."""
    if season < START_YEAR or season > END_YEAR:
        raise typer.BadParameter(f"Season must be between {START_YEAR} and {END_YEAR}.")
    out_dir = fetch_season(season, raw_root=RAW_JOLPICA_DIR, force=force, include_pitstops=pitstops)
    console.print(f"[green]Cached season {season} raw data at:[/green] {out_dir}")


@app.command()
def rebuild(
    db_path: Path = typer.Option(DEFAULT_DB_PATH, help="Target SQLite database path."),
) -> None:
    """Rebuild the entire SQLite database deterministically from cached raw JSON."""
    seasons = rebuild_database(raw_root=RAW_JOLPICA_DIR, db_path=db_path)
    console.print(f"[green]Rebuilt {db_path} for seasons:[/green] {seasons}")


@app.command()
def teammates(
    season: int = typer.Argument(..., help="Season year (2022-2026)."),
    constructor: Optional[str] = typer.Option(None, help="Filter by constructor_id."),
    as_json: bool = typer.Option(False, "--json", help="Emit full JSON output."),
    db_path: Path = typer.Option(DEFAULT_DB_PATH, help="SQLite database path."),
) -> None:
    """Show single-season teammate comparisons (detailed view gated at >= 15 shared starts)."""
    with sqlite3.connect(db_path) as conn:
        rows = compare_teammates(conn, season, constructor_id=constructor)

    if as_json:
        console.print_json(json.dumps([asdict(r) for r in rows], indent=2))
        return

    table = Table(title=f"Teammate Comparison — {season} (GP Only, >= 15 Shared Starts Gate)")
    table.add_column("Team", no_wrap=True)
    table.add_column("Pair", no_wrap=True)
    table.add_column("Starts", justify="right", no_wrap=True)
    table.add_column("Quali H2H", justify="right", no_wrap=True)
    table.add_column("Race H2H*", justify="right", no_wrap=True)
    table.add_column("Quali Gap (A - B)", justify="right", no_wrap=True)
    table.add_column("95% Range", justify="right", no_wrap=True)
    table.add_column("Sess Diff", justify="right", no_wrap=True)
    table.add_column("Status", no_wrap=True)

    for r in rows:
        pair = f"{r.driver_a_name} vs {r.driver_b_name}"
        q_h2h = f"{r.quali_h2h_a}-{r.quali_h2h_b}"
        r_h2h = f"{r.race_h2h_a}-{r.race_h2h_b}"
        if r.detailed_available and r.qualifying_gap is not None:
            qg = r.qualifying_gap
            gap_str = f"{qg.mean_gap_sec:+.3f}s"
            rng_str = f"[{qg.range_low_sec:+.3f}, {qg.range_high_sec:+.3f}]s"
            if qg.stability_warning:
                rng_str += " (widened)"
            sess_str = f"{qg.session_mismatch_count}/{qg.n_races}"
        else:
            gap_str = "-"
            rng_str = "-"
            sess_str = "-"

        table.add_row(
            r.constructor_name,
            pair,
            str(r.shared_starts),
            q_h2h,
            r_h2h,
            gap_str,
            rng_str,
            sess_str,
            r.status_message,
        )
    console.print(table)
    console.print(
        "[dim]*Race H2H excludes mechanical retirements and DSQs; incident retirements remain with cause uncertain.[/dim]"
    )


@app.command("car-pace")
def car_pace(
    season: int = typer.Argument(..., help="Season year (2022-2026)."),
    db_path: Path = typer.Option(DEFAULT_DB_PATH, help="SQLite database path."),
) -> None:
    """Show position-based Car Pace scores and separate Reliability per constructor."""
    with sqlite3.connect(db_path) as conn:
        rows = compute_car_pace(conn, [season])

    table = Table(title=f"Car Pace & Reliability — {season}")
    table.add_column("Constructor")
    table.add_column("Starts", justify="right")
    table.add_column("Quali Pace", justify="right")
    table.add_column("Race Pace", justify="right")
    table.add_column("Mech DNFs", justify="right")
    table.add_column("Reliability", justify="right")

    for r in rows:
        table.add_row(
            r.constructor_name,
            str(r.car_starts),
            f"{r.quali_pace_score:.3f}" if r.quali_pace_score is not None else "-",
            f"{r.race_pace_score:.3f}" if r.race_pace_score is not None else "-",
            str(r.mechanical_dnfs),
            f"{r.reliability_rate:.1%}" if r.reliability_rate is not None else "-",
        )
    console.print(table)


@app.command("power-units")
def power_units(
    season: int = typer.Argument(..., help="Season year (2022-2026)."),
    db_path: Path = typer.Option(DEFAULT_DB_PATH, help="SQLite database path."),
) -> None:
    """Show descriptive Power Unit manufacturer results table for one season."""
    with sqlite3.connect(db_path) as conn:
        rows = compute_power_unit_table(conn, season)

    table = Table(title=f"Power Unit Results by Supplier — {season}")
    table.add_column("Supplier")
    table.add_column("Teams", justify="right")
    table.add_column("GP Points", justify="right")
    table.add_column("Share", justify="right")
    table.add_column("Avg / Team", justify="right")
    table.add_column("Mech DNF / Start", justify="right")

    for r in rows:
        table.add_row(
            r.supplier_name,
            str(r.teams_count),
            f"{r.total_gp_points:.0f}",
            f"{r.points_share:.1%}",
            f"{r.avg_points_per_team:.1f}",
            f"{r.mechanical_retirements}/{r.car_starts} ({r.mechanical_retirements_per_start:.1%})",
        )
    console.print(table)
    console.print("[dim]Limit: Results by supplier, not engine quality.[/dim]")


@app.command()
def verify(
    season: int = typer.Argument(..., help="Season year to verify against official standings."),
    db_path: Path = typer.Option(DEFAULT_DB_PATH, help="SQLite database path."),
) -> None:
    """Reconcile GP points + Sprint points against official driver standings."""
    with sqlite3.connect(db_path) as conn:
        mismatches = verify_official_standings_reconciliation(conn, season)
        standings = get_driver_season_points(conn, season)

    if mismatches:
        console.print(f"[red]Found {len(mismatches)} standings mismatches in {season}:[/red]")
        console.print_json(json.dumps(mismatches, indent=2))
        raise typer.Exit(code=1)

    console.print(
        f"[green]Verified {season}: all {len(standings)} drivers reconcile (GP + Sprint == Official Standings).[/green]"
    )


@app.command()
def h2h(
    season: int = typer.Argument(..., help="Season year (2022-2026)."),
    driver_a: Optional[str] = typer.Option(None, help="First driver_id."),
    driver_b: Optional[str] = typer.Option(None, help="Second driver_id."),
    db_path: Path = typer.Option(DEFAULT_DB_PATH, help="SQLite database path."),
) -> None:
    """Head-to-head comparison (defaults to top two in the championship)."""
    with sqlite3.connect(db_path) as conn:
        if driver_a and driver_b:
            res = compare_head_to_head(conn, season, driver_a, driver_b)
        else:
            res = get_top_two_head_to_head(conn, season)
    console.print_json(json.dumps(asdict(res), indent=2))


@app.command()
def driver(
    season: int = typer.Argument(..., help="Season year (2022-2026)."),
    driver_id: str = typer.Argument(..., help="Driver ID (e.g. 'verstappen', 'norris')."),
    db_path: Path = typer.Option(DEFAULT_DB_PATH, help="SQLite database path."),
) -> None:
    """Show component ratings for one driver in one season (no overall rating)."""
    with sqlite3.connect(db_path) as conn:
        prof = get_driver_component_profile(conn, season, driver_id)
    console.print_json(json.dumps(asdict(prof), indent=2))


@app.command()
def results(
    season: int = typer.Argument(..., help="Season year (2022-2026)."),
    db_path: Path = typer.Option(DEFAULT_DB_PATH, help="SQLite database path."),
) -> None:
    """Show cross-team Grand Prix results rankings (never called 'best driver')."""
    with sqlite3.connect(db_path) as conn:
        data = get_cross_team_results_ranking(conn, season)
    table = Table(title=str(data["title"]))
    table.add_column("Driver", no_wrap=True)
    table.add_column("Constructors")
    table.add_column("Starts", justify="right")
    table.add_column("Wins", justify="right")
    table.add_column("Poles", justify="right")
    table.add_column("Podiums", justify="right")
    table.add_column("GP Pts", justify="right")
    table.add_column("Norm Pts", justify="right")
    for r in data["rows"]:  # type: ignore[attr-defined]
        table.add_row(
            r.driver_name,
            r.constructors,
            str(r.starts),
            str(r.wins),
            str(r.poles),
            str(r.podiums),
            f"{r.gp_points:.0f}",
            f"{r.normalised_points:.2f}",
        )
    console.print(table)
    console.print(f"[dim]{data['limit']}[/dim]")


@app.command("openf1-fetch")
def openf1_fetch(
    year: int = typer.Argument(..., help="Season year (2023-2026)."),
    session_index: int = typer.Option(0, help="0-based Race session index to fetch (or -1 for all)."),
    intervals: bool = typer.Option(True, help="Fetch interval samples for overtake calibration."),
) -> None:
    """Fetch and cache OpenF1 Race sessions and bundle data."""
    sessions = fetch_openf1_season_sessions(year, raw_root=RAW_OPENF1_DIR)
    if not sessions:
        console.print(f"[yellow]No OpenF1 Race sessions found for {year}.[/yellow]")
        return
    targets = sessions if session_index < 0 else [sessions[session_index]]
    for s in targets:
        sk = int(s["session_key"])
        out = fetch_openf1_session_bundle(year, sk, raw_root=RAW_OPENF1_DIR, include_intervals=intervals)
        console.print(f"[green]Cached OpenF1 session {sk} ({s.get('circuit_short_name')}) at:[/green] {out}")


@app.command("openf1-analyze")
def openf1_analyze(
    year: int = typer.Argument(..., help="Season year (2023-2026)."),
    session_key: int = typer.Argument(..., help="OpenF1 session_key."),
) -> None:
    """Run Tyres, Pit Stops, and Overtakes calibration on a cached OpenF1 session."""
    sess_dir = RAW_OPENF1_DIR / str(year) / str(session_key)
    def _load(name: str) -> list[dict]:
        p = sess_dir / f"{name}.json"
        return json.loads(p.read_text(encoding="utf-8")).get("data", []) if p.exists() else []

    stints = _load("stints")
    laps = _load("laps")
    rc = _load("race_control")
    pit = _load("pit")
    overtakes = _load("overtakes")
    intervals = _load("intervals")

    tyre_res = analyze_stint_tyre_trajectory(stints, laps, rc, pit)
    pit_res = compute_pit_stop_metrics(pit, rc, laps, intervals)
    ov_res = compute_overtake_metrics(overtakes, intervals)

    console.print(f"[bold]OpenF1 Session {session_key} ({year})[/bold]")
    console.print(f"Tyres: {len(tyre_res)} clean stints analyzed (No fuel correction yet).")
    console.print(
        f"Pit Stops: {pit_res.clean_stops_count} clean stops, median lane={pit_res.circuit_median_lane_sec}s, "
        f"undercut={pit_res.undercut_successes}/{pit_res.undercut_attempts}, "
        f"overcut={pit_res.overcut_successes}/{pit_res.overcut_attempts}."
    )
    console.print(
        f"Overtakes: {ov_res.passes_with_gap_count} passes with pre-pass gap; "
        f"calibrated tau={ov_res.calibrated_threshold_sec}s (P>=0.90); "
        f"{len(ov_res.driver_stats)} drivers scored."
    )


@app.command("openf1-sync")
def openf1_sync(
    tau: Optional[float] = typer.Option(None, help="Optional fixed opportunity threshold tau in seconds."),
    db_path: Path = typer.Option(DEFAULT_DB_PATH, help="SQLite database path."),
) -> None:
    """Sync cached OpenF1 weather, pit_stops, lap_times, and overtakes into SQLite."""
    with sqlite3.connect(db_path) as conn:
        stats = sync_openf1_to_db(conn, raw_root=RAW_OPENF1_DIR, opportunity_threshold_sec=tau)
    console.print(f"[green]OpenF1 sync complete:[/green] {stats}")


@app.command("openf1-era-report")
def openf1_era_report(
    year: int = typer.Argument(..., help="Season year (2023-2026) to summarize across cached OpenF1 sessions."),
    out_path: Optional[Path] = typer.Option(None, help="Optional JSON output path."),
) -> None:
    """Calibrate era/season overtake threshold tau and summarize tyres & pit stops across cached OpenF1 sessions."""
    year_dir = RAW_OPENF1_DIR / str(year)
    sessions_file = year_dir / "sessions.json"
    if not sessions_file.exists():
        raise typer.BadParameter(f"No OpenF1 sessions cached for {year}. Run openf1-fetch first.")

    sessions = json.loads(sessions_file.read_text(encoding="utf-8")).get("sessions", [])
    sess_meta = {int(s["session_key"]): s for s in sessions if s.get("session_key")}

    all_pre_gaps: list[float] = []
    pit_filtered_total = 0
    tyre_sessions = []
    pit_sessions = []

    for sdir in sorted(year_dir.iterdir()):
        if not sdir.is_dir() or not sdir.name.isdigit():
            continue
        sk = int(sdir.name)
        circuit = (sess_meta.get(sk) or {}).get("circuit_short_name") or str(sk)

        def _load(name: str) -> list[dict]:
            p = sdir / f"{name}.json"
            return json.loads(p.read_text(encoding="utf-8")).get("data", []) if p.exists() else []

        stints = _load("stints")
        laps = _load("laps")
        rc = _load("race_control")
        pit = _load("pit")
        overtakes = _load("overtakes")
        intervals = _load("intervals")

        if stints and laps:
            tyre_sessions.append((circuit, analyze_stint_tyre_trajectory(stints, laps, rc, pit)))
        if pit:
            pit_sessions.append((circuit, compute_pit_stop_metrics(pit, rc, laps, intervals)))
        if overtakes and intervals:
            gaps, filtered = collect_pre_pass_gaps(overtakes, intervals, pit=pit)
            all_pre_gaps.extend(gaps)
            pit_filtered_total += filtered

    calibrated_tau = None
    if all_pre_gaps:
        all_pre_gaps.sort()
        q_idx = min(len(all_pre_gaps) - 1, int(0.90 * (len(all_pre_gaps) - 1) + 0.9999))
        calibrated_tau = round(all_pre_gaps[q_idx], 3)

    era_label = "ground_effect_2022_2025" if year <= 2025 else "regs_2026"
    report = {
        "year": year,
        "era": era_label,
        "sessions_analyzed": len(pit_sessions),
        "overtake_calibration": {
            "on_track_passes_matched": len(all_pre_gaps),
            "pit_passes_filtered": pit_filtered_total,
            "calibrated_tau_sec": calibrated_tau,
        },
        "pit_benchmarks": [asdict(b) for b in compute_circuit_era_pit_benchmarks(era_label, pit_sessions)],
        "tyre_benchmarks": [asdict(t) for t in aggregate_tyre_by_circuit_compound(tyre_sessions)],
    }
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        console.print(f"[green]Wrote OpenF1 report to:[/green] {out_path}")
    else:
        console.print(
            f"[bold]{year} OpenF1 Report:[/bold] {len(pit_sessions)} sessions, "
            f"tau={calibrated_tau}s ({len(all_pre_gaps)} on-track passes, {pit_filtered_total} pit-cycle passes filtered), "
            f"{len(report['pit_benchmarks'])} circuits, {len(report['tyre_benchmarks'])} tyre/circuit groups."
        )


@app.command("season-compare")
def season_compare(
    seasons: list[int] = typer.Argument(..., help="Two or more seasons inside the same regulation era."),
    db_path: Path = typer.Option(DEFAULT_DB_PATH, help="SQLite database path."),
) -> None:
    """Compare seasons strictly within one regulation era."""
    with sqlite3.connect(db_path) as conn:
        rep = compare_seasons_report(conn, seasons)
    console.print(
        f"[green]Era {rep['era']} ({rep['seasons']}):[/green] "
        f"{len(rep['car_pace'])} constructor-season pace rows computed."
    )


@app.command()
def export(
    out_dir: Path = typer.Option(EXPORTS_DIR, help="Output directory for validated JSON exports."),
    db_path: Path = typer.Option(DEFAULT_DB_PATH, help="SQLite database path."),
) -> None:
    """Export validated analytical outputs for all seasons and eras to JSON."""
    with sqlite3.connect(db_path) as conn:
        summary = export_all_analytics(conn, out_dir=out_dir)
    console.print(f"[green]Exported analytics:[/green] {summary}")


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", help="Bind host."),
    port: int = typer.Option(8000, help="Bind port."),
    reload: bool = typer.Option(False, help="Enable auto-reload for development."),
) -> None:
    """Start the production FastAPI server (serves API and compiled frontend)."""
    import uvicorn

    uvicorn.run("f1pi.api.app:app", host=host, port=port, reload=reload)


if __name__ == "__main__":
    app()

