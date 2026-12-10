import React, { useState } from "react";
import type { QualiGridRaceRow } from "../types/api";

export const QualiGridRaceChart: React.FC<{ rows: QualiGridRaceRow[] }> = ({ rows }) => {
  const [hovered, setHovered] = useState<string | null>(null);
  if (!rows || rows.length === 0) {
    return <div className="text-xs text-[var(--muted-fg)] py-6 text-center">No qualifying/race data.</div>;
  }

  const maxPos = Math.max(
    20,
    ...rows.map((r) => Math.max(r.quali_pos || 0, r.grid_pos || 0, r.race_pos || 0))
  );
  const rowH = 22;
  const topPad = 32;
  const height = topPad + maxPos * rowH + 16;
  const width = 620;
  const xQuali = 115;
  const xGrid = 310;
  const xRace = 505;
  const yForPos = (p: number) => topPad + (p - 1) * rowH + 10;

  return (
    <div className="w-full overflow-x-auto">
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full min-w-[480px] select-none">
        <text x={xQuali} y={16} textAnchor="middle" fill="var(--muted-fg)" fontSize="11" className="font-mono-tabular">
          QUALI
        </text>
        <text x={xGrid} y={16} textAnchor="middle" fill="var(--muted-fg)" fontSize="11" className="font-mono-tabular">
          GRID
        </text>
        <text x={xRace} y={16} textAnchor="middle" fill="var(--muted-fg)" fontSize="11" className="font-mono-tabular">
          RACE
        </text>

        {rows.map((r) => {
          const qp = r.quali_pos ?? r.grid_pos;
          const gp = r.grid_pos ?? qp;
          const rp = r.race_pos;
          if (!qp || !gp || !rp) return null;
          const delta = gp - rp;
          const isDNF = r.dnf_category !== "finished";
          const color = isDNF
            ? "var(--loss)"
            : delta > 0
            ? "var(--gain)"
            : delta < 0
            ? "var(--loss)"
            : "var(--hold)";
          const active = hovered === null || hovered === r.driver_id;

          return (
            <g
              key={r.driver_id}
              opacity={active ? 1 : 0.16}
              onMouseEnter={() => setHovered(r.driver_id)}
              onMouseLeave={() => setHovered(null)}
              className="cursor-pointer transition-opacity duration-150"
            >
              <path
                d={`M ${xQuali} ${yForPos(qp)} C ${(xQuali + xGrid) / 2} ${yForPos(qp)}, ${(xQuali + xGrid) / 2} ${yForPos(gp)}, ${xGrid} ${yForPos(gp)}`}
                fill="none"
                stroke="var(--hold)"
                strokeWidth={hovered === r.driver_id ? 2.5 : 1.5}
                strokeDasharray="3 3"
              />
              <path
                d={`M ${xGrid} ${yForPos(gp)} C ${(xGrid + xRace) / 2} ${yForPos(gp)}, ${(xGrid + xRace) / 2} ${yForPos(rp)}, ${xRace} ${yForPos(rp)}`}
                fill="none"
                stroke={color}
                strokeWidth={hovered === r.driver_id ? 3 : 2}
              />
              <circle cx={xQuali} cy={yForPos(qp)} r={4} fill={r.team_color} />
              <circle cx={xGrid} cy={yForPos(gp)} r={4} fill={r.team_color} />
              <circle cx={xRace} cy={yForPos(rp)} r={4.5} fill={color} />

              <text
                x={xQuali - 10}
                y={yForPos(qp) + 4}
                textAnchor="end"
                fill="var(--ink-2)"
                fontSize="10.5"
                className="font-mono-tabular"
              >
                {qp} {r.code}
              </text>
              <text
                x={xRace + 10}
                y={yForPos(rp) + 4}
                textAnchor="start"
                fill={isDNF ? "var(--loss)" : "var(--fg)"}
                fontSize="10.5"
                className="font-mono-tabular"
              >
                {r.code} {rp} {isDNF ? "DNF" : delta > 0 ? `+${delta}` : delta < 0 ? `${delta}` : "•"}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
};

export interface ProgressionSeries {
  id: string;
  label: string;
  color: string;
  dashed?: boolean;
  points: { round: number; points: number }[];
}

export const CumulativePointsChart: React.FC<{ series: ProgressionSeries[]; maxRounds: number }> = ({
  series,
  maxRounds,
}) => {
  const [hoverRound, setHoverRound] = useState<number | null>(null);
  if (!series.length || maxRounds === 0) return null;

  const width = 680;
  const height = 340;
  const padL = 46;
  const padR = 20;
  const padT = 18;
  const padB = 38;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxPts = Math.max(
    10,
    ...series.flatMap((s) => s.points.map((p) => p.points))
  );
  const yTop = Math.ceil(maxPts / 50) * 50;
  const xFor = (rnd: number) =>
    maxRounds <= 1 ? padL + plotW / 2 : padL + ((rnd - 1) / (maxRounds - 1)) * plotW;
  const yFor = (pts: number) => padT + plotH - (pts / yTop) * plotH;

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(yTop * f));

  return (
    <div>
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full select-none">
        {yTicks.map((t) => (
          <g key={t}>
            <line
              x1={padL}
              x2={width - padR}
              y1={yFor(t)}
              y2={yFor(t)}
              stroke="var(--border)"
              strokeDasharray="4 4"
            />
            <text
              x={padL - 8}
              y={yFor(t) + 4}
              textAnchor="end"
              fill="var(--muted-fg)"
              fontSize="10"
              className="font-mono-tabular"
            >
              {t}
            </text>
          </g>
        ))}

        {Array.from({ length: maxRounds }, (_, i) => i + 1).map((rnd) => (
          <g key={rnd}>
            <text
              x={xFor(rnd)}
              y={height - 12}
              textAnchor="middle"
              fill={hoverRound === rnd ? "var(--fg)" : "var(--muted-fg)"}
              fontSize="9.5"
              className="font-mono-tabular"
            >
              {rnd}
            </text>
            <rect
              x={xFor(rnd) - plotW / (maxRounds * 2)}
              y={padT}
              width={plotW / maxRounds}
              height={plotH}
              fill="transparent"
              onMouseEnter={() => setHoverRound(rnd)}
              onMouseLeave={() => setHoverRound(null)}
            />
          </g>
        ))}

        {hoverRound !== null && (
          <line
            x1={xFor(hoverRound)}
            x2={xFor(hoverRound)}
            y1={padT}
            y2={padT + plotH}
            stroke="var(--muted-fg)"
            strokeDasharray="2 2"
          />
        )}

        {series.slice(0, 12).map((s) => {
          const d = s.points
            .map((p, idx) => `${idx === 0 ? "M" : "L"} ${xFor(p.round)} ${yFor(p.points)}`)
            .join(" ");
          return (
            <path
              key={s.id}
              d={d}
              fill="none"
              stroke={s.color}
              strokeWidth={2.1}
              strokeDasharray={s.dashed ? "5 4" : undefined}
            />
          );
        })}
      </svg>

      <div className="flex flex-wrap gap-2 mt-2">
        {series.slice(0, 12).map((s) => {
          const val =
            hoverRound !== null
              ? s.points.find((p) => p.round === hoverRound)?.points
              : s.points[s.points.length - 1]?.points;
          return (
            <div
              key={s.id}
              className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] bg-[var(--muted)] border border-[var(--border)] font-mono-tabular"
            >
              <span
                className="h-2 w-3 rounded-sm"
                style={{
                  backgroundColor: s.dashed ? "transparent" : s.color,
                  borderTop: s.dashed ? `2px dashed ${s.color}` : undefined,
                }}
              />
              <span>{s.label}</span>
              <span className="text-[var(--muted-fg)]">{val ?? 0}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export const QualifyingGapWhisker: React.FC<{
  mean: number;
  low: number;
  high: number;
  stabilityWarning: boolean;
  driverA: string;
  driverB: string;
}> = ({ mean, low, high, stabilityWarning, driverA, driverB }) => {
  const maxAbs = Math.max(0.5, Math.abs(low), Math.abs(high), Math.abs(mean)) * 1.15;
  const pct = (v: number) => ((v + maxAbs) / (2 * maxAbs)) * 100;
  const barColor = stabilityWarning ? "#f59e0b" : "var(--f1-red)";

  return (
    <div className="mt-2">
      <div className="flex justify-between text-[10px] text-[var(--muted-fg)] font-mono-tabular mb-1">
        <span>← {driverA} faster</span>
        <span>0.000s</span>
        <span>{driverB} faster →</span>
      </div>
      <div className="relative h-6 rounded-full bg-[var(--muted)] border border-[var(--border)] overflow-hidden">
        <div
          className="absolute top-0 bottom-0 w-px bg-[var(--muted-fg)] opacity-45"
          style={{ left: "50%" }}
        />
        <div
          className="absolute top-2.5 h-1 rounded-full"
          style={{
            left: `${Math.max(2, pct(low))}%`,
            width: `${Math.max(2, pct(high) - pct(low))}%`,
            backgroundColor: barColor,
          }}
        />
        <div
          className="absolute top-1.5 h-3 w-3 rounded-full -translate-x-1.5 border border-white/80"
          style={{
            left: `${pct(mean)}%`,
            backgroundColor: barColor,
          }}
        />
      </div>
    </div>
  );
};

const COMPOUND_COLORS: Record<string, string> = {
  SOFT: "#E10800",
  MEDIUM: "#F5C518",
  HARD: "#E5E7EB",
  INTERMEDIATE: "#22C55E",
  WET: "#3B82F6",
};

export const TyreStintsTimeline: React.FC<{
  stints: {
    driver_id: string;
    code: string;
    stint_number: number;
    compound: string;
    lap_start: number;
    lap_end: number;
  }[];
}> = ({ stints }) => {
  if (!stints.length) return null;
  const maxLap = Math.max(1, ...stints.map((s) => s.lap_end || 1));
  const byDriver = new Map<string, { code: string; stints: typeof stints }>();
  for (const s of stints) {
    if (!byDriver.has(s.driver_id)) {
      byDriver.set(s.driver_id, { code: s.code, stints: [] });
    }
    byDriver.get(s.driver_id)!.stints.push(s);
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-3 text-xs text-[var(--muted-fg)] mb-2">
        {Object.entries(COMPOUND_COLORS).map(([c, col]) => (
          <span key={c} className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: col }} />
            {c}
          </span>
        ))}
      </div>
      {Array.from(byDriver.entries()).map(([did, group]) => (
        <div key={did} className="flex items-center gap-3 text-xs">
          <span className="w-10 font-mono-tabular font-semibold text-[var(--ink-2)]">
            {group.code}
          </span>
          <div className="flex-1 h-5 rounded-lg bg-[var(--muted)] relative overflow-hidden">
            {group.stints.map((st, idx) => {
              const left = ((st.lap_start - 1) / maxLap) * 100;
              const width = Math.max(2, ((st.lap_end - st.lap_start + 1) / maxLap) * 100);
              const bg = COMPOUND_COLORS[(st.compound || "").toUpperCase()] || "#9CA3AF";
              return (
                <div
                  key={idx}
                  title={`${st.compound} (Laps ${st.lap_start}–${st.lap_end})`}
                  className="absolute top-0.5 bottom-0.5 rounded-md flex items-center justify-center text-[10px] font-mono-tabular font-bold text-black/90 border border-black/25"
                  style={{ left: `${left}%`, width: `${width}%`, backgroundColor: bg }}
                >
                  {(st.lap_end - st.lap_start + 1) >= 4 ? st.compound[0] : ""}
                </div>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
};
