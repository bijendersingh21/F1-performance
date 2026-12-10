import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { apiGet } from "../api/client";
import { ErrorPanel, LimitsBanner, LoadingPanel, WeatherBadge } from "../components/Common";
import type { ComponentMetric, DriverComponentProfile, DriverStandingRow } from "../types/api";

interface DriverDetailPayload {
  profile: DriverComponentProfile;
  code: string;
  nationality: string | null;
  team_color: string;
  races: {
    race_id: string;
    round: number;
    race_name: string;
    weather_condition: string;
    team: string;
    quali_pos: number | null;
    grid: number | null;
    finish_pos: number | null;
    points: number;
    normalised_points: number;
    status: string;
    dnf_category: string;
    cause_uncertain: boolean;
  }[];
}

const ComponentCard: React.FC<{ metric: ComponentMetric; label: string; desc: string }> = ({
  metric,
  label,
  desc,
}) => (
  <div className="card-surface rounded-2xl p-4 flex flex-col justify-between">
    <div>
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs uppercase font-bold tracking-wider text-[var(--muted-fg)]">
          {label}
        </span>
        <span className="text-[10px] font-mono-tabular text-[var(--muted-fg)]">
          n={metric.sample_size}
        </span>
      </div>
      <div className="font-display text-2xl font-extrabold mt-1">
        {metric.value !== null ? metric.value : "—"}
      </div>
      <div className="text-[11px] font-mono-tabular text-[var(--ink-2)] mt-0.5">
        {metric.status === "OK" && metric.range_low !== null && metric.range_high !== null
          ? `Range [${metric.range_low}, ${metric.range_high}] (${metric.unit})`
          : metric.status}
      </div>
    </div>
    <p className="text-[11px] text-[var(--muted-fg)] mt-2">{desc}</p>
  </div>
);

export const DriversPage: React.FC<{ season: number }> = ({ season }) => {
  const { driverId } = useParams<{ driverId?: string }>();
  const [drivers, setDrivers] = useState<DriverStandingRow[]>([]);
  const [limitNote, setLimitNote] = useState("");
  const [search, setSearch] = useState("");
  const [teamFilter, setTeamFilter] = useState("ALL");
  const [detail, setDetail] = useState<DriverDetailPayload | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setErr(null);
    apiGet<{ drivers: DriverStandingRow[]; limit: string }>(`/api/drivers?season=${season}`)
      .then((res) => {
        setDrivers(res.drivers);
        setLimitNote(res.limit);
      })
      .catch((e) => setErr(e.message));
  }, [season]);

  useEffect(() => {
    if (!driverId) {
      setDetail(null);
      return;
    }
    setDetail(null);
    setErr(null);
    apiGet<DriverDetailPayload>(`/api/drivers/${season}/${driverId}`)
      .then(setDetail)
      .catch((e) => setErr(e.message));
  }, [season, driverId]);

  if (err) return <ErrorPanel message={err} />;

  if (driverId) {
    if (!detail) return <LoadingPanel />;
    const p = detail.profile;
    return (
      <div className="space-y-4">
        <div className="card-surface rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div
              className="h-14 w-14 rounded-full flex items-center justify-center font-display text-xl font-extrabold border-2"
              style={{ borderColor: detail.team_color, backgroundColor: "var(--muted)" }}
            >
              {detail.code}
            </div>
            <div>
              <Link to="/drivers" className="text-xs text-[var(--f1-red)] hover:underline">
                ← All {season} drivers
              </Link>
              <h2 className="font-display text-2xl sm:text-3xl font-extrabold uppercase text-[var(--heading)]">
                {p.driver_name}
              </h2>
              <p className="text-xs text-[var(--muted-fg)]">
                {season} · {p.starts} Grand Prix starts · No overall rating
              </p>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          <ComponentCard metric={p.qualifying} label="Qualifying" desc="Mean qualifying grid position (95% range)." />
          <ComponentCard metric={p.race} label="Race Pace / Points" desc="Normalised GP points per start." />
          <ComponentCard metric={p.consistency} label="Consistency" desc="Finish position std dev on non-mechanical starts." />
          <ComponentCard metric={p.racecraft} label="Racecraft" desc="Mean net positions gained (grid to finish)." />
          <ComponentCard metric={p.wet_weather} label="Wet Weather" desc="Wet/mixed session normalised points." />
          <ComponentCard metric={p.teammate_relative} label="Teammate-Relative" desc="Qualifying gap vs primary teammate (>=15 starts)." />
        </div>

        <div className="card-surface rounded-2xl overflow-x-auto">
          <table className="w-full text-xs font-mono-tabular text-left">
            <thead className="text-[var(--muted-fg)] border-b border-[var(--border)] uppercase">
              <tr>
                <th className="py-3 px-4">Rnd</th>
                <th className="py-3 px-3">Grand Prix</th>
                <th className="py-3 px-3">Weather</th>
                <th className="py-3 px-3 text-right">Quali</th>
                <th className="py-3 px-3 text-right">Grid</th>
                <th className="py-3 px-3 text-right">Finish</th>
                <th className="py-3 px-3 text-right">GP Pts</th>
                <th className="py-3 px-4 text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {detail.races.map((r) => (
                <tr key={r.race_id} className="hover:bg-[var(--muted)]/40">
                  <td className="py-2.5 px-4">{r.round}</td>
                  <td className="py-2.5 px-3 font-sans font-semibold">
                    <Link to={`/race-analysis/${r.race_id}`} className="hover:underline">
                      {r.race_name}
                    </Link>
                  </td>
                  <td className="py-2.5 px-3"><WeatherBadge weather={r.weather_condition} /></td>
                  <td className="py-2.5 px-3 text-right">{r.quali_pos ?? "—"}</td>
                  <td className="py-2.5 px-3 text-right">{r.grid ?? "—"}</td>
                  <td className="py-2.5 px-3 text-right font-bold">{r.finish_pos ?? "—"}</td>
                  <td className="py-2.5 px-3 text-right">{r.points}</td>
                  <td className="py-2.5 px-4 text-right">{r.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <LimitsBanner limits={p.limits} />
      </div>
    );
  }

  if (drivers.length === 0) return <LoadingPanel />;

  const teams = Array.from(new Set(drivers.map((d) => d.constructor_name))).sort();
  const filtered = drivers.filter((d) => {
    const matchesSearch =
      d.driver_name.toLowerCase().includes(search.toLowerCase()) ||
      d.code.toLowerCase().includes(search.toLowerCase());
    const matchesTeam = teamFilter === "ALL" || d.constructor_name === teamFilter;
    return matchesSearch && matchesTeam;
  });

  return (
    <div className="space-y-4">
      <div className="card-surface rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-bold uppercase text-[var(--heading)]">
            {season} Driver Results & Component Profiles
          </h2>
          <p className="text-xs text-[var(--muted-fg)]">
            {filtered.length} drivers shown · Click any driver for their 6 component metrics
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <input
            type="search"
            placeholder="Search drivers..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-3.5 py-1.5 text-xs text-[var(--fg)]"
          />
          <select
            value={teamFilter}
            onChange={(e) => setTeamFilter(e.target.value)}
            className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-3.5 py-1.5 text-xs text-[var(--fg)]"
          >
            <option value="ALL">All teams</option>
            {teams.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="card-surface rounded-2xl divide-y divide-[var(--border)]">
        {filtered.map((d) => (
          <Link
            key={d.driver_id}
            to={`/drivers/${d.driver_id}`}
            className="p-4 flex items-center justify-between gap-4 hover:bg-[var(--muted)]/50 transition-colors"
          >
            <div className="flex items-center gap-3.5 min-w-0">
              <span className="font-mono-tabular text-sm font-bold w-6 text-[var(--muted-fg)]">
                {d.rank}
              </span>
              <div
                className="h-10 w-10 rounded-full flex items-center justify-center font-mono-tabular text-xs font-bold border-2 shrink-0"
                style={{ borderColor: d.team_color, backgroundColor: "var(--muted)" }}
              >
                {d.code}
              </div>
              <div className="min-w-0">
                <div className="text-sm font-semibold truncate">{d.driver_name}</div>
                <div className="text-xs text-[var(--muted-fg)]">
                  {d.constructor_name} · {d.starts} starts · {d.podiums} podiums
                </div>
              </div>
            </div>
            <div className="text-right font-mono-tabular shrink-0">
              <div className="text-sm font-bold">{d.gp_points} pts</div>
              <div className="text-[11px] text-[var(--muted-fg)]">
                {d.wins} wins · norm {d.normalised_points.toFixed(2)}
              </div>
            </div>
          </Link>
        ))}
      </div>

      <LimitsBanner limits={[limitNote, "No overall driver rating; each driver page shows 6 separate component metrics."]} />
    </div>
  );
};
