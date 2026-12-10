import React, { useState } from "react";

export interface TelemetrySample {
  dist_m: number;
  dist_pct: number;
  time_sec: number;
  delta_sec?: number;
  speed: number;
  throttle: number;
  brake: number;
  gear: number;
  rpm: number;
  drs: number;
}

export interface TelemetryTrace {
  driver_id: string;
  driver_number: number;
  code: string;
  driver_name: string;
  color: string;
  lap_number: number;
  lap_duration: number | null;
  total_distance_m: number;
  samples: TelemetrySample[];
}

export interface TrackPoint {
  x: number;
  y: number;
  speed: number;
}

function speedToColor(speed: number, minS: number, maxS: number): string {
  const t = Math.max(0, Math.min(1, (speed - minS) / Math.max(1, maxS - minS)));
  if (t < 0.35) return "#EF4444";
  if (t < 0.65) return "#F59E0B";
  if (t < 0.85) return "#22C55E";
  return "#27F4D2";
}

export const TrackMapSpeedSvg: React.FC<{ points: TrackPoint[]; label?: string }> = ({
  points,
  label,
}) => {
  if (!points || points.length < 5) {
    return (
      <div className="text-xs text-[var(--muted-fg)] py-8 text-center">
        No track coordinates available for this lap.
      </div>
    );
  }

  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const speeds = points.map((p) => p.speed);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const minS = Math.min(...speeds);
  const maxS = Math.max(...speeds);

  const width = 340;
  const height = 270;
  const pad = 22;
  const spanX = Math.max(1, maxX - minX);
  const spanY = Math.max(1, maxY - minY);
  const scale = Math.min((width - 2 * pad) / spanX, (height - 2 * pad) / spanY);
  const offsetX = (width - spanX * scale) / 2;
  const offsetY = (height - spanY * scale) / 2;

  const px = (x: number) => offsetX + (x - minX) * scale;
  const py = (y: number) => height - (offsetY + (y - minY) * scale);

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-xs">
        <span className="font-semibold text-[var(--ink-2)]">
          Track Map, Speed {label ? `(${label})` : ""}
        </span>
        <span className="font-mono-tabular text-[10px] text-[var(--muted-fg)]">
          {Math.round(minS)}–{Math.round(maxS)} km/h
        </span>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} className="w-full rounded-xl bg-[var(--muted)]/50 border border-[var(--border)]">
        {points.slice(0, -1).map((p, idx) => {
          const next = points[idx + 1];
          return (
            <line
              key={idx}
              x1={px(p.x)}
              y1={py(p.y)}
              x2={px(next.x)}
              y2={py(next.y)}
              stroke={speedToColor((p.speed + next.speed) / 2, minS, maxS)}
              strokeWidth={3.2}
              strokeLinecap="round"
            />
          );
        })}
        <circle cx={px(points[0].x)} cy={py(points[0].y)} r={5} fill="#FFFFFF" stroke="#E10800" strokeWidth={2} />
      </svg>

      <div className="flex items-center justify-between text-[10px] font-mono-tabular text-[var(--muted-fg)]">
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-red-500" />Slow</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-amber-500" />Mid</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-emerald-500" />Fast</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-[#27F4D2]" />Top Speed</span>
      </div>
    </div>
  );
};

interface ChannelConfig {
  id: string;
  label: string;
  unit: string;
  accessor: (s: TelemetrySample) => number;
  fixedMin?: number;
  fixedMax?: number;
}

const CHANNELS: ChannelConfig[] = [
  { id: "speed", label: "Speed", unit: "km/h", accessor: (s) => s.speed, fixedMin: 0 },
  { id: "delta", label: "Time Delta vs Ref", unit: "s", accessor: (s) => s.delta_sec ?? 0 },
  { id: "throttle", label: "Throttle", unit: "%", accessor: (s) => s.throttle, fixedMin: 0, fixedMax: 100 },
  { id: "brake", label: "Brake", unit: "%", accessor: (s) => s.brake, fixedMin: 0, fixedMax: 100 },
  { id: "gear", label: "Gear", unit: "", accessor: (s) => s.gear, fixedMin: 0, fixedMax: 8 },
  { id: "rpm", label: "RPM", unit: "rpm", accessor: (s) => s.rpm, fixedMin: 0 },
];

export const TelemetryChannelStack: React.FC<{ traces: TelemetryTrace[] }> = ({ traces }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  if (!traces.length) return null;

  const refTrace = traces[0];
  const nSamples = refTrace.samples.length;
  const maxDist = refTrace.total_distance_m || 5000;
  const width = 760;
  const padL = 48;
  const padR = 16;
  const padT = 12;
  const padB = 14;
  const plotW = width - padL - padR;

  const activeChannels =
    traces.length >= 2 ? CHANNELS : CHANNELS.filter((c) => c.id !== "delta");

  return (
    <div className="space-y-3">
      {/* Live Hover Readout Strip */}
      <div className="rounded-xl bg-[var(--muted)] border border-[var(--border)] px-3.5 py-2 flex flex-wrap items-center justify-between gap-2 text-xs font-mono-tabular">
        <span className="text-[var(--muted-fg)]">
          {hoverIdx !== null
            ? `Distance: ${refTrace.samples[hoverIdx]?.dist_m ?? 0} m (${refTrace.samples[hoverIdx]?.dist_pct ?? 0}%)`
            : "Hover over any telemetry chart to compare synchronized driver inputs"}
        </span>
        <div className="flex flex-wrap gap-3">
          {traces.map((tr) => {
            const s = hoverIdx !== null ? tr.samples[Math.min(hoverIdx, tr.samples.length - 1)] : null;
            return (
              <span key={tr.driver_id} className="inline-flex items-center gap-1.5 font-semibold">
                <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: tr.color }} />
                {tr.code} (L{tr.lap_number}):
                <span className="text-[var(--ink-2)]">
                  {s ? `${Math.round(s.speed)} km/h · T${Math.round(s.throttle)}% · G${s.gear}` : `${tr.lap_duration?.toFixed(3) ?? "—"}s`}
                </span>
              </span>
            );
          })}
        </div>
      </div>

      {activeChannels.map((ch) => {
        const allVals = traces.flatMap((t) => t.samples.map(ch.accessor));
        const rawMin = ch.fixedMin !== undefined ? ch.fixedMin : Math.min(...allVals, -0.1);
        const rawMax = ch.fixedMax !== undefined ? ch.fixedMax : Math.max(...allVals, 0.1);
        const span = Math.max(0.05, rawMax - rawMin);
        const height = ch.id === "speed" ? 170 : 105;
        const plotH = height - padT - padB;
        const xFor = (idx: number) => padL + (idx / Math.max(1, nSamples - 1)) * plotW;
        const yFor = (val: number) => padT + (1 - (val - rawMin) / span) * plotH;

        return (
          <div key={ch.id} className="rounded-xl border border-[var(--border)] bg-[var(--card)] p-2.5">
            <div className="flex justify-between items-center text-[11px] font-semibold text-[var(--ink-2)] mb-1 px-1">
              <span>{ch.label}</span>
              <span className="font-mono-tabular text-[var(--muted-fg)]">
                {rawMin.toFixed(ch.id === "delta" ? 2 : 0)} – {rawMax.toFixed(ch.id === "delta" ? 2 : 0)} {ch.unit}
              </span>
            </div>
            <svg
              viewBox={`0 0 ${width} ${height}`}
              className="w-full select-none cursor-crosshair"
              onMouseLeave={() => setHoverIdx(null)}
              onMouseMove={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                const relX = ((e.clientX - rect.left) / rect.width) * width;
                const frac = Math.max(0, Math.min(1, (relX - padL) / plotW));
                setHoverIdx(Math.round(frac * (nSamples - 1)));
              }}
            >
              {[0, 0.5, 1].map((f) => {
                const val = rawMin + span * f;
                return (
                  <g key={f}>
                    <line
                      x1={padL}
                      x2={width - padR}
                      y1={yFor(val)}
                      y2={yFor(val)}
                      stroke="var(--border)"
                      strokeDasharray="3 3"
                    />
                    <text
                      x={padL - 6}
                      y={yFor(val) + 3.5}
                      textAnchor="end"
                      fill="var(--muted-fg)"
                      fontSize="9"
                      className="font-mono-tabular"
                    >
                      {ch.id === "delta" ? val.toFixed(2) : Math.round(val)}
                    </text>
                  </g>
                );
              })}

              {ch.id === "delta" && (
                <line
                  x1={padL}
                  x2={width - padR}
                  y1={yFor(0)}
                  y2={yFor(0)}
                  stroke="var(--muted-fg)"
                  strokeOpacity={0.5}
                />
              )}

              {traces.map((tr, tIdx) => {
                const d = tr.samples
                  .map((sm, sIdx) => `${sIdx === 0 ? "M" : "L"} ${xFor(sIdx)} ${yFor(ch.accessor(sm))}`)
                  .join(" ");
                return (
                  <path
                    key={tr.driver_id}
                    d={d}
                    fill="none"
                    stroke={tr.color}
                    strokeWidth={1.8}
                    strokeDasharray={tIdx > 0 && tr.color === traces[0].color ? "5 3" : undefined}
                  />
                );
              })}

              {hoverIdx !== null && (
                <line
                  x1={xFor(hoverIdx)}
                  x2={xFor(hoverIdx)}
                  y1={padT}
                  y2={padT + plotH}
                  stroke="var(--fg)"
                  strokeOpacity={0.5}
                  strokeDasharray="2 2"
                />
              )}
            </svg>
          </div>
        );
      })}

      <div className="flex justify-between text-[10px] font-mono-tabular text-[var(--muted-fg)] px-2">
        <span>0 m</span>
        <span>{Math.round(maxDist * 0.25)} m</span>
        <span>{Math.round(maxDist * 0.5)} m</span>
        <span>{Math.round(maxDist * 0.75)} m</span>
        <span>{Math.round(maxDist)} m</span>
      </div>
    </div>
  );
};
