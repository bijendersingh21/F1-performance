import React, { useEffect, useState } from "react";
import { apiGet } from "../api/client";
import { ErrorPanel, LimitsBanner, LoadingPanel, StatCard } from "../components/Common";

interface PitTyresPayload {
  season: number;
  era: string;
  openf1_available: boolean;
  overtake_calibration: {
    on_track_passes_matched: number;
    pit_passes_filtered: number;
    calibrated_tau_sec: number | null;
  } | null;
  pit_benchmarks: {
    circuit_short_name: string;
    clean_stops_count: number;
    median_pit_loss_sec: number;
    undercut_attempts: number;
    undercut_successes: number;
    undercut_success_rate: number | null;
    overcut_attempts: number;
    overcut_successes: number;
    overcut_success_rate: number | null;
  }[];
  tyre_benchmarks: {
    circuit_short_name: string;
    compound: string;
    stints_count: number;
    median_slope_sec_per_lap: number;
    min_slope: number;
    max_slope: number;
  }[];
  driver_overtakes: {
    driver_id: string;
    code: string;
    driver_name: string;
    constructor_name: string;
    team_color: string;
    races_covered: number;
    completed_overtakes: number;
    close_attempts: number;
    opportunities: number;
    conversion_rate: number | null;
    threshold_sec: number | null;
  }[];
  teammate_overtakes: {
    constructor_id: string;
    driver_a_id: string;
    driver_a_overtakes: number;
    driver_a_opportunities: number;
    driver_a_conversion: number | null;
    driver_b_id: string;
    driver_b_overtakes: number;
    driver_b_opportunities: number;
    driver_b_conversion: number | null;
    threshold_sec: number | null;
    races_covered: number;
  }[];
  limits: string[];
}

export const PitTyresOvertakesPage: React.FC<{ season: number }> = ({ season }) => {
  const [data, setData] = useState<PitTyresPayload | null>(null);
  const [tab, setTab] = useState<"overtakes" | "pitstops" | "tyres">("overtakes");
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setData(null);
    setErr(null);
    apiGet<PitTyresPayload>(`/api/pit-tyres?season=${season}`)
      .then(setData)
      .catch((e) => setErr(e.message));
  }, [season]);

  if (err) return <ErrorPanel message={err} />;
  if (!data) return <LoadingPanel />;

  if (!data.openf1_available) {
    return (
      <div className="space-y-4">
        <div className="card-surface rounded-2xl p-8 text-center text-sm text-[var(--muted-fg)]">
          OpenF1 telemetry (Pit Stops, Stints, and Overtakes) begins in 2023. Switch season to 2023–2026 to view these benchmarks.
        </div>
        <LimitsBanner limits={data.limits} />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <StatCard
          label="OpenF1 Sessions"
          value={data.pit_benchmarks.length}
          sub={`${season} race sessions synced`}
        />
        <StatCard
          label="Calibrated Tau (P>=0.9)"
          value={data.overtake_calibration?.calibrated_tau_sec ? `${data.overtake_calibration.calibrated_tau_sec}s` : "1.404s"}
          sub={
            data.overtake_calibration?.on_track_passes_matched
              ? `${data.overtake_calibration.on_track_passes_matched} on-track passes`
              : "2024 baseline tau"
          }
          accent="var(--f1-red)"
        />
        <StatCard
          label="Tyre Groups"
          value={data.tyre_benchmarks.length}
          sub="No fuel correction yet"
        />
        <StatCard
          label="Drivers With Passes"
          value={data.driver_overtakes.length}
          sub="Pit-cycle passes filtered"
        />
      </div>

      <div className="inline-flex rounded-[22px] bg-[var(--muted)] p-1 border border-[var(--border)]">
        {(
          [
            ["overtakes", "Overtakes"],
            ["pitstops", "Pit Stop Benchmarks"],
            ["tyres", "Tyre Slopes (No Fuel Corr.)"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`px-4 py-1.5 rounded-full text-xs font-semibold cursor-pointer transition-colors ${
              tab === id ? "bg-[var(--f1-red)] text-white" : "text-[var(--ink-2)]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "overtakes" && (
        <div className="space-y-4">
          {data.teammate_overtakes.length > 0 && (
            <div className="card-surface rounded-2xl p-5 space-y-3 overflow-x-auto">
              <div>
                <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
                  Teammate-Relative Overtakes & Conversion ({season})
                </h3>
                <p className="text-xs text-[var(--muted-fg)]">
                  On-track passes and opportunity conversion compared directly between teammates.
                </p>
              </div>
              <table className="w-full text-xs font-mono-tabular text-left">
                <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
                  <tr>
                    <th className="py-2.5 px-3">Team</th>
                    <th className="py-2.5 px-3">Driver A</th>
                    <th className="py-2.5 px-3 text-right">Passes (Conv)</th>
                    <th className="py-2.5 px-3">Driver B</th>
                    <th className="py-2.5 px-3 text-right">Passes (Conv)</th>
                    <th className="py-2.5 px-3 text-right">Races</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {data.teammate_overtakes.map((tm) => (
                    <tr key={`${tm.constructor_id}_${tm.driver_a_id}_${tm.driver_b_id}`}>
                      <td className="py-2 px-3 font-sans font-semibold uppercase text-[var(--ink-2)]">
                        {tm.constructor_id}
                      </td>
                      <td className="py-2 px-3 font-sans">{tm.driver_a_id}</td>
                      <td className="py-2 px-3 text-right font-bold">
                        {tm.driver_a_overtakes}
                        {tm.driver_a_conversion !== null ? ` (${(tm.driver_a_conversion * 100).toFixed(1)}%)` : ""}
                      </td>
                      <td className="py-2 px-3 font-sans">{tm.driver_b_id}</td>
                      <td className="py-2 px-3 text-right font-bold">
                        {tm.driver_b_overtakes}
                        {tm.driver_b_conversion !== null ? ` (${(tm.driver_b_conversion * 100).toFixed(1)}%)` : ""}
                      </td>
                      <td className="py-2 px-3 text-right text-[var(--muted-fg)]">{tm.races_covered}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="card-surface rounded-2xl overflow-x-auto">
            <table className="w-full text-xs font-mono-tabular text-left">
              <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
                <tr>
                  <th className="py-3 px-4">Driver</th>
                  <th className="py-3 px-3">Team</th>
                  <th className="py-3 px-3 text-right">Races</th>
                  <th className="py-3 px-3 text-right">On-Track Passes</th>
                  <th className="py-3 px-3 text-right">Close (&lt;0.15s)</th>
                  <th className="py-3 px-3 text-right">Opportunities</th>
                  <th className="py-3 px-4 text-right">Conversion</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {data.driver_overtakes.map((d) => (
                  <tr key={`${d.driver_id}_${d.constructor_name}`}>
                    <td className="py-2.5 px-4 font-sans font-semibold flex items-center gap-2">
                      <span className="h-3.5 w-1 rounded-full" style={{ backgroundColor: d.team_color }} />
                      {d.driver_name}
                    </td>
                    <td className="py-2.5 px-3 font-sans text-[var(--muted-fg)]">{d.constructor_name}</td>
                    <td className="py-2.5 px-3 text-right">{d.races_covered}</td>
                    <td className="py-2.5 px-3 text-right font-bold text-[var(--gain)]">{d.completed_overtakes}</td>
                    <td className="py-2.5 px-3 text-right">{d.close_attempts || "—"}</td>
                    <td className="py-2.5 px-3 text-right">{d.opportunities || "—"}</td>
                    <td className="py-2.5 px-4 text-right">
                      {d.conversion_rate !== null ? `${(d.conversion_rate * 100).toFixed(2)}%` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "pitstops" && (
        <div className="card-surface rounded-2xl overflow-x-auto">
          <table className="w-full text-xs font-mono-tabular text-left">
            <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
              <tr>
                <th className="py-3 px-4">Circuit</th>
                <th className="py-3 px-3 text-right">Clean Stops</th>
                <th className="py-3 px-3 text-right">Median Pit Loss</th>
                <th className="py-3 px-3 text-right">Undercut</th>
                <th className="py-3 px-4 text-right">Overcut</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {data.pit_benchmarks.map((b) => (
                <tr key={b.circuit_short_name}>
                  <td className="py-2.5 px-4 font-sans font-semibold">{b.circuit_short_name}</td>
                  <td className="py-2.5 px-3 text-right">{b.clean_stops_count}</td>
                  <td className="py-2.5 px-3 text-right font-bold">{b.median_pit_loss_sec.toFixed(2)}s</td>
                  <td className="py-2.5 px-3 text-right">
                    {b.undercut_successes}/{b.undercut_attempts}{" "}
                    {b.undercut_success_rate !== null ? `(${(b.undercut_success_rate * 100).toFixed(0)}%)` : ""}
                  </td>
                  <td className="py-2.5 px-4 text-right">
                    {b.overcut_successes}/{b.overcut_attempts}{" "}
                    {b.overcut_success_rate !== null ? `(${(b.overcut_success_rate * 100).toFixed(0)}%)` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "tyres" && (
        <div className="card-surface rounded-2xl overflow-x-auto">
          <table className="w-full text-xs font-mono-tabular text-left">
            <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
              <tr>
                <th className="py-3 px-4">Circuit</th>
                <th className="py-3 px-3">Compound</th>
                <th className="py-3 px-3 text-right">Clean Stints</th>
                <th className="py-3 px-3 text-right">Median Slope</th>
                <th className="py-3 px-4 text-right">Range [Min, Max]</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {data.tyre_benchmarks.map((t, idx) => (
                <tr key={idx}>
                  <td className="py-2.5 px-4 font-sans font-semibold">{t.circuit_short_name}</td>
                  <td className="py-2.5 px-3">{t.compound}</td>
                  <td className="py-2.5 px-3 text-right">{t.stints_count}</td>
                  <td
                    className={`py-2.5 px-3 text-right font-bold ${
                      t.median_slope_sec_per_lap > 0 ? "text-[var(--loss)]" : "text-[var(--gain)]"
                    }`}
                  >
                    {t.median_slope_sec_per_lap >= 0 ? "+" : ""}
                    {t.median_slope_sec_per_lap.toFixed(3)}s/lap
                  </td>
                  <td className="py-2.5 px-4 text-right text-[var(--muted-fg)]">
                    [{t.min_slope.toFixed(3)}, {t.max_slope.toFixed(3)}]
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <LimitsBanner limits={data.limits} />
    </div>
  );
};
