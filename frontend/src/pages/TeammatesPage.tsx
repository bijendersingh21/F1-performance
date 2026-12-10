import React, { useEffect, useState } from "react";
import { AlertTriangle, ChevronDown, ChevronUp } from "lucide-react";
import { apiGet } from "../api/client";
import { QualifyingGapWhisker } from "../components/Charts";
import { ErrorPanel, LimitsBanner, LoadingPanel } from "../components/Common";
import type { TeammatePair } from "../types/api";

interface TeammatesPayload {
  season: number;
  era: string;
  min_shared_starts: number;
  pairs: TeammatePair[];
  limits: string[];
}

export const TeammatesPage: React.FC<{ season: number }> = ({ season }) => {
  const [data, setData] = useState<TeammatesPayload | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setData(null);
    setErr(null);
    apiGet<TeammatesPayload>(`/api/teammates?season=${season}`)
      .then(setData)
      .catch((e) => setErr(e.message));
  }, [season]);

  if (err) return <ErrorPanel message={err} />;
  if (!data) return <LoadingPanel />;

  return (
    <div className="space-y-4">
      <div className="card-surface rounded-2xl p-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-display text-xl font-bold uppercase text-[var(--heading)]">
            {season} Intra-Team Teammate Comparison
          </h2>
          <p className="text-xs text-[var(--muted-fg)]">
            {data.pairs.length} pairs · Detailed metrics unlocked at &gt;= {data.min_shared_starts} shared starts
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {data.pairs.map((p) => {
          const key = `${p.constructor_id}_${p.driver_a_id}_${p.driver_b_id}`;
          const isOpen = expanded === key;
          const qg = p.qualifying_gap;

          return (
            <div key={key} className="card-surface rounded-2xl p-5 flex flex-col justify-between gap-4">
              <div>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[var(--ink-2)]">
                    <span className="h-3 w-1.5 rounded-full" style={{ backgroundColor: p.team_color }} />
                    {p.constructor_name}
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-mono-tabular font-semibold border ${
                      p.detailed_available
                        ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                        : "bg-[var(--muted)] text-[var(--muted-fg)] border-[var(--border)]"
                    }`}
                  >
                    {p.shared_starts} shared starts
                  </span>
                </div>

                <div className="flex items-center justify-between gap-2 text-base font-bold">
                  <span>{p.driver_a_name}</span>
                  <span className="text-xs text-[var(--muted-fg)] font-normal">vs</span>
                  <span className="text-right">{p.driver_b_name}</span>
                </div>

                {/* Simple View Counts (Always shown) */}
                <div className="grid grid-cols-5 gap-2 mt-3 text-center text-xs font-mono-tabular bg-[var(--muted)] rounded-xl p-2.5 border border-[var(--border)]">
                  <div>
                    <div className="text-[10px] text-[var(--muted-fg)] uppercase">Quali H2H</div>
                    <div className="font-bold">
                      {p.quali_h2h_a} - {p.quali_h2h_b}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[var(--muted-fg)] uppercase">Race H2H*</div>
                    <div className="font-bold">
                      {p.race_h2h_a} - {p.race_h2h_b}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[var(--muted-fg)] uppercase">Wins</div>
                    <div className="font-bold">
                      {p.wins_a} - {p.wins_b}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[var(--muted-fg)] uppercase">Poles</div>
                    <div className="font-bold">
                      {p.poles_a} - {p.poles_b}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[var(--muted-fg)] uppercase">Podiums</div>
                    <div className="font-bold">
                      {p.podiums_a} - {p.podiums_b}
                    </div>
                  </div>
                </div>

                {/* Detailed View (Gated >= 15 starts) */}
                {p.detailed_available && qg ? (
                  <div className="mt-4 pt-3 border-t border-[var(--border)] space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-[var(--ink-2)]">Mean Qualifying Gap (A − B)</span>
                      <span className="font-mono-tabular font-bold">
                        {qg.mean_gap_sec >= 0 ? "+" : ""}
                        {qg.mean_gap_sec.toFixed(3)}s{" "}
                        <span className="text-[var(--muted-fg)] font-normal">
                          [{qg.range_low_sec >= 0 ? "+" : ""}
                          {qg.range_low_sec.toFixed(3)}, {qg.range_high_sec >= 0 ? "+" : ""}
                          {qg.range_high_sec.toFixed(3)}]s
                        </span>
                      </span>
                    </div>

                    <QualifyingGapWhisker
                      mean={qg.mean_gap_sec}
                      low={qg.range_low_sec}
                      high={qg.range_high_sec}
                      stabilityWarning={qg.stability_warning}
                      driverA={p.driver_a_name.split(" ").pop() || "A"}
                      driverB={p.driver_b_name.split(" ").pop() || "B"}
                    />

                    <div className="flex flex-wrap gap-2 text-[11px] font-mono-tabular text-[var(--muted-fg)] pt-1">
                      <span>Session diff: {qg.session_mismatch_count}/{qg.n_races}</span>
                      <span>· Mean pos diff: {p.mean_race_pos_diff !== null ? p.mean_race_pos_diff.toFixed(2) : "—"}</span>
                      {p.mechanical_dnfs_excluded > 0 && (
                        <span>· {p.mechanical_dnfs_excluded} mech DNF excluded</span>
                      )}
                    </div>

                    {qg.stability_warning && (
                      <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 px-3 py-1.5 text-[11px] text-amber-300 flex items-center gap-2">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                        <span>
                          Stability warning: 1st half ({qg.first_half_mean_sec?.toFixed(3)}s) vs 2nd half (
                          {qg.second_half_mean_sec?.toFixed(3)}s) diverge; range widened.
                        </span>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="mt-4 rounded-xl bg-[var(--muted)] border border-[var(--border)] p-3 text-xs text-[var(--muted-fg)] text-center">
                    {p.status_message} (requires &gt;= {data.min_shared_starts} shared starts; pair has{" "}
                    {p.shared_starts}).
                  </div>
                )}
              </div>

              <div>
                <button
                  type="button"
                  onClick={() => setExpanded(isOpen ? null : key)}
                  className="text-xs font-semibold text-[var(--ink-2)] hover:text-[var(--f1-red)] inline-flex items-center gap-1 cursor-pointer"
                >
                  {isOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                  {isOpen ? "Hide round-by-round log" : `Show ${p.rounds.length} shared races`}
                </button>

                {isOpen && (
                  <div className="mt-3 max-h-56 overflow-y-auto border-t border-[var(--border)] pt-2">
                    <table className="w-full text-[11px] font-mono-tabular">
                      <thead className="text-[var(--muted-fg)]">
                        <tr>
                          <th className="py-1 text-left">Rnd</th>
                          <th className="py-1 text-left">Race</th>
                          <th className="py-1 text-right">Quali Gap</th>
                          <th className="py-1 text-right">Race</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border)]">
                        {p.rounds.map((r) => (
                          <tr key={r.race_id}>
                            <td className="py-1">{r.round}</td>
                            <td className="py-1 font-sans truncate max-w-[140px]">{r.race_name}</td>
                            <td className="py-1 text-right">
                              {r.quali_gap_sec !== null ? `${r.quali_gap_sec >= 0 ? "+" : ""}${r.quali_gap_sec.toFixed(3)}s` : "—"}
                              {r.session_mismatch && (
                                <span className="ml-1 text-amber-400" title={`${r.session_a} vs ${r.session_b}`}>
                                  *
                                </span>
                              )}
                            </td>
                            <td className="py-1 text-right">
                              P{r.race_pos_a ?? "—"} / P{r.race_pos_b ?? "—"}
                              {r.excluded_mechanical ? " (mech)" : ""}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <LimitsBanner limits={data.limits} />
    </div>
  );
};
