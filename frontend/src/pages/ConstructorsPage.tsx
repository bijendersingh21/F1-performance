import React, { useEffect, useState } from "react";
import { apiGet } from "../api/client";
import { ErrorPanel, LimitsBanner, LoadingPanel, WeatherBadge } from "../components/Common";
import type { CarPaceSummary, PowerUnitRow } from "../types/api";

interface ConstructorsPayload {
  season: number;
  era: string;
  include_flagged: boolean;
  car_pace: CarPaceSummary[];
  power_units: PowerUnitRow[];
  by_circuit: {
    circuit_id: string;
    circuit_name: string;
    weather_condition: string;
    constructor_id: string;
    constructor_name: string;
    team_color: string;
    quali_pace_score: number | null;
    race_pace_score: number | null;
    car_starts: number;
    mechanical_dnfs: number;
  }[];
  limits: string[];
}

export const ConstructorsPage: React.FC<{ season: number }> = ({ season }) => {
  const [data, setData] = useState<ConstructorsPayload | null>(null);
  const [includeFlagged, setIncludeFlagged] = useState(true);
  const [circuitFilter, setCircuitFilter] = useState("ALL");
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setData(null);
    setErr(null);
    apiGet<ConstructorsPayload>(`/api/constructors?season=${season}&include_flagged=${includeFlagged}`)
      .then(setData)
      .catch((e) => setErr(e.message));
  }, [season, includeFlagged]);

  if (err) return <ErrorPanel message={err} />;
  if (!data) return <LoadingPanel />;

  const circuits = Array.from(new Set(data.by_circuit.map((c) => c.circuit_name))).sort();
  const filteredCircuitRows =
    circuitFilter === "ALL"
      ? data.by_circuit.slice(0, 30)
      : data.by_circuit.filter((c) => c.circuit_name === circuitFilter);

  return (
    <div className="space-y-4">
      <div className="card-surface rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-bold uppercase text-[var(--heading)]">
            {season} Car Pace & Reliability
          </h2>
          <p className="text-xs text-[var(--muted-fg)]">
            Position-based scale [0, 1] · Dry (1.0) & mixed (0.5) feed main score; wet shown separately
          </p>
        </div>
        <label className="inline-flex items-center gap-2 text-xs font-semibold cursor-pointer">
          <input
            type="checkbox"
            checked={includeFlagged}
            onChange={(e) => setIncludeFlagged(e.target.checked)}
            className="accent-[var(--f1-red)]"
          />
          Include flagged unequal/team-order races
        </label>
      </div>

      {/* Car Pace Table */}
      <div className="card-surface rounded-2xl overflow-x-auto">
        <table className="w-full text-xs font-mono-tabular text-left">
          <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
            <tr>
              <th className="py-3 px-4">Constructor</th>
              <th className="py-3 px-3 text-right">Starts</th>
              <th className="py-3 px-3 text-right">Quali Pace (Dry/Mix)</th>
              <th className="py-3 px-3 text-right">Race Pace (Dry/Mix)</th>
              <th className="py-3 px-3 text-right">Wet Quali</th>
              <th className="py-3 px-3 text-right">Wet Race</th>
              <th className="py-3 px-3 text-right">Mech DNFs</th>
              <th className="py-3 px-4 text-right">Reliability</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {data.car_pace.map((c) => (
              <tr key={c.constructor_id} className="hover:bg-[var(--muted)]/40">
                <td className="py-3 px-4 font-sans font-semibold flex items-center gap-2.5">
                  <span className="h-4 w-1.5 rounded-full" style={{ backgroundColor: c.team_color }} />
                  {c.constructor_name}
                </td>
                <td className="py-3 px-3 text-right">{c.car_starts}</td>
                <td className="py-3 px-3 text-right">{c.quali_pace_score?.toFixed(3) ?? "—"}</td>
                <td className="py-3 px-3 text-right font-bold">{c.race_pace_score?.toFixed(3) ?? "—"}</td>
                <td className="py-3 px-3 text-right text-blue-400">
                  {c.wet_quali_pace_score !== null ? c.wet_quali_pace_score.toFixed(3) : "—"}
                </td>
                <td className="py-3 px-3 text-right text-blue-400">
                  {c.wet_race_pace_score !== null ? `${c.wet_race_pace_score.toFixed(3)} (${c.wet_races_count}R)` : "—"}
                </td>
                <td className="py-3 px-3 text-right">{c.mechanical_dnfs}</td>
                <td className="py-3 px-4 text-right">
                  {c.reliability_rate !== null ? `${(c.reliability_rate * 100).toFixed(1)}%` : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Power Units Table */}
      <div className="card-surface rounded-2xl p-5 space-y-3">
        <div>
          <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
            Power Units — Results by Supplier ({season})
          </h3>
          <p className="text-xs text-[var(--muted-fg)]">
            Descriptive table only — average points per customer team prevents supplier size distortion.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs font-mono-tabular text-left">
            <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
              <tr>
                <th className="py-2.5 px-3">Supplier</th>
                <th className="py-2.5 px-3 text-right">Teams</th>
                <th className="py-2.5 px-3 text-right">GP Points</th>
                <th className="py-2.5 px-3 text-right">Share</th>
                <th className="py-2.5 px-3 text-right">Avg / Team</th>
                <th className="py-2.5 px-3 text-right">Mech Ret / Start</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {data.power_units.map((pu) => (
                <tr key={pu.supplier_name}>
                  <td className="py-2.5 px-3 font-sans font-semibold">{pu.supplier_name}</td>
                  <td className="py-2.5 px-3 text-right">{pu.teams_count}</td>
                  <td className="py-2.5 px-3 text-right">{pu.total_gp_points}</td>
                  <td className="py-2.5 px-3 text-right">{(pu.points_share * 100).toFixed(1)}%</td>
                  <td className="py-2.5 px-3 text-right font-bold">{pu.avg_points_per_team.toFixed(1)}</td>
                  <td className="py-2.5 px-3 text-right">
                    {pu.mechanical_retirements}/{pu.car_starts} ({(pu.mechanical_retirements_per_start * 100).toFixed(1)}%)
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Per-Circuit Car Pace */}
      <div className="card-surface rounded-2xl p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
            Car Pace by Circuit
          </h3>
          <select
            value={circuitFilter}
            onChange={(e) => setCircuitFilter(e.target.value)}
            className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-3.5 py-1.5 text-xs text-[var(--fg)]"
          >
            <option value="ALL">All circuits (first 30 rows)</option>
            {circuits.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>

        <div className="max-h-72 overflow-y-auto overflow-x-auto">
          <table className="w-full text-xs font-mono-tabular text-left">
            <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
              <tr>
                <th className="py-2 px-3">Circuit</th>
                <th className="py-2 px-3">Weather</th>
                <th className="py-2 px-3">Constructor</th>
                <th className="py-2 px-3 text-right">Quali Score</th>
                <th className="py-2 px-3 text-right">Race Score</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {filteredCircuitRows.map((row, idx) => (
                <tr key={idx}>
                  <td className="py-2 px-3 font-sans">{row.circuit_name}</td>
                  <td className="py-2 px-3"><WeatherBadge weather={row.weather_condition} /></td>
                  <td className="py-2 px-3 font-sans font-semibold flex items-center gap-2">
                    <span className="h-3 w-1 rounded-full" style={{ backgroundColor: row.team_color }} />
                    {row.constructor_name}
                  </td>
                  <td className="py-2 px-3 text-right">{row.quali_pace_score?.toFixed(3) ?? "—"}</td>
                  <td className="py-2 px-3 text-right font-bold">{row.race_pace_score?.toFixed(3) ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <LimitsBanner limits={data.limits} />
    </div>
  );
};
