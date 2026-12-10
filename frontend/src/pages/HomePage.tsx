import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Flag, Trophy, Zap } from "lucide-react";
import { apiGet } from "../api/client";
import { QualiGridRaceChart } from "../components/Charts";
import { ErrorPanel, LimitsBanner, LoadingPanel, StatCard, WeatherBadge } from "../components/Common";
import type { CarPaceSummary, DriverStandingRow, QualiGridRaceRow, SeasonMeta, TeammatePair } from "../types/api";

interface HomeData {
  season: number;
  era: string;
  is_in_progress: boolean;
  coverage: string;
  season_meta: SeasonMeta | null;
  last_race: {
    race_id: string;
    round: number;
    race_name: string;
    circuit_name: string;
    race_date: string;
    weather_condition: string;
    podium: {
      position: number;
      driver_id: string;
      code: string;
      driver_name: string;
      constructor_name: string;
      team_color: string;
      gap_or_time: string | null;
    }[];
    fastest_lap: { driver_name: string; time: string | null } | null;
  } | null;
  quali_grid_race: QualiGridRaceRow[];
  top_drivers: DriverStandingRow[];
  top_car_pace: CarPaceSummary[];
  featured_teammates: TeammatePair[];
  limits: string[];
}

export const HomePage: React.FC<{ season: number }> = ({ season }) => {
  const [data, setData] = useState<HomeData | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setData(null);
    setErr(null);
    apiGet<HomeData>(`/api/home?season=${season}`)
      .then(setData)
      .catch((e) => setErr(e.message));
  }, [season]);

  if (err) return <ErrorPanel message={err} />;
  if (!data) return <LoadingPanel />;

  const lr = data.last_race;

  return (
    <div className="space-y-4">
      {/* Top KPI Row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <StatCard
          label={`Season ${data.season}`}
          value={`${data.season_meta?.races_count ?? 0} Grands Prix`}
          sub={data.is_in_progress ? "Season in progress" : "Season complete"}
        />
        <StatCard
          label="Sprint Weekends"
          value={data.season_meta?.sprint_weekends_count ?? 0}
          sub="Sprint sessions excluded"
        />
        <StatCard
          label="Drivers / Teams"
          value={`${data.season_meta?.drivers_count ?? 0} / ${data.season_meta?.constructors_count ?? 0}`}
          sub="No team merging"
        />
        <StatCard
          label="Detailed Teammates"
          value=">= 15 Starts"
          sub="Single-season gate"
          accent="var(--f1-red)"
        />
      </div>

      {/* Latest Race + Top Drivers */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <section className="lg:col-span-6 card-surface rounded-2xl p-5 relative overflow-hidden">
          <div className="f1-stripe-corner absolute top-0 right-0 w-24 h-14 pointer-events-none opacity-30" />
          <div className="flex items-center gap-2 mb-3 relative z-10">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--muted)] px-2.5 py-0.5 text-xs font-medium border border-[var(--border)]">
              <Flag className="h-3 w-3 text-[var(--f1-red)]" /> Last Grand Prix
            </span>
            {lr && <WeatherBadge weather={lr.weather_condition} />}
          </div>

          {lr ? (
            <>
              <div className="flex items-baseline justify-between gap-2">
                <h2 className="font-display text-2xl font-extrabold uppercase text-[var(--heading)]">
                  {lr.race_name}
                </h2>
                <Link
                  to={`/race-analysis/${lr.race_id}`}
                  className="text-xs font-semibold text-[var(--f1-red)] hover:underline inline-flex items-center gap-1 shrink-0"
                >
                  Open analysis <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
              <p className="text-xs text-[var(--muted-fg)] mb-4">
                Round {lr.round} · {lr.circuit_name} · {lr.race_date}
                {lr.fastest_lap?.time && (
                  <span className="ml-2 text-[var(--fastest)] font-mono-tabular">
                    FL {lr.fastest_lap.time} ({lr.fastest_lap.driver_name})
                  </span>
                )}
              </p>

              <div className="divide-y divide-[var(--border)]">
                {lr.podium.map((p) => (
                  <div key={p.driver_id} className="py-2.5 flex items-center justify-between gap-3">
                    <div className="flex items-center gap-3 min-w-0">
                      <span className="font-mono-tabular text-sm font-bold w-5 text-[var(--muted-fg)]">
                        {p.position}
                      </span>
                      <span
                        className="h-7 w-1.5 rounded-full shrink-0"
                        style={{ backgroundColor: p.team_color }}
                      />
                      <div className="min-w-0">
                        <Link
                          to={`/drivers/${p.driver_id}`}
                          className="text-sm font-semibold hover:underline truncate block"
                        >
                          {p.driver_name}
                        </Link>
                        <div className="text-xs text-[var(--muted-fg)]">{p.constructor_name}</div>
                      </div>
                    </div>
                    <span className="font-mono-tabular text-sm font-semibold text-[var(--ink-2)]">
                      {p.gap_or_time}
                    </span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <p className="text-sm text-[var(--muted-fg)]">No races found for {season}.</p>
          )}
        </section>

        {/* Top 5 GP Standings */}
        <section className="lg:col-span-6 card-surface rounded-2xl p-5">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Trophy className="h-4 w-4 text-[var(--gold)]" />
              <h2 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
                Grand Prix Standings (Top 5)
              </h2>
            </div>
            <Link to="/standings" className="text-xs text-[var(--f1-red)] hover:underline">
              Show all →
            </Link>
          </div>
          <p className="text-[11px] text-[var(--muted-fg)] mb-3">
            Actual GP points & normalised points (sprint excluded).
          </p>
          <div className="divide-y divide-[var(--border)]">
            {data.top_drivers.map((d) => (
              <div key={d.driver_id} className="py-2.5 flex items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <span className="font-mono-tabular text-sm font-bold w-5 text-[var(--muted-fg)]">
                    {d.rank}
                  </span>
                  <span
                    className="h-7 w-1.5 rounded-full shrink-0"
                    style={{ backgroundColor: d.team_color }}
                  />
                  <div className="min-w-0">
                    <Link
                      to={`/drivers/${d.driver_id}`}
                      className="text-sm font-semibold hover:underline truncate block"
                    >
                      {d.driver_name}
                    </Link>
                    <div className="text-xs text-[var(--muted-fg)]">
                      {d.constructor_name} · {d.wins}W · {d.podiums}P
                    </div>
                  </div>
                </div>
                <div className="text-right font-mono-tabular">
                  <div className="text-sm font-bold">{d.gp_points} pts</div>
                  <div className="text-[11px] text-[var(--muted-fg)]">
                    norm {d.normalised_points.toFixed(2)}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Quali -> Grid -> Race Chart & Featured Teammates */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <section className="xl:col-span-7 card-surface rounded-2xl p-5">
          <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
            <h2 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
              Quali, Grid, Race — {lr?.race_name}
            </h2>
            <div className="flex items-center gap-3 text-xs font-mono-tabular">
              <span className="text-[var(--gain)]">↑ Gain</span>
              <span className="text-[var(--loss)]">↓ Loss</span>
              <span className="text-[var(--muted-fg)]">— Hold</span>
            </div>
          </div>
          <QualiGridRaceChart rows={data.quali_grid_race} />
        </section>

        <section className="xl:col-span-5 space-y-4">
          <div className="card-surface rounded-2xl p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="font-display text-lg font-bold uppercase text-[var(--heading)] flex items-center gap-2">
                <Zap className="h-4 w-4 text-[var(--f1-red)]" /> Car Pace Score (Dry/Mixed)
              </h2>
              <Link to="/constructors" className="text-xs text-[var(--f1-red)] hover:underline">
                All teams →
              </Link>
            </div>
            <div className="space-y-2.5">
              {data.top_car_pace.map((c) => (
                <div key={c.constructor_id} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="font-semibold flex items-center gap-2">
                      <span
                        className="h-2.5 w-2.5 rounded-full"
                        style={{ backgroundColor: c.team_color }}
                      />
                      {c.constructor_name}
                    </span>
                    <span className="font-mono-tabular text-[var(--ink-2)]">
                      Race {(c.race_pace_score ?? 0).toFixed(3)} · Quali {(c.quali_pace_score ?? 0).toFixed(3)}
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-[var(--muted)] overflow-hidden">
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${(c.race_pace_score ?? 0) * 100}%`,
                        backgroundColor: c.team_color,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="card-surface rounded-2xl p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="font-display text-lg font-bold uppercase text-[var(--heading)]">
                Teammate Qualifying Gaps
              </h2>
              <Link to="/teammates" className="text-xs text-[var(--f1-red)] hover:underline">
                All pairs →
              </Link>
            </div>
            {data.featured_teammates.length === 0 ? (
              <p className="text-xs text-[var(--muted-fg)]">
                No teammate pair has reached 15 shared starts in {data.season} yet.
              </p>
            ) : (
              <div className="space-y-2.5">
                {data.featured_teammates.map((t) => (
                  <div
                    key={`${t.constructor_id}_${t.driver_a_id}`}
                    className="rounded-xl bg-[var(--muted)] p-3 border border-[var(--border)] flex items-center justify-between gap-2 text-xs"
                  >
                    <div>
                      <div className="font-semibold text-[var(--fg)]">
                        {t.driver_a_name} vs {t.driver_b_name}
                      </div>
                      <div className="text-[var(--muted-fg)]">
                        {t.constructor_name} · {t.shared_starts} shared starts
                      </div>
                    </div>
                    <div className="text-right font-mono-tabular">
                      <div className="font-bold">
                        {(t.qualifying_gap?.mean_gap_sec ?? 0) >= 0 ? "+" : ""}
                        {t.qualifying_gap?.mean_gap_sec.toFixed(3)}s
                      </div>
                      <div className="text-[10px] text-[var(--muted-fg)]">
                        [{t.qualifying_gap?.range_low_sec.toFixed(2)},{" "}
                        {t.qualifying_gap?.range_high_sec.toFixed(2)}]s
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      </div>

      <LimitsBanner limits={data.limits} />
    </div>
  );
};
