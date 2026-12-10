import React, { useEffect, useState } from "react";
import { apiGet } from "../api/client";
import { ErrorPanel, LimitsBanner, LoadingPanel } from "../components/Common";
import type { DriverStandingRow } from "../types/api";

interface H2HPayload {
  season: number;
  era: string;
  driver_a_id: string;
  driver_a_name: string;
  driver_a_team: string;
  driver_a_team_position: number | null;
  driver_a_team_race_pace: number | null;
  driver_a_color: string;
  driver_b_id: string;
  driver_b_name: string;
  driver_b_team: string;
  driver_b_team_position: number | null;
  driver_b_team_race_pace: number | null;
  driver_b_color: string;
  reason: string;
  available: boolean;
  status_message: string;
  shared_races: number;
  quali_h2h_a: number;
  quali_h2h_b: number;
  race_h2h_a: number;
  race_h2h_b: number;
  wins_a: number;
  wins_b: number;
  podiums_a: number;
  podiums_b: number;
  gp_points_a: number;
  gp_points_b: number;
  normalised_points_a: number;
  normalised_points_b: number;
  shared_circuit_results: {
    race_id: string;
    round: number;
    circuit_name: string;
    quali_pos_a: number | null;
    quali_pos_b: number | null;
    race_pos_a: number | null;
    race_pos_b: number | null;
    status_a: string;
    status_b: string;
  }[];
  limits: string[];
}

export const HeadToHeadPage: React.FC<{ season: number }> = ({ season }) => {
  const [drivers, setDrivers] = useState<DriverStandingRow[]>([]);
  const [driverA, setDriverA] = useState<string>("");
  const [driverB, setDriverB] = useState<string>("");
  const [data, setData] = useState<H2HPayload | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    apiGet<{ drivers: DriverStandingRow[] }>(`/api/drivers?season=${season}`)
      .then((res) => {
        setDrivers(res.drivers);
        if (res.drivers.length >= 2) {
          setDriverA(res.drivers[0].driver_id);
          setDriverB(res.drivers[1].driver_id);
        }
      })
      .catch((e) => setErr(e.message));
  }, [season]);

  useEffect(() => {
    if (!driverA || !driverB) return;
    setErr(null);
    apiGet<H2HPayload>(`/api/h2h?season=${season}&driver_a=${driverA}&driver_b=${driverB}`)
      .then(setData)
      .catch((e) => setErr(e.message));
  }, [season, driverA, driverB]);

  if (err) return <ErrorPanel message={err} />;
  if (!data) return <LoadingPanel />;

  return (
    <div className="space-y-4">
      <div className="card-surface rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-bold uppercase text-[var(--heading)]">
            Head-to-Head Comparison ({season})
          </h2>
          <p className="text-xs text-[var(--muted-fg)]">
            Defaults to championship top two; select any two drivers to inspect shared circuits with team pace context.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={driverA}
            onChange={(e) => setDriverA(e.target.value)}
            className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-3.5 py-1.5 text-xs text-[var(--fg)]"
          >
            {drivers.map((d) => (
              <option key={d.driver_id} value={d.driver_id}>
                {d.driver_name} ({d.constructor_name})
              </option>
            ))}
          </select>
          <span className="text-xs text-[var(--muted-fg)] font-semibold">vs</span>
          <select
            value={driverB}
            onChange={(e) => setDriverB(e.target.value)}
            className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-3.5 py-1.5 text-xs text-[var(--fg)]"
          >
            {drivers.map((d) => (
              <option key={d.driver_id} value={d.driver_id}>
                {d.driver_name} ({d.constructor_name})
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Team Context & Summary */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="card-surface rounded-2xl p-5 border-l-4" style={{ borderLeftColor: data.driver_a_color }}>
          <div className="font-display text-2xl font-extrabold uppercase">{data.driver_a_name}</div>
          <div className="text-xs text-[var(--muted-fg)] mt-1">
            Team Context: {data.driver_a_team} (Constructor P{data.driver_a_team_position ?? "—"}, Race Pace{" "}
            {data.driver_a_team_race_pace?.toFixed(3) ?? "—"})
          </div>
          <div className="grid grid-cols-4 gap-2 mt-4 font-mono-tabular text-xs">
            <div><span className="text-[var(--muted-fg)] block text-[10px]">GP PTS</span><span className="font-bold text-sm">{data.gp_points_a}</span></div>
            <div><span className="text-[var(--muted-fg)] block text-[10px]">NORM</span><span className="font-bold text-sm">{data.normalised_points_a.toFixed(2)}</span></div>
            <div><span className="text-[var(--muted-fg)] block text-[10px]">WINS</span><span className="font-bold text-sm">{data.wins_a}</span></div>
            <div><span className="text-[var(--muted-fg)] block text-[10px]">PODIUMS</span><span className="font-bold text-sm">{data.podiums_a}</span></div>
          </div>
        </div>

        <div className="card-surface rounded-2xl p-5 border-l-4" style={{ borderLeftColor: data.driver_b_color }}>
          <div className="font-display text-2xl font-extrabold uppercase">{data.driver_b_name}</div>
          <div className="text-xs text-[var(--muted-fg)] mt-1">
            Team Context: {data.driver_b_team} (Constructor P{data.driver_b_team_position ?? "—"}, Race Pace{" "}
            {data.driver_b_team_race_pace?.toFixed(3) ?? "—"})
          </div>
          <div className="grid grid-cols-4 gap-2 mt-4 font-mono-tabular text-xs">
            <div><span className="text-[var(--muted-fg)] block text-[10px]">GP PTS</span><span className="font-bold text-sm">{data.gp_points_b}</span></div>
            <div><span className="text-[var(--muted-fg)] block text-[10px]">NORM</span><span className="font-bold text-sm">{data.normalised_points_b.toFixed(2)}</span></div>
            <div><span className="text-[var(--muted-fg)] block text-[10px]">WINS</span><span className="font-bold text-sm">{data.wins_b}</span></div>
            <div><span className="text-[var(--muted-fg)] block text-[10px]">PODIUMS</span><span className="font-bold text-sm">{data.podiums_b}</span></div>
          </div>
        </div>
      </div>

      {!data.available ? (
        <div className="card-surface rounded-2xl p-6 text-center text-sm text-[var(--muted-fg)]">
          {data.status_message} — these drivers did not share starts in {season}.
        </div>
      ) : (
        <>
          <div className="card-surface rounded-2xl p-5 grid grid-cols-3 gap-4 text-center font-mono-tabular">
            <div>
              <div className="text-[11px] uppercase text-[var(--muted-fg)]">Shared Races</div>
              <div className="font-display text-2xl font-bold mt-1">{data.shared_races}</div>
            </div>
            <div>
              <div className="text-[11px] uppercase text-[var(--muted-fg)]">Qualifying H2H</div>
              <div className="font-display text-2xl font-bold mt-1">
                {data.quali_h2h_a} – {data.quali_h2h_b}
              </div>
            </div>
            <div>
              <div className="text-[11px] uppercase text-[var(--muted-fg)]">Race H2H (Excl Mech)</div>
              <div className="font-display text-2xl font-bold mt-1">
                {data.race_h2h_a} – {data.race_h2h_b}
              </div>
            </div>
          </div>

          <div className="card-surface rounded-2xl overflow-x-auto max-h-96 overflow-y-auto">
            <table className="w-full text-xs font-mono-tabular text-left">
              <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)] sticky top-0 bg-[var(--card)]">
                <tr>
                  <th className="py-2.5 px-4">Rnd</th>
                  <th className="py-2.5 px-3">Circuit</th>
                  <th className="py-2.5 px-3 text-right">{data.driver_a_name} (Q / R)</th>
                  <th className="py-2.5 px-4 text-right">{data.driver_b_name} (Q / R)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {data.shared_circuit_results.map((r) => (
                  <tr key={r.race_id}>
                    <td className="py-2 px-4">{r.round}</td>
                    <td className="py-2 px-3 font-sans">{r.circuit_name}</td>
                    <td className="py-2 px-3 text-right">
                      Q{r.quali_pos_a ?? "—"} / P{r.race_pos_a ?? "—"} ({r.status_a})
                    </td>
                    <td className="py-2 px-4 text-right">
                      Q{r.quali_pos_b ?? "—"} / P{r.race_pos_b ?? "—"} ({r.status_b})
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <LimitsBanner limits={data.limits} />
    </div>
  );
};
