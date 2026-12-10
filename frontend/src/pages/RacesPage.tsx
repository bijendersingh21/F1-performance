import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Calendar, Flag, MapPin } from "lucide-react";
import { apiGet } from "../api/client";
import { ErrorPanel, LimitsBanner, LoadingPanel, WeatherBadge } from "../components/Common";
import type { RaceSummary } from "../types/api";

interface CircuitInfo {
  circuit_id: string;
  name: string;
  locality: string | null;
  country: string | null;
  races_hosted: number;
}

export const RacesPage: React.FC<{ season: number }> = ({ season }) => {
  const [races, setRaces] = useState<RaceSummary[]>([]);
  const [circuits, setCircuits] = useState<CircuitInfo[]>([]);
  const [view, setView] = useState<"calendar" | "circuits">("calendar");
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    setLoading(true);
    setErr(null);
    Promise.all([
      apiGet<{ season: number; races: RaceSummary[] }>(`/api/races?season=${season}`),
      apiGet<{ circuits: CircuitInfo[] }>(`/api/seasons`),
    ])
      .then(([rData, sData]) => {
        setRaces(rData.races);
        setCircuits(sData.circuits);
      })
      .catch((e) => setErr(e.message))
      .finally(() => setLoading(false));
  }, [season]);

  if (err) return <ErrorPanel message={err} />;
  if (loading) return <LoadingPanel />;

  const filteredRaces = races.filter(
    (r) =>
      r.race_name.toLowerCase().includes(query.toLowerCase()) ||
      r.circuit_name.toLowerCase().includes(query.toLowerCase())
  );

  const filteredCircuits = circuits.filter(
    (c) =>
      c.name.toLowerCase().includes(query.toLowerCase()) ||
      (c.country || "").toLowerCase().includes(query.toLowerCase()) ||
      (c.locality || "").toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div className="space-y-4">
      <div className="card-surface rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-bold uppercase text-[var(--heading)]">
            {view === "calendar" ? `${season} Grand Prix Calendar` : "Circuits Explorer (2022–2026)"}
          </h2>
          <p className="text-xs text-[var(--muted-fg)]">
            {races.length} Grands Prix in {season} · {circuits.length} total circuits covered (2022–2026)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-[22px] bg-[var(--muted)] p-1 border border-[var(--border)]">
            <button
              type="button"
              onClick={() => setView("calendar")}
              className={`px-3 py-1 rounded-full text-xs font-semibold cursor-pointer ${
                view === "calendar" ? "bg-[var(--f1-red)] text-white" : "text-[var(--ink-2)]"
              }`}
            >
              Races ({races.length})
            </button>
            <button
              type="button"
              onClick={() => setView("circuits")}
              className={`px-3 py-1 rounded-full text-xs font-semibold cursor-pointer ${
                view === "circuits" ? "bg-[var(--f1-red)] text-white" : "text-[var(--ink-2)]"
              }`}
            >
              Circuits ({circuits.length})
            </button>
          </div>

          <input
            type="search"
            placeholder={view === "calendar" ? "Filter Grand Prix or circuit..." : "Filter circuit or country..."}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-4 py-1.5 text-xs text-[var(--fg)] w-full sm:w-56 focus:outline-none"
          />
        </div>
      </div>

      {view === "calendar" ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {filteredRaces.map((r) => (
            <Link
              key={r.race_id}
              to={`/race-analysis/${r.race_id}`}
              className="card-surface rounded-2xl p-4 hover:border-[var(--f1-red)] transition-colors flex flex-col justify-between gap-3 group"
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="font-mono-tabular text-xs font-bold text-[var(--muted-fg)]">
                    ROUND {String(r.round).padStart(2, "0")}
                  </span>
                  <div className="flex items-center gap-1.5">
                    {r.is_sprint_weekend && (
                      <span className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-2 py-0.5 text-[10px] font-semibold text-[var(--ink-2)]">
                        Sprint Excluded
                      </span>
                    )}
                    <WeatherBadge weather={r.weather_condition} />
                  </div>
                </div>
                <h3 className="font-display text-lg font-bold uppercase group-hover:text-[var(--f1-red)] transition-colors">
                  {r.race_name}
                </h3>
                <div className="text-xs text-[var(--muted-fg)] flex items-center gap-1.5 mt-1">
                  <MapPin className="h-3 w-3 shrink-0" /> {r.circuit_name}
                </div>
                <div className="text-xs text-[var(--muted-fg)] flex items-center gap-1.5 mt-0.5 font-mono-tabular">
                  <Calendar className="h-3 w-3 shrink-0" /> {r.race_date}
                </div>
              </div>

              <div className="pt-3 border-t border-[var(--border)] grid grid-cols-2 gap-2 text-xs">
                <div>
                  <div className="text-[10px] uppercase text-[var(--muted-fg)]">GP Winner</div>
                  <div className="font-semibold truncate flex items-center gap-1">
                    <Flag className="h-3 w-3 text-[var(--gain)] shrink-0" />
                    {r.winner_name || "—"}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] uppercase text-[var(--muted-fg)]">Pole Sitter</div>
                  <div className="font-semibold truncate">{r.pole_sitter_name || "—"}</div>
                </div>
              </div>
            </Link>
          ))}
        </div>
      ) : (
        <div className="card-surface rounded-2xl overflow-x-auto">
          <table className="w-full text-xs font-mono-tabular text-left">
            <thead className="text-[11px] uppercase text-[var(--muted-fg)] border-b border-[var(--border)]">
              <tr>
                <th className="py-3 px-4">Circuit</th>
                <th className="py-3 px-3">Locality</th>
                <th className="py-3 px-3">Country</th>
                <th className="py-3 px-4 text-right">Races (2022–2026)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {filteredCircuits.map((c) => (
                <tr key={c.circuit_id} className="hover:bg-[var(--muted)]/40">
                  <td className="py-2.5 px-4 font-sans font-semibold">{c.name}</td>
                  <td className="py-2.5 px-3 font-sans text-[var(--muted-fg)]">{c.locality || "—"}</td>
                  <td className="py-2.5 px-3 font-sans">{c.country || "—"}</td>
                  <td className="py-2.5 px-4 text-right font-bold">{c.races_hosted}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <LimitsBanner
        limits={[
          "Historical Explorer covers 2022–2026.",
          "On Sprint weekends, the Sprint session is excluded; only the Grand Prix counts toward scores.",
        ]}
      />
    </div>
  );
};
