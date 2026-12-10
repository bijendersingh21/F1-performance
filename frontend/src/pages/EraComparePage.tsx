import React, { useEffect, useState } from "react";
import { ApiError, apiGet } from "../api/client";
import { ErrorPanel, LimitsBanner, LoadingPanel } from "../components/Common";
import type { CarPaceSummary, DriverComponentProfile, DriverStandingRow, PowerUnitRow } from "../types/api";

interface SeasonComparisonPayload {
  era: string;
  seasons: number[];
  cross_team_results: Record<
    string,
    {
      driver_name: string;
      constructors: string;
      wins: number;
      gp_points: number;
      normalised_points: number;
    }[]
  >;
  car_pace: CarPaceSummary[];
  power_units: Record<string, PowerUnitRow[]>;
  driver_components: Record<string, DriverComponentProfile[]>;
  limits: string[];
}

export const EraComparePage: React.FC = () => {
  const [selected, setSelected] = useState<number[]>([2022, 2023, 2024, 2025]);
  const [availableDrivers, setAvailableDrivers] = useState<DriverStandingRow[]>([]);
  const [driverId, setDriverId] = useState<string>("max_verstappen");
  const [tab, setTab] = useState<"results" | "car_pace" | "power_units" | "components">("results");
  const [data, setData] = useState<SeasonComparisonPayload | null>(null);
  const [err, setErr] = useState<{ msg: string; isEra: boolean } | null>(null);

  useEffect(() => {
    const latest = Math.max(...selected);
    apiGet<{ drivers: DriverStandingRow[] }>(`/api/drivers?season=${latest}`)
      .then((res) => {
        setAvailableDrivers(res.drivers);
        if (res.drivers.length > 0 && !res.drivers.some((d) => d.driver_id === driverId)) {
          setDriverId(res.drivers[0].driver_id);
        }
      })
      .catch(() => {});
  }, [selected, driverId]);

  useEffect(() => {
    if (selected.length === 0) return;
    setData(null);
    setErr(null);
    apiGet<SeasonComparisonPayload>(
      `/api/season-comparison?seasons=${selected.join(",")}&drivers=${driverId}`
    )
      .then(setData)
      .catch((e) => {
        setErr({
          msg: e.message,
          isEra: e instanceof ApiError && e.code === "era_mismatch",
        });
      });
  }, [selected, driverId]);

  const toggleYear = (y: number) => {
    setSelected((prev) =>
      prev.includes(y) ? (prev.length > 1 ? prev.filter((x) => x !== y) : prev) : [...prev, y].sort()
    );
  };

  return (
    <div className="space-y-4">
      <div className="card-surface rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-bold uppercase text-[var(--heading)]">
            Era-Locked Multi-Season Comparison
          </h2>
          <p className="text-xs text-[var(--muted-fg)]">
            2022–2025 (Ground Effect) and 2026 (New Regs) are isolated. Mixing them triggers the era guard.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {[2022, 2023, 2024, 2025, 2026].map((y) => {
            const active = selected.includes(y);
            return (
              <button
                key={y}
                type="button"
                onClick={() => toggleYear(y)}
                className={`px-3.5 py-1.5 rounded-full text-xs font-mono-tabular font-bold border cursor-pointer ${
                  active
                    ? "bg-[var(--f1-red)] text-white border-[var(--f1-red)]"
                    : "bg-[var(--muted)] text-[var(--ink-2)] border-[var(--border)]"
                }`}
              >
                {y}
              </button>
            );
          })}
        </div>
      </div>

      {err && <ErrorPanel message={err.msg} isEraMismatch={err.isEra} />}
      {!err && !data && <LoadingPanel />}

      {data && (
        <>
          <div className="inline-flex flex-wrap rounded-[22px] bg-[var(--muted)] p-1 border border-[var(--border)]">
            {(
              [
                ["results", "Results Rankings"],
                ["car_pace", "Car Pace"],
                ["power_units", "Power Units"],
                ["components", "Driver Components"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`px-3.5 py-1.5 rounded-full text-xs font-semibold cursor-pointer ${
                  tab === id ? "bg-[var(--f1-red)] text-white" : "text-[var(--ink-2)]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {tab === "results" && (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
              {data.seasons.map((s) => (
                <div key={s} className="card-surface rounded-2xl p-4 space-y-2">
                  <div className="font-display text-lg font-bold uppercase text-[var(--f1-red)]">
                    {s} Top Results
                  </div>
                  <div className="divide-y divide-[var(--border)] text-xs">
                    {(data.cross_team_results[String(s)] || []).slice(0, 8).map((r, i) => (
                      <div key={r.driver_name} className="py-1.5 flex justify-between gap-2">
                        <span className="truncate">
                          <span className="font-mono-tabular text-[var(--muted-fg)] mr-1.5">{i + 1}.</span>
                          {r.driver_name}
                        </span>
                        <span className="font-mono-tabular font-bold shrink-0">
                          {r.gp_points} ({r.normalised_points.toFixed(1)})
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}

          {tab === "car_pace" && (
            <div className="card-surface rounded-2xl p-5 overflow-x-auto">
              <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)] mb-3">
                Constructor Car Pace Across {data.era}
              </h3>
              <table className="w-full text-xs font-mono-tabular text-left">
                <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
                  <tr>
                    <th className="py-2 px-3">Season</th>
                    <th className="py-2 px-3">Constructor</th>
                    <th className="py-2 px-3 text-right">Quali Pace</th>
                    <th className="py-2 px-3 text-right">Race Pace</th>
                    <th className="py-2 px-3 text-right">Reliability</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {data.car_pace.map((c) => (
                    <tr key={`${c.season}_${c.constructor_id}`}>
                      <td className="py-2 px-3 font-bold">{c.season}</td>
                      <td className="py-2 px-3 font-sans font-semibold">{c.constructor_name}</td>
                      <td className="py-2 px-3 text-right">{c.quali_pace_score?.toFixed(3) ?? "—"}</td>
                      <td className="py-2 px-3 text-right font-bold">{c.race_pace_score?.toFixed(3) ?? "—"}</td>
                      <td className="py-2 px-3 text-right">
                        {c.reliability_rate !== null ? `${(c.reliability_rate * 100).toFixed(1)}%` : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {tab === "power_units" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {data.seasons.map((s) => (
                <div key={s} className="card-surface rounded-2xl p-4 overflow-x-auto">
                  <div className="font-display text-lg font-bold uppercase text-[var(--heading)] mb-2">
                    {s} Power Units (By Supplier)
                  </div>
                  <table className="w-full text-xs font-mono-tabular text-left">
                    <thead className="text-[10px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
                      <tr>
                        <th className="py-1.5 px-2">Supplier</th>
                        <th className="py-1.5 px-2 text-right">Teams</th>
                        <th className="py-1.5 px-2 text-right">Share</th>
                        <th className="py-1.5 px-2 text-right">Avg/Team</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)]">
                      {(data.power_units[String(s)] || []).map((pu) => (
                        <tr key={pu.supplier_name}>
                          <td className="py-1.5 px-2 font-sans font-semibold">{pu.supplier_name}</td>
                          <td className="py-1.5 px-2 text-right">{pu.teams_count}</td>
                          <td className="py-1.5 px-2 text-right">{(pu.points_share * 100).toFixed(1)}%</td>
                          <td className="py-1.5 px-2 text-right font-bold">{pu.avg_points_per_team.toFixed(1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>
          )}

          {tab === "components" && (
            <div className="card-surface rounded-2xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
                    Driver Component Trajectory ({data.era})
                  </h3>
                  <p className="text-xs text-[var(--muted-fg)]">
                    No overall rating; compare individual components across seasons within one era.
                  </p>
                </div>
                <select
                  value={driverId}
                  onChange={(e) => setDriverId(e.target.value)}
                  className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-3.5 py-1.5 text-xs text-[var(--fg)]"
                >
                  {availableDrivers.map((d) => (
                    <option key={d.driver_id} value={d.driver_id}>
                      {d.driver_name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-xs font-mono-tabular text-left">
                  <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
                    <tr>
                      <th className="py-2 px-3">Season</th>
                      <th className="py-2 px-3 text-right">Starts</th>
                      <th className="py-2 px-3 text-right">Quali Pos</th>
                      <th className="py-2 px-3 text-right">Race Norm Pts</th>
                      <th className="py-2 px-3 text-right">Consistency Std</th>
                      <th className="py-2 px-3 text-right">Racecraft Gain</th>
                      <th className="py-2 px-3 text-right">Wet Norm</th>
                      <th className="py-2 px-3 text-right">Teammate Gap</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {data.seasons.map((s) => {
                      const prof = (data.driver_components[String(s)] || [])[0];
                      if (!prof) {
                        return (
                          <tr key={s}>
                            <td className="py-2 px-3 font-bold">{s}</td>
                            <td colSpan={7} className="py-2 px-3 text-[var(--muted-fg)] font-sans">
                              No starts recorded in {s}
                            </td>
                          </tr>
                        );
                      }
                      return (
                        <tr key={s}>
                          <td className="py-2 px-3 font-bold">{s}</td>
                          <td className="py-2 px-3 text-right">{prof.starts}</td>
                          <td className="py-2 px-3 text-right">{prof.qualifying.value ?? "—"}</td>
                          <td className="py-2 px-3 text-right font-bold">{prof.race.value ?? "—"}</td>
                          <td className="py-2 px-3 text-right">{prof.consistency.value ?? "—"}</td>
                          <td className="py-2 px-3 text-right">{prof.racecraft.value ?? "—"}</td>
                          <td className="py-2 px-3 text-right">{prof.wet_weather.value ?? "—"}</td>
                          <td className="py-2 px-3 text-right">
                            {prof.teammate_relative.value !== null
                              ? `${prof.teammate_relative.value >= 0 ? "+" : ""}${prof.teammate_relative.value}s`
                              : "—"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <LimitsBanner limits={data.limits} />
        </>
      )}
    </div>
  );
};
