import React from "react";
import { AlertTriangle, CloudRain, Info, Sun, CloudSun } from "lucide-react";

export const EraBadge: React.FC<{ era: string; inProgress?: boolean }> = ({ era, inProgress }) => {
  const is2026 = era === "regs_2026";
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium border"
      style={{
        borderColor: is2026 ? "rgba(225,8,0,0.45)" : "var(--border)",
        backgroundColor: is2026 ? "rgba(225,8,0,0.12)" : "var(--muted)",
        color: is2026 ? "#ff6b66" : "var(--ink-2)",
      }}
    >
      <span
        className="h-1.5 w-1.5 rounded-full"
        style={{ backgroundColor: is2026 ? "var(--f1-red)" : "var(--gain)" }}
      />
      {is2026 ? "2026 Regs" : "2022–2025 Era"}
      {inProgress ? " • In Progress" : ""}
    </span>
  );
};

export const WeatherBadge: React.FC<{ weather: string }> = ({ weather }) => {
  const w = (weather || "unknown").toLowerCase();
  if (w === "wet") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-blue-500/15 px-2 py-0.5 text-xs font-medium text-blue-400 border border-blue-500/30">
        <CloudRain className="h-3 w-3" /> Wet
      </span>
    );
  }
  if (w === "mixed") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 text-xs font-medium text-amber-400 border border-amber-500/30">
        <CloudSun className="h-3 w-3" /> Mixed (0.5x)
      </span>
    );
  }
  if (w === "dry") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-xs font-medium text-emerald-400 border border-emerald-500/30">
        <Sun className="h-3 w-3" /> Dry
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded-full bg-[var(--muted)] px-2 py-0.5 text-xs text-[var(--muted-fg)] border border-[var(--border)]">
      Unknown
    </span>
  );
};

export const LimitsBanner: React.FC<{ limits: string[]; title?: string }> = ({
  limits,
  title = "Method & Page Limits",
}) => {
  if (!limits || limits.length === 0) return null;
  return (
    <div
      className="rounded-2xl p-4 border text-xs leading-relaxed"
      style={{
        backgroundColor: "var(--muted)",
        borderColor: "var(--border)",
        color: "var(--muted-fg)",
      }}
    >
      <div className="flex items-center gap-2 font-semibold text-[var(--ink-2)] mb-1.5 uppercase tracking-wider text-[11px]">
        <Info className="h-3.5 w-3.5 text-[var(--f1-red)]" />
        {title}
      </div>
      <ul className="space-y-1 list-disc list-inside">
        {limits.map((lim, i) => (
          <li key={i}>{lim}</li>
        ))}
      </ul>
    </div>
  );
};

export const StatCard: React.FC<{
  label: string;
  value: string | number;
  sub?: string;
  accent?: string;
}> = ({ label, value, sub, accent }) => (
  <div className="card-surface rounded-2xl p-4 flex flex-col justify-between">
    <span className="text-[11px] uppercase tracking-wider text-[var(--muted-fg)] font-semibold">
      {label}
    </span>
    <div
      className="font-display text-2xl sm:text-3xl font-bold mt-1"
      style={{ color: accent || "var(--fg)" }}
    >
      {value}
    </div>
    {sub && <span className="text-xs text-[var(--muted-fg)] mt-1 font-mono-tabular">{sub}</span>}
  </div>
);

export const LoadingPanel: React.FC<{ label?: string }> = ({ label = "Loading telemetry…" }) => (
  <div className="card-surface rounded-2xl p-10 flex items-center justify-center text-sm text-[var(--muted-fg)]">
    <span className="inline-block h-2.5 w-2.5 rounded-full bg-[var(--f1-red)] animate-ping mr-3" />
    {label}
  </div>
);

export const ErrorPanel: React.FC<{ message: string; isEraMismatch?: boolean }> = ({
  message,
  isEraMismatch,
}) => (
  <div
    className="rounded-2xl p-5 border flex items-start gap-3"
    style={{
      borderColor: "rgba(225, 8, 0, 0.45)",
      backgroundColor: "rgba(225, 8, 0, 0.08)",
    }}
  >
    <AlertTriangle className="h-5 w-5 text-[var(--f1-red)] shrink-0 mt-0.5" />
    <div>
      <div className="font-display text-base font-bold uppercase text-[var(--fg)]">
        {isEraMismatch ? "Cross-Era Comparison Blocked" : "Unable to Load Data"}
      </div>
      <p className="text-sm text-[var(--ink-2)] mt-1">{message}</p>
    </div>
  </div>
);
