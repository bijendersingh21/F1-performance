import React, { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { apiGet } from "../api/client";
import { QualiGridRaceChart, TyreStintsTimeline } from "../components/Charts";
import {
  TelemetryChannelStack,
  TrackMapSpeedSvg,
  type TelemetryTrace,
  type TrackPoint,
} from "../components/TelemetryCharts";
import { ErrorPanel, LimitsBanner, LoadingPanel, StatCard, WeatherBadge } from "../components/Common";
import type { QualiGridRaceRow, RaceSummary } from "../types/api";

interface RaceDetailPayload {
  race: {
    race_id: string;
    season: number;
    era: string;
    round: number;
    race_name: string;
    circuit_name: string;
    country: string;
    race_date: string;
    weather_condition: string;
    is_sprint_weekend: boolean;
  };
  overview_kpis: {
    winner: { driver_name: string; constructor_name: string; time_or_gap: string } | null;
    pole: { driver_name: string; constructor_name: string; best_time: string | null } | null;
    fastest_lap: { driver_name: string; fastest_lap_time: string | null } | null;
    biggest_mover: { driver_name: string; delta: number } | null;
    dnfs_count: number;
  };
  results: {
    position: number | null;
    position_text: string;
    driver_id: string;
    code: string;
    driver_name: string;
    constructor_name: string;
    team_color: string;
    grid: number | null;
    laps: number;
    gp_points: number;
    normalised_points: number;
    status: string;
    dnf_category: string;
    cause_uncertain: boolean;
    time_or_gap: string;
    fastest_lap_time: string | null;
  }[];
  qualifying: {
    position: number | null;
    driver_id: string;
    code: string;
    driver_name: string;
    constructor_name: string;
    team_color: string;
    q1: string | null;
    q2: string | null;
    q3: string | null;
    best: string | null;
    session_reached: string | null;
  }[];
  quali_grid_race: QualiGridRaceRow[];
  pit_stops: {
    driver_id: string;
    code: string;
    driver_name: string;
    stop_number: number;
    lap: number;
    duration_ms: number | null;
  }[];
  lap_traces: {
    driver_id: string;
    code: string;
    name: string;
    color: string;
    laps: { lap: number; time_sec: number }[];
    positions: { lap: number; position: number }[];
  }[];
  tyres: {
    stints: {
      driver_id: string;
      code: string;
      stint_number: number;
      compound: string;
      lap_start: number;
      lap_end: number;
    }[];
    degradation_slopes: {
      code: string;
      stint_number: number;
      compound: string;
      clean_laps_count: number;
      slope_sec_per_lap: number;
      r_squared: number;
    }[];
    limit: string;
  } | null;
  pit_strategy: {
    circuit_median_lane_sec: number | null;
    clean_stops_count: number;
    undercut_attempts: number;
    undercut_successes: number;
    overcut_attempts: number;
    overcut_successes: number;
    slow_stops: {
      code: string;
      lap_number: number;
      actual_lane_sec: number;
      slow_stop_cost_sec: number;
    }[];
    limit: string;
  } | null;
  overtakes: {
    calibrated_threshold_sec: number | null;
    passes_with_gap_count: number;
    pit_passes_filtered: number;
    driver_stats: {
      code: string;
      completed_overtakes: number;
      close_attempts_count: number;
      opportunities_count: number;
      opportunity_conversion: number | null;
    }[];
    limit: string;
  } | null;
  weather_series: {
    air_temp: number;
    track_temp: number;
    humidity: number;
    wind_speed: number;
    rainfall: number;
  }[];
  race_control: { lap: number | null; category: string; flag: string | null; message: string }[];
  sector_traps: {
    driver_number: number;
    driver_id: string;
    code: string;
    driver_name: string;
    team_color: string;
    best_s1: number | null;
    best_s2: number | null;
    best_s3: number | null;
    best_i1: number | null;
    best_i2: number | null;
    best_st: number | null;
    fastest_lap_number: number | null;
    fastest_lap_sec: number | null;
    available_laps: number[];
  }[];
  limits: string[];
}

interface TelemetryPayload {
  race_id: string;
  available: boolean;
  message: string;
  traces: TelemetryTrace[];
  track_map: TrackPoint[];
}

type Tab = "overview" | "results" | "qualifying" | "qgr" | "laps" | "telemetry" | "tyres" | "overtakes";

export const RaceAnalysisPage: React.FC<{
  season: number;
  onSeasonChange: (season: number) => void;
}> = ({ season, onSeasonChange }) => {
  const { raceId } = useParams<{ raceId?: string }>();
  const navigate = useNavigate();
  const [races, setRaces] = useState<RaceSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>(raceId || "");
  const [detail, setDetail] = useState<RaceDetailPayload | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [lapMode, setLapMode] = useState<"positions" | "times">("positions");
  const [hideOutliers, setHideOutliers] = useState(true);
  const [selectedDrivers, setSelectedDrivers] = useState<string[]>([]);
  const [telDrivers, setTelDrivers] = useState<string[]>([]);
  const [telLap, setTelLap] = useState<string>("fastest");
  const [telData, setTelData] = useState<TelemetryPayload | null>(null);
  const [telLoading, setTelLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (raceId) {
      const m = /^(\d{4})_/.exec(raceId);
      if (m) {
        const targetYear = Number(m[1]);
        if (targetYear >= 2022 && targetYear <= 2026 && targetYear !== season) {
          onSeasonChange(targetYear);
          return;
        }
      }
    }
    apiGet<{ races: RaceSummary[] }>(`/api/races?season=${season}`)
      .then((res) => {
        setRaces(res.races);
        if (raceId && res.races.some((r) => r.race_id === raceId)) {
          setSelectedId(raceId);
        } else if (res.races.length > 0) {
          const fallbackId = res.races[res.races.length - 1].race_id;
          setSelectedId(fallbackId);
          if (raceId) {
            navigate(`/race-analysis/${fallbackId}`, { replace: true });
          }
        }
      })
      .catch((e) => setErr(e.message));
  }, [season, raceId, onSeasonChange, navigate]);

  useEffect(() => {
    if (!selectedId) return;
    setDetail(null);
    setErr(null);
    apiGet<RaceDetailPayload>(`/api/races/${selectedId}`)
      .then((d) => {
        setDetail(d);
        setSelectedDrivers(d.results.slice(0, 4).map((r) => r.driver_id));
        setTelDrivers(d.results.slice(0, 2).map((r) => r.driver_id));
        setTelData(null);
      })
      .catch((e) => setErr(e.message));
  }, [selectedId]);

  useEffect(() => {
    if (tab !== "telemetry" || !selectedId || telDrivers.length === 0) return;
    setTelLoading(true);
    const lapQ = telLap !== "fastest" ? `&lap=${telLap}` : "";
    apiGet<TelemetryPayload>(
      `/api/races/${selectedId}/telemetry?drivers=${telDrivers.join(",")}${lapQ}`
    )
      .then(setTelData)
      .catch(() => setTelData(null))
      .finally(() => setTelLoading(false));
  }, [tab, selectedId, telDrivers, telLap]);

  if (err) return <ErrorPanel message={err} />;
  if (!detail) return <LoadingPanel />;

  const kpi = detail.overview_kpis;
  const toggleDriver = (did: string) =>
    setSelectedDrivers((prev) => (prev.includes(did) ? prev.filter((x) => x !== did) : [...prev, did]));

  return (
    <div className="space-y-4">
      {/* Hero Banner */}
      <div className="card-surface rounded-2xl p-5 relative overflow-hidden">
        <div className="f1-stripe-corner absolute top-0 right-0 w-32 h-20 pointer-events-none" />
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1.5">
              <span className="font-mono-tabular text-xs font-bold text-[var(--f1-red)]">
                ROUND {detail.race.round} · {detail.race.season}
              </span>
              <WeatherBadge weather={detail.race.weather_condition} />
              {detail.race.is_sprint_weekend && (
                <span className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-2 py-0.5 text-[11px]">
                  Sprint Excluded
                </span>
              )}
            </div>
            <h2 className="font-display text-2xl sm:text-3xl font-extrabold uppercase text-[var(--heading)]">
              {detail.race.race_name}
            </h2>
            <p className="text-xs text-[var(--muted-fg)] mt-1">
              {detail.race.circuit_name} ({detail.race.country}) · {detail.race.race_date}
            </p>
          </div>

          <select
            value={selectedId}
            onChange={(e) => {
              setSelectedId(e.target.value);
              navigate(`/race-analysis/${e.target.value}`);
            }}
            className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-4 py-2 text-sm font-medium text-[var(--fg)] cursor-pointer z-10"
          >
            {races.map((r) => (
              <option key={r.race_id} value={r.race_id}>
                R{r.round}: {r.race_name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Multi-Tab Pill Bar */}
      <div className="flex flex-wrap gap-1.5 p-1.5 rounded-[22px] bg-[var(--muted)] border border-[var(--border)]">
        {(
          [
            ["overview", "Overview"],
            ["results", "Results"],
            ["qualifying", "Qualifying"],
            ["qgr", "Quali to Race"],
            ["laps", "Positions & Laps"],
            ["telemetry", "Telemetry"],
            ["tyres", "Tyres & Pit Stops"],
            ["overtakes", "Overtakes & Weather"],
          ] as [Tab, string][]
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`px-3.5 py-1.5 rounded-full text-xs font-semibold transition-colors cursor-pointer ${
              tab === id
                ? "bg-[var(--f1-red)] text-white"
                : "text-[var(--ink-2)] hover:bg-[var(--card)]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <StatCard
              label="GP Winner"
              value={kpi.winner?.driver_name || "—"}
              sub={kpi.winner ? `${kpi.winner.constructor_name} · ${kpi.winner.time_or_gap}` : undefined}
            />
            <StatCard
              label="Pole Position"
              value={kpi.pole?.driver_name || "—"}
              sub={kpi.pole ? `${kpi.pole.constructor_name} · ${kpi.pole.best_time || ""}` : undefined}
            />
            <StatCard
              label="Fastest Lap"
              value={kpi.fastest_lap?.fastest_lap_time || "—"}
              sub={kpi.fastest_lap?.driver_name}
              accent="var(--fastest)"
            />
            <StatCard
              label="Biggest Mover"
              value={kpi.biggest_mover ? `${kpi.biggest_mover.driver_name}` : "—"}
              sub={kpi.biggest_mover ? `+${kpi.biggest_mover.delta} places` : undefined}
              accent="var(--gain)"
            />
            <StatCard label="Retirements (DNFs)" value={kpi.dnfs_count} sub="Mechanical / Incident / Other" />
          </div>

          <div className="card-surface rounded-2xl p-5">
            <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)] mb-3">
              Quali → Grid → Race Position Flow
            </h3>
            <QualiGridRaceChart rows={detail.quali_grid_race} />
          </div>
        </div>
      )}

      {tab === "results" && (
        <div className="card-surface rounded-2xl overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
              <tr>
                <th className="py-3 px-4">Pos</th>
                <th className="py-3 px-3">Driver</th>
                <th className="py-3 px-3">Team</th>
                <th className="py-3 px-3 text-right">Grid</th>
                <th className="py-3 px-3 text-right">Laps</th>
                <th className="py-3 px-3 text-right">Time / Status</th>
                <th className="py-3 px-3 text-right">GP Pts</th>
                <th className="py-3 px-4 text-right">Norm Pts</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)] font-mono-tabular text-xs">
              {detail.results.map((r) => (
                <tr key={r.driver_id} className="hover:bg-[var(--muted)]/50">
                  <td className="py-2.5 px-4 font-bold">{r.position_text}</td>
                  <td className="py-2.5 px-3 font-sans font-semibold flex items-center gap-2">
                    <span className="h-4 w-1 rounded-full" style={{ backgroundColor: r.team_color }} />
                    {r.driver_name}
                  </td>
                  <td className="py-2.5 px-3 font-sans text-[var(--muted-fg)]">{r.constructor_name}</td>
                  <td className="py-2.5 px-3 text-right">{r.grid ?? "—"}</td>
                  <td className="py-2.5 px-3 text-right">{r.laps}</td>
                  <td className="py-2.5 px-3 text-right">
                    {r.time_or_gap}
                    {r.cause_uncertain && r.dnf_category !== "finished" && (
                      <span className="ml-1.5 text-[10px] text-amber-400">({r.dnf_category}?)</span>
                    )}
                  </td>
                  <td className="py-2.5 px-3 text-right font-bold">{r.gp_points}</td>
                  <td className="py-2.5 px-4 text-right text-[var(--muted-fg)]">
                    {r.normalised_points.toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "qualifying" && (
        <div className="card-surface rounded-2xl overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
              <tr>
                <th className="py-3 px-4">Pos</th>
                <th className="py-3 px-3">Driver</th>
                <th className="py-3 px-3">Team</th>
                <th className="py-3 px-3 text-right">Q1</th>
                <th className="py-3 px-3 text-right">Q2</th>
                <th className="py-3 px-3 text-right">Q3</th>
                <th className="py-3 px-3 text-right">Best</th>
                <th className="py-3 px-4 text-right">Session</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)] font-mono-tabular text-xs">
              {detail.qualifying.map((q) => (
                <tr key={q.driver_id} className="hover:bg-[var(--muted)]/50">
                  <td className="py-2.5 px-4 font-bold">{q.position ?? "—"}</td>
                  <td className="py-2.5 px-3 font-sans font-semibold flex items-center gap-2">
                    <span className="h-4 w-1 rounded-full" style={{ backgroundColor: q.team_color }} />
                    {q.driver_name}
                  </td>
                  <td className="py-2.5 px-3 font-sans text-[var(--muted-fg)]">{q.constructor_name}</td>
                  <td className="py-2.5 px-3 text-right">{q.q1 ?? "—"}</td>
                  <td className="py-2.5 px-3 text-right">{q.q2 ?? "—"}</td>
                  <td className="py-2.5 px-3 text-right">{q.q3 ?? "—"}</td>
                  <td className="py-2.5 px-3 text-right font-bold">{q.best ?? "—"}</td>
                  <td className="py-2.5 px-4 text-right">{q.session_reached ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "qgr" && (
        <div className="card-surface rounded-2xl p-5">
          <QualiGridRaceChart rows={detail.quali_grid_race} />
        </div>
      )}

      {tab === "laps" && (
        <div className="card-surface rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex rounded-[22px] bg-[var(--muted)] p-1 border border-[var(--border)]">
              <button
                type="button"
                onClick={() => setLapMode("positions")}
                className={`px-3 py-1 rounded-full text-xs font-semibold cursor-pointer ${
                  lapMode === "positions" ? "bg-[var(--f1-red)] text-white" : "text-[var(--ink-2)]"
                }`}
              >
                Position by Lap
              </button>
              <button
                type="button"
                onClick={() => setLapMode("times")}
                className={`px-3 py-1 rounded-full text-xs font-semibold cursor-pointer ${
                  lapMode === "times" ? "bg-[var(--f1-red)] text-white" : "text-[var(--ink-2)]"
                }`}
              >
                Lap Times (sec)
              </button>
            </div>

            {lapMode === "times" && (
              <label className="inline-flex items-center gap-2 text-xs text-[var(--ink-2)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={hideOutliers}
                  onChange={(e) => setHideOutliers(e.target.checked)}
                  className="accent-[var(--f1-red)]"
                />
                Filter SC / Pit outliers (&gt;1.15x median)
              </label>
            )}
          </div>

          <div className="flex flex-wrap gap-1.5">
            {detail.lap_traces.map((t) => {
              const active = selectedDrivers.includes(t.driver_id);
              return (
                <button
                  key={t.driver_id}
                  type="button"
                  onClick={() => toggleDriver(t.driver_id)}
                  className={`px-2.5 py-1 rounded-full text-xs font-mono-tabular border cursor-pointer transition-opacity ${
                    active ? "opacity-100" : "opacity-40"
                  }`}
                  style={{
                    borderColor: t.color,
                    backgroundColor: active ? "var(--muted)" : "transparent",
                  }}
                >
                  {t.code}
                </button>
              );
            })}
          </div>

          {detail.lap_traces.length === 0 ? (
            <p className="text-sm text-[var(--muted-fg)] py-6 text-center">
              Lap-by-lap trace requires OpenF1 data (available from 2023 onward).
            </p>
          ) : lapMode === "positions" ? (
            (() => {
              const activeTraces = detail.lap_traces.filter((t) => selectedDrivers.includes(t.driver_id));
              const maxLap = Math.max(1, ...activeTraces.flatMap((t) => t.positions.map((p) => p.lap)));
              const width = 760;
              const height = 320;
              const padL = 36;
              const padR = 16;
              const padT = 16;
              const padB = 28;
              const xFor = (l: number) =>
                padL + ((l - 1) / Math.max(1, maxLap - 1)) * (width - padL - padR);
              const yFor = (p: number) => padT + ((p - 1) / 21) * (height - padT - padB);
              return (
                <svg viewBox={`0 0 ${width} ${height}`} className="w-full select-none">
                  {[1, 5, 10, 15, 20].map((p) => (
                    <g key={p}>
                      <line
                        x1={padL}
                        x2={width - padR}
                        y1={yFor(p)}
                        y2={yFor(p)}
                        stroke="var(--border)"
                        strokeDasharray="3 3"
                      />
                      <text x={padL - 8} y={yFor(p) + 4} textAnchor="end" fill="var(--muted-fg)" fontSize="10">
                        P{p}
                      </text>
                    </g>
                  ))}
                  {activeTraces.map((t) => {
                    const d = t.positions
                      .map((pt, idx) => `${idx === 0 ? "M" : "L"} ${xFor(pt.lap)} ${yFor(pt.position)}`)
                      .join(" ");
                    return <path key={t.driver_id} d={d} fill="none" stroke={t.color} strokeWidth={2} />;
                  })}
                </svg>
              );
            })()
          ) : (
            (() => {
              const activeTraces = detail.lap_traces.filter((t) => selectedDrivers.includes(t.driver_id));
              const allTimes = activeTraces
                .flatMap((t) => t.laps.map((l) => l.time_sec))
                .sort((a, b) => a - b);
              const med = allTimes.length ? allTimes[Math.floor(allTimes.length / 2)] : 90;
              const maxAllowed = hideOutliers ? med * 1.15 : Math.max(med, ...(allTimes.length ? allTimes : [100]));
              const filtered = activeTraces.map((t) => ({
                ...t,
                laps: t.laps.filter((l) => l.time_sec <= maxAllowed),
              }));
              const visibleTimes = filtered.flatMap((t) => t.laps.map((l) => l.time_sec));
              const minT = visibleTimes.length ? Math.floor(Math.min(...visibleTimes)) : 60;
              const maxT = visibleTimes.length ? Math.ceil(Math.max(...visibleTimes)) : 120;
              const span = Math.max(1, maxT - minT);
              const maxLap = Math.max(1, ...filtered.flatMap((t) => t.laps.map((l) => l.lap)));
              const width = 760;
              const height = 320;
              const padL = 44;
              const padR = 16;
              const padT = 16;
              const padB = 28;
              const xFor = (l: number) =>
                padL + ((l - 1) / Math.max(1, maxLap - 1)) * (width - padL - padR);
              const yFor = (sec: number) =>
                padT + (1 - (sec - minT) / span) * (height - padT - padB);

              return (
                <svg viewBox={`0 0 ${width} ${height}`} className="w-full select-none">
                  {[0, 0.25, 0.5, 0.75, 1].map((f) => {
                    const sec = minT + span * f;
                    return (
                      <g key={f}>
                        <line
                          x1={padL}
                          x2={width - padR}
                          y1={yFor(sec)}
                          y2={yFor(sec)}
                          stroke="var(--border)"
                          strokeDasharray="3 3"
                        />
                        <text x={padL - 6} y={yFor(sec) + 4} textAnchor="end" fill="var(--muted-fg)" fontSize="10" className="font-mono-tabular">
                          {sec.toFixed(1)}s
                        </text>
                      </g>
                    );
                  })}
                  {filtered.map((t) => {
                    const d = t.laps
                      .map((lp, idx) => `${idx === 0 ? "M" : "L"} ${xFor(lp.lap)} ${yFor(lp.time_sec)}`)
                      .join(" ");
                    return <path key={t.driver_id} d={d} fill="none" stroke={t.color} strokeWidth={1.8} />;
                  })}
                </svg>
              );
            })()
          )}
        </div>
      )}

      {tab === "telemetry" && (
        <div className="space-y-4">
          <div className="card-surface rounded-2xl p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
                  Car Telemetry & Track Map (Up to 3 Drivers)
                </h3>
                <p className="text-xs text-[var(--muted-fg)]">
                  On-demand OpenF1 car_data & location (2023+): Speed, Time Delta, Throttle, Brake, Gear, RPM, and Speed-Colored Track Map.
                </p>
              </div>
              <select
                value={telLap}
                onChange={(e) => setTelLap(e.target.value)}
                className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-3.5 py-1.5 text-xs font-mono-tabular text-[var(--fg)]"
              >
                <option value="fastest">Fastest clean lap (per driver)</option>
                {Array.from(
                  new Set(detail.sector_traps.flatMap((s) => s.available_laps))
                )
                  .sort((a, b) => a - b)
                  .map((ln) => (
                    <option key={ln} value={String(ln)}>
                      Lap {ln}
                    </option>
                  ))}
              </select>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {detail.results
                .filter((r) => detail.sector_traps.some((s) => s.driver_id === r.driver_id))
                .map((r) => {
                  const active = telDrivers.includes(r.driver_id);
                  return (
                    <button
                      key={r.driver_id}
                      type="button"
                      onClick={() =>
                        setTelDrivers((prev) =>
                          prev.includes(r.driver_id)
                            ? prev.length > 1
                              ? prev.filter((x) => x !== r.driver_id)
                              : prev
                            : prev.length < 3
                            ? [...prev, r.driver_id]
                            : [...prev.slice(1), r.driver_id]
                        )
                      }
                      className={`px-2.5 py-1 rounded-full text-xs font-mono-tabular border cursor-pointer transition-opacity ${
                        active ? "opacity-100 font-bold" : "opacity-45"
                      }`}
                      style={{
                        borderColor: r.team_color,
                        backgroundColor: active ? "var(--muted)" : "transparent",
                      }}
                    >
                      {r.code}
                    </button>
                  );
                })}
            </div>
          </div>

          {telLoading ? (
            <LoadingPanel label="Loading OpenF1 car telemetry & track map..." />
          ) : telData && telData.available ? (
            <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
              <div className="xl:col-span-8 card-surface rounded-2xl p-4">
                <TelemetryChannelStack traces={telData.traces} />
              </div>
              <div className="xl:col-span-4 space-y-4">
                <div className="card-surface rounded-2xl p-4">
                  <TrackMapSpeedSvg
                    points={telData.track_map}
                    label={telData.traces[0] ? `${telData.traces[0].code} L${telData.traces[0].lap_number}` : undefined}
                  />
                </div>
              </div>
            </div>
          ) : (
            <div className="card-surface rounded-2xl p-6 text-sm text-[var(--muted-fg)]">
              {telData?.message || "Car telemetry requires OpenF1 data (2023 onward)."}
            </div>
          )}

          {detail.sector_traps.length > 0 && (
            <div className="card-surface rounded-2xl p-5 overflow-x-auto">
              <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)] mb-3">
                Best Sectors & Speed Traps
              </h3>
              <table className="w-full text-xs font-mono-tabular text-left">
                <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
                  <tr>
                    <th className="py-2 px-3">Driver</th>
                    <th className="py-2 px-3 text-right">Fastest Lap</th>
                    <th className="py-2 px-3 text-right">Best S1</th>
                    <th className="py-2 px-3 text-right">Best S2</th>
                    <th className="py-2 px-3 text-right">Best S3</th>
                    <th className="py-2 px-3 text-right">I1 (km/h)</th>
                    <th className="py-2 px-3 text-right">I2 (km/h)</th>
                    <th className="py-2 px-3 text-right">Speed Trap</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {detail.sector_traps.map((st) => (
                    <tr key={st.driver_id}>
                      <td className="py-2 px-3 font-sans font-semibold flex items-center gap-2">
                        <span className="h-3 w-1 rounded-full" style={{ backgroundColor: st.team_color }} />
                        {st.driver_name}
                      </td>
                      <td className="py-2 px-3 text-right font-bold">
                        {st.fastest_lap_sec ? `${st.fastest_lap_sec.toFixed(3)}s (L${st.fastest_lap_number})` : "—"}
                      </td>
                      <td className="py-2 px-3 text-right">{st.best_s1?.toFixed(3) ?? "—"}</td>
                      <td className="py-2 px-3 text-right">{st.best_s2?.toFixed(3) ?? "—"}</td>
                      <td className="py-2 px-3 text-right">{st.best_s3?.toFixed(3) ?? "—"}</td>
                      <td className="py-2 px-3 text-right">{st.best_i1 ?? "—"}</td>
                      <td className="py-2 px-3 text-right">{st.best_i2 ?? "—"}</td>
                      <td className="py-2 px-3 text-right font-bold text-[var(--gain)]">{st.best_st ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === "tyres" && (
        <div className="space-y-4">
          {detail.tyres ? (
            <div className="card-surface rounded-2xl p-5 space-y-4">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
                  Stint Strategy & Compounds
                </h3>
                <span className="text-xs text-amber-400">{detail.tyres.limit}</span>
              </div>
              <TyreStintsTimeline stints={detail.tyres.stints} />

              {detail.tyres.degradation_slopes.length > 0 && (
                <div className="pt-4 border-t border-[var(--border)] overflow-x-auto">
                  <h4 className="text-xs uppercase font-semibold text-[var(--muted-fg)] mb-2">
                    Clean-Lap Stint Pace Slopes (sec/lap, No Fuel Correction)
                  </h4>
                  <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-6 gap-2 text-xs font-mono-tabular">
                    {detail.tyres.degradation_slopes.slice(0, 18).map((s, idx) => (
                      <div key={idx} className="rounded-xl bg-[var(--muted)] p-2.5 border border-[var(--border)]">
                        <div className="font-bold">
                          {s.code} · S{s.stint_number} ({s.compound[0]})
                        </div>
                        <div className={s.slope_sec_per_lap > 0 ? "text-[var(--loss)]" : "text-[var(--gain)]"}>
                          {s.slope_sec_per_lap >= 0 ? "+" : ""}
                          {s.slope_sec_per_lap.toFixed(3)}s/lap
                        </div>
                        <div className="text-[10px] text-[var(--muted-fg)]">{s.clean_laps_count} clean laps</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="card-surface rounded-2xl p-6 text-sm text-[var(--muted-fg)]">
              OpenF1 stint telemetry starts in 2023.
            </div>
          )}

          {detail.pit_strategy && (
            <div className="card-surface rounded-2xl p-5 space-y-3">
              <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
                Pit Stops & Strategy
              </h3>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <StatCard
                  label="Median Pit Loss"
                  value={detail.pit_strategy.circuit_median_lane_sec ? `${detail.pit_strategy.circuit_median_lane_sec}s` : "—"}
                  sub={`${detail.pit_strategy.clean_stops_count} clean stops`}
                />
                <StatCard
                  label="Undercut Success"
                  value={`${detail.pit_strategy.undercut_successes}/${detail.pit_strategy.undercut_attempts}`}
                  sub="Ahead after both stops"
                />
                <StatCard
                  label="Overcut Success"
                  value={`${detail.pit_strategy.overcut_successes}/${detail.pit_strategy.overcut_attempts}`}
                  sub="Ahead after both stops"
                />
                <StatCard label="Slowest Stop Cost" value={
                  detail.pit_strategy.slow_stops.length > 0
                    ? `+${Math.max(...detail.pit_strategy.slow_stops.map((s) => s.slow_stop_cost_sec)).toFixed(2)}s`
                    : "—"
                } sub="vs circuit median" />
              </div>
              <p className="text-xs text-[var(--muted-fg)]">{detail.pit_strategy.limit}</p>

              {detail.pit_strategy.slow_stops.length > 0 && (
                <div className="pt-3 border-t border-[var(--border)] max-h-64 overflow-y-auto overflow-x-auto">
                  <table className="w-full text-xs font-mono-tabular text-left">
                    <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
                      <tr>
                        <th className="py-2 px-3">Driver</th>
                        <th className="py-2 px-3 text-right">Lap</th>
                        <th className="py-2 px-3 text-right">Lane Duration</th>
                        <th className="py-2 px-3 text-right">Slow-Stop Cost (Δ)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)]">
                      {detail.pit_strategy.slow_stops
                        .slice()
                        .sort((a, b) => b.slow_stop_cost_sec - a.slow_stop_cost_sec)
                        .map((ss, idx) => (
                          <tr key={idx}>
                            <td className="py-1.5 px-3 font-bold">{ss.code}</td>
                            <td className="py-1.5 px-3 text-right">{ss.lap_number}</td>
                            <td className="py-1.5 px-3 text-right">{ss.actual_lane_sec.toFixed(2)}s</td>
                            <td
                              className={`py-1.5 px-3 text-right font-bold ${
                                ss.slow_stop_cost_sec > 0.5 ? "text-[var(--loss)]" : "text-[var(--gain)]"
                              }`}
                            >
                              {ss.slow_stop_cost_sec >= 0 ? "+" : ""}
                              {ss.slow_stop_cost_sec.toFixed(2)}s
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {!detail.pit_strategy && detail.pit_stops.length > 0 && (
            <div className="card-surface rounded-2xl p-5 overflow-x-auto">
              <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)] mb-3">
                Pit Stops
              </h3>
              <table className="w-full text-xs font-mono-tabular text-left">
                <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
                  <tr>
                    <th className="py-2 px-3">Driver</th>
                    <th className="py-2 px-3 text-right">Stop #</th>
                    <th className="py-2 px-3 text-right">Lap</th>
                    <th className="py-2 px-3 text-right">Duration</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {detail.pit_stops.map((ps, idx) => (
                    <tr key={idx}>
                      <td className="py-1.5 px-3 font-sans font-semibold">{ps.driver_name}</td>
                      <td className="py-1.5 px-3 text-right">{ps.stop_number}</td>
                      <td className="py-1.5 px-3 text-right">{ps.lap}</td>
                      <td className="py-1.5 px-3 text-right">
                        {ps.duration_ms ? `${(ps.duration_ms / 1000).toFixed(2)}s` : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === "overtakes" && (
        <div className="space-y-4">
          {detail.weather_series.length > 0 && (
            <div className="card-surface rounded-2xl p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
                  Weather Telemetry
                </h3>
                <div className="flex gap-3 text-xs font-mono-tabular">
                  <span className="text-orange-400">● Track °C</span>
                  <span className="text-blue-400">● Air °C</span>
                  <span className="text-sky-300">● Humidity %</span>
                </div>
              </div>
              {(() => {
                const ws = detail.weather_series;
                const width = 760;
                const height = 180;
                const padL = 38;
                const padR = 16;
                const padT = 14;
                const padB = 22;
                const xFor = (i: number) =>
                  padL + (i / Math.max(1, ws.length - 1)) * (width - padL - padR);
                const maxVal = Math.max(60, ...ws.map((w) => Math.max(w.track_temp || 0, w.humidity || 0)));
                const yFor = (v: number) => padT + (1 - v / maxVal) * (height - padT - padB);
                const pathFor = (fn: (w: (typeof ws)[0]) => number) =>
                  ws.map((w, i) => `${i === 0 ? "M" : "L"} ${xFor(i)} ${yFor(fn(w) || 0)}`).join(" ");
                return (
                  <svg viewBox={`0 0 ${width} ${height}`} className="w-full select-none">
                    {[0, 25, 50, 75].filter((v) => v <= maxVal).map((v) => (
                      <g key={v}>
                        <line x1={padL} x2={width - padR} y1={yFor(v)} y2={yFor(v)} stroke="var(--border)" strokeDasharray="3 3" />
                        <text x={padL - 6} y={yFor(v) + 4} textAnchor="end" fill="var(--muted-fg)" fontSize="9.5" className="font-mono-tabular">
                          {v}
                        </text>
                      </g>
                    ))}
                    <path d={pathFor((w) => w.track_temp)} fill="none" stroke="#fb923c" strokeWidth={2} />
                    <path d={pathFor((w) => w.air_temp)} fill="none" stroke="#60a5fa" strokeWidth={2} />
                    <path d={pathFor((w) => w.humidity)} fill="none" stroke="#7dd3fc" strokeWidth={1.5} strokeDasharray="4 3" />
                  </svg>
                );
              })()}
            </div>
          )}
          {detail.overtakes ? (
            <div className="card-surface rounded-2xl p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
                  Overtakes & Close Attempts
                </h3>
                <span className="font-mono-tabular text-xs text-[var(--muted-fg)]">
                  Pit-cycle passes filtered: {detail.overtakes.pit_passes_filtered}
                  {detail.overtakes.calibrated_threshold_sec &&
                    ` · Session tau = ${detail.overtakes.calibrated_threshold_sec}s`}
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-5 gap-2 text-xs font-mono-tabular">
                {detail.overtakes.driver_stats
                  .slice()
                  .sort((a, b) => b.completed_overtakes - a.completed_overtakes)
                  .map((d) => (
                    <div key={d.code} className="rounded-xl bg-[var(--muted)] p-3 border border-[var(--border)]">
                      <div className="font-bold text-sm">{d.code}</div>
                      <div className="text-[var(--gain)]">{d.completed_overtakes} passes</div>
                      {d.opportunities_count > 0 && (
                        <div className="text-[10px] text-[var(--muted-fg)]">
                          {d.close_attempts_count} close · {d.opportunities_count} opps
                        </div>
                      )}
                    </div>
                  ))}
              </div>
              <p className="text-xs text-[var(--muted-fg)]">{detail.overtakes.limit}</p>
            </div>
          ) : (
            <div className="card-surface rounded-2xl p-6 text-sm text-[var(--muted-fg)]">
              OpenF1 overtake data starts in 2023.
            </div>
          )}

          {detail.race_control.length > 0 && (
            <div className="card-surface rounded-2xl p-5">
              <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)] mb-3">
                Race Control Log
              </h3>
              <div className="max-h-64 overflow-y-auto divide-y divide-[var(--border)] text-xs">
                {detail.race_control.map((m, i) => (
                  <div key={i} className="py-2 flex items-start gap-3">
                    <span className="font-mono-tabular w-12 shrink-0 text-[var(--muted-fg)]">
                      {m.lap ? `L${m.lap}` : "PRE"}
                    </span>
                    <span className="font-semibold text-[var(--ink-2)] w-20 shrink-0">
                      {m.flag || m.category}
                    </span>
                    <span>{m.message}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      <LimitsBanner limits={detail.limits} />
    </div>
  );
};
