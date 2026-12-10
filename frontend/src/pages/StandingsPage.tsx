import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet } from "../api/client";
import { CumulativePointsChart } from "../components/Charts";
import { ErrorPanel, LimitsBanner, LoadingPanel } from "../components/Common";
import type { ConstructorStandingRow, DriverStandingRow } from "../types/api";

interface StandingsPayload {
  season: number;
  era: string;
  rounds: { race_id: string; round: number; race_name: string }[];
  drivers: DriverStandingRow[];
  constructors: ConstructorStandingRow[];
  reliability: {
    total_retirements: number;
    races_count: number;
    rows: {
      driver_id: string;
      code: string;
      driver_name: string;
      team_color: string;
      starts: number;
      dnfs: number;
      mechanical_dnfs: number;
      incident_dnfs: number;
      other_dnfs: number;
      rounds: {
        round: number;
        cell: { position: number | null; dnf_category: string; status: string } | null;
      }[];
    }[];
  };
  limits: string[];
}

export const StandingsPage: React.FC<{ season: number }> = ({ season }) => {
  const [data, setData] = useState<StandingsPayload | null>(null);
  const [tab, setTab] = useState<"drivers" | "teams" | "reliability">("drivers");
  const [mostDnfsFirst, setMostDnfsFirst] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setData(null);
    setErr(null);
    apiGet<StandingsPayload>(`/api/standings?season=${season}`)
      .then(setData)
      .catch((e) => setErr(e.message));
  }, [season]);

  if (err) return <ErrorPanel message={err} />;
  if (!data) return <LoadingPanel />;

  // Mark second car per team as dashed in progression chart
  const seenTeams = new Set<string>();
  const driverSeries = data.drivers.slice(0, 12).map((d) => {
    const dashed = seenTeams.has(d.constructor_id);
    seenTeams.add(d.constructor_id);
    return {
      id: d.driver_id,
      label: d.code,
      color: d.team_color,
      dashed,
      points: d.progression,
    };
  });

  const teamSeries = data.constructors.map((c) => ({
    id: c.constructor_id,
    label: c.constructor_name,
    color: c.team_color,
    dashed: false,
    points: c.progression,
  }));

  const reliabilityRows = [...data.reliability.rows].sort((a, b) =>
    mostDnfsFirst ? b.dnfs - a.dnfs : a.dnfs - b.dnfs
  );

  return (
    <div className="space-y-4">
      <div className="inline-flex rounded-[22px] bg-[var(--muted)] p-1 border border-[var(--border)]">
        {(
          [
            ["drivers", "Drivers"],
            ["teams", "Teams"],
            ["reliability", "Reliability"],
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

      {tab === "drivers" && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
          <div className="xl:col-span-5 card-surface rounded-2xl divide-y divide-[var(--border)]">
            {data.drivers.map((d) => (
              <div key={d.driver_id} className="p-3.5 flex items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <span className="font-mono-tabular text-sm font-bold w-6 text-[var(--muted-fg)]">
                    {d.rank}
                  </span>
                  <span
                    className="h-8 w-1.5 rounded-full shrink-0"
                    style={{ backgroundColor: d.team_color }}
                  />
                  <div className="min-w-0">
                    <Link to={`/drivers/${d.driver_id}`} className="text-sm font-semibold hover:underline block truncate">
                      {d.driver_name}
                    </Link>
                    <div className="text-xs text-[var(--muted-fg)]">
                      {d.constructor_name} · {d.wins}W · {d.poles}P
                    </div>
                  </div>
                </div>
                <div className="text-right font-mono-tabular shrink-0">
                  <div className="text-sm font-bold">{d.gp_points} pts</div>
                  <div className="text-[11px] text-[var(--muted-fg)]">
                    norm {d.normalised_points.toFixed(2)}
                    {d.sprint_points_excluded > 0 ? ` · (${d.sprint_points_excluded} sp excl)` : ""}
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div className="xl:col-span-7 card-surface rounded-2xl p-5 h-fit sticky top-24">
            <h2 className="font-display text-lg font-bold uppercase text-[var(--heading)] mb-3">
              Points After Each Round (GP Only)
            </h2>
            <CumulativePointsChart series={driverSeries} maxRounds={data.rounds.length} />
          </div>
        </div>
      )}

      {tab === "teams" && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
          <div className="xl:col-span-5 card-surface rounded-2xl divide-y divide-[var(--border)]">
            {data.constructors.map((c) => (
              <div key={c.constructor_id} className="p-3.5 flex items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <span className="font-mono-tabular text-sm font-bold w-6 text-[var(--muted-fg)]">
                    {c.rank}
                  </span>
                  <span
                    className="h-10 w-1.5 rounded-full shrink-0"
                    style={{ backgroundColor: c.team_color }}
                  />
                  <div className="min-w-0">
                    <div className="text-sm font-semibold">
                      {c.constructor_name}{" "}
                      <span className="text-xs text-[var(--muted-fg)] font-normal">({c.supplier_name})</span>
                    </div>
                    <div className="text-xs text-[var(--muted-fg)] flex flex-wrap gap-2 mt-0.5">
                      <span>{c.wins}W</span>
                      {c.drivers.map((dr) => (
                        <span key={dr.driver_id} className="font-mono-tabular">
                          {dr.code} {dr.gp_points}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
                <div className="text-right font-mono-tabular shrink-0">
                  <div className="text-sm font-bold">{c.gp_points} pts</div>
                  <div className="text-[11px] text-[var(--muted-fg)]">
                    {c.gap_to_leader === 0 ? "Leader" : `${c.gap_to_leader} behind`}
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div className="xl:col-span-7 card-surface rounded-2xl p-5 h-fit sticky top-24">
            <h2 className="font-display text-lg font-bold uppercase text-[var(--heading)] mb-3">
              Constructor Points Progression
            </h2>
            <CumulativePointsChart series={teamSeries} maxRounds={data.rounds.length} />
          </div>
        </div>
      )}

      {tab === "reliability" && (
        <div className="space-y-3">
          <div className="card-surface rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="text-sm font-semibold">
              {data.reliability.total_retirements} retirements across {data.reliability.races_count} races in {season}
            </div>
            <button
              type="button"
              onClick={() => setMostDnfsFirst((v) => !v)}
              className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-3 py-1 text-xs font-semibold cursor-pointer"
            >
              Sort: {mostDnfsFirst ? "Most DNFs first" : "Fewest DNFs first"}
            </button>
          </div>

          <div className="card-surface rounded-2xl overflow-x-auto">
            <table className="w-full text-xs font-mono-tabular">
              <thead className="border-b border-[var(--border)] text-[var(--muted-fg)]">
                <tr>
                  <th className="py-2.5 px-3 text-left sticky left-0 bg-[var(--card)]">Driver</th>
                  <th className="py-2.5 px-2 text-right">DNFs</th>
                  {data.rounds.map((r) => (
                    <th key={r.round} className="py-2.5 px-1.5 text-center" title={r.race_name}>
                      R{r.round}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {reliabilityRows.map((row) => (
                  <tr key={row.driver_id}>
                    <td className="py-2 px-3 font-sans font-semibold sticky left-0 bg-[var(--card)] whitespace-nowrap">
                      <span
                        className="inline-block h-2.5 w-1 rounded-full mr-2"
                        style={{ backgroundColor: row.team_color }}
                      />
                      {row.code}
                    </td>
                    <td className="py-2 px-2 text-right font-bold">{row.dnfs}</td>
                    {row.rounds.map(({ round, cell }) => {
                      if (!cell) {
                        return (
                          <td key={round} className="py-2 px-1.5 text-center text-[var(--muted-fg)]">
                            –
                          </td>
                        );
                      }
                      const isDnf = cell.dnf_category !== "finished";
                      const tag =
                        cell.dnf_category === "mechanical"
                          ? "MECH"
                          : cell.dnf_category === "incident"
                          ? "INC"
                          : cell.dnf_category === "dsq"
                          ? "DSQ"
                          : cell.dnf_category === "dns"
                          ? "DNS"
                          : cell.dnf_category === "other"
                          ? "RET"
                          : `P${cell.position}`;
                      return (
                        <td key={round} className="py-2 px-1 text-center" title={cell.status}>
                          <span
                            className={`inline-block rounded px-1 py-0.5 text-[10px] ${
                              isDnf
                                ? "bg-red-500/20 text-red-400 font-bold"
                                : "text-[var(--ink-2)]"
                            }`}
                          >
                            {tag}
                          </span>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <LimitsBanner limits={data.limits} />
    </div>
  );
};
