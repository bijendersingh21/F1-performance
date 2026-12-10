import React, { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import {
  Activity,
  Award,
  Calendar,
  Car,
  ChevronLeft,
  ChevronRight,
  Flag,
  GitCompare,
  Home,
  Layers,
  Moon,
  Sun,
  Users,
  Wrench,
} from "lucide-react";
import { EraBadge } from "./Common";

interface LayoutProps {
  season: number;
  onSeasonChange: (season: number) => void;
  children: React.ReactNode;
}

const NAV_ITEMS = [
  { to: "/", label: "Home", icon: Home },
  { to: "/races", label: "Races", icon: Calendar },
  { to: "/race-analysis", label: "Race Analysis", icon: Activity },
  { to: "/standings", label: "Standings", icon: Award },
  { to: "/drivers", label: "Drivers", icon: Flag },
  { to: "/teammates", label: "Teammates", icon: Users },
  { to: "/constructors", label: "Teams & PU", icon: Car },
  { to: "/h2h", label: "Head-to-Head", icon: GitCompare },
  { to: "/pit-tyres", label: "Pit, Tyres & Passes", icon: Wrench },
  { to: "/era-compare", label: "Era Compare", icon: Layers },
];

const TITLES: Record<string, string> = {
  "/": "HOME",
  "/races": "RACES & EXPLORER",
  "/race-analysis": "RACE ANALYSIS",
  "/standings": "STANDINGS",
  "/drivers": "DRIVERS & COMPONENTS",
  "/teammates": "TEAMMATE COMPARISON",
  "/constructors": "CONSTRUCTORS & POWER UNITS",
  "/h2h": "HEAD-TO-HEAD",
  "/pit-tyres": "PIT STOPS, TYRES & OVERTAKES",
  "/era-compare": "ERA SEASON COMPARISON",
};

export const Layout: React.FC<LayoutProps> = ({ season, onSeasonChange, children }) => {
  const [folded, setFolded] = useState(false);
  const [light, setLight] = useState(false);
  const location = useLocation();

  useEffect(() => {
    const root = document.documentElement;
    if (light) {
      root.classList.add("light");
      root.classList.remove("dark");
    } else {
      root.classList.add("dark");
      root.classList.remove("light");
    }
  }, [light]);

  const baseRoute = "/" + (location.pathname.split("/")[1] || "");
  const pageTitle = TITLES[baseRoute] || "F1 PERFORMANCE INTELLIGENCE";
  const era = season === 2026 ? "regs_2026" : "ground_effect_2022_2025";

  return (
    <div className="min-h-screen flex flex-col md:flex-row gap-3 p-3 md:p-4 max-w-[1600px] mx-auto">
      {/* Desktop Floating Sidebar */}
      <aside
        className={`hidden md:flex flex-col justify-between shell-surface rounded-[24px] p-3 shrink-0 sticky top-4 h-[calc(100vh-2rem)] transition-all duration-200 ${
          folded ? "w-[74px]" : "w-[228px]"
        }`}
      >
        <div>
          <NavLink to="/" className="flex items-center gap-3 px-2 py-2 mb-4">
            <div className="h-9 w-9 rounded-full bg-[var(--f1-red)] flex items-center justify-center shrink-0 shadow-md">
              <span className="font-display font-extrabold text-white text-sm tracking-tighter">
                F1PI
              </span>
            </div>
            {!folded && (
              <div className="leading-tight">
                <div className="font-display text-base font-extrabold uppercase tracking-wide text-[var(--fg)]">
                  F1 Performance
                </div>
                <div className="text-[10px] uppercase tracking-widest text-[var(--muted-fg)]">
                  Intelligence
                </div>
              </div>
            )}
          </NavLink>

          <nav className="space-y-1">
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-[var(--f1-red)] text-white shadow-sm"
                      : "text-[var(--ink-2)] hover:bg-[var(--muted)]"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!folded && <span className="truncate">{label}</span>}
              </NavLink>
            ))}
          </nav>
        </div>

        <button
          type="button"
          onClick={() => setFolded((f) => !f)}
          className="flex items-center justify-center gap-2 rounded-xl px-3 py-2 text-xs text-[var(--muted-fg)] hover:bg-[var(--muted)] transition-colors cursor-pointer"
        >
          {folded ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          {!folded && <span>Fold</span>}
        </button>
      </aside>

      {/* Main Column */}
      <div className="flex-1 min-w-0 flex flex-col gap-3 pb-20 md:pb-4">
        {/* Top Floating Bar */}
        <header className="shell-surface rounded-[22px] px-4 py-3 flex flex-wrap items-center justify-between gap-3 sticky top-3 z-20">
          <div className="flex items-center gap-3 flex-wrap">
            <div className="md:hidden h-8 w-8 rounded-full bg-[var(--f1-red)] flex items-center justify-center text-white font-display font-bold text-xs">
              F1PI
            </div>
            <h1 className="font-display text-xl sm:text-2xl font-extrabold uppercase text-[var(--heading)]">
              {pageTitle}
            </h1>
            <EraBadge era={era} inProgress={season === 2026} />
          </div>

          <div className="flex items-center gap-2">
            <label className="sr-only" htmlFor="season-select">
              Season
            </label>
            <select
              id="season-select"
              value={season}
              onChange={(e) => onSeasonChange(Number(e.target.value))}
              className="rounded-full bg-[var(--muted)] border border-[var(--border)] px-3.5 py-1.5 text-sm font-mono-tabular font-semibold text-[var(--fg)] cursor-pointer focus:outline-none"
            >
              {[2026, 2025, 2024, 2023, 2022].map((y) => (
                <option key={y} value={y}>
                  {y} {y === 2026 ? "(In Progress)" : ""}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => setLight((l) => !l)}
              aria-label="Select theme"
              className="rounded-full bg-[var(--muted)] border border-[var(--border)] p-2 text-[var(--ink-2)] hover:text-[var(--fg)] cursor-pointer"
            >
              {light ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </button>
          </div>
        </header>

        <main className="flex-1 min-w-0 space-y-4">{children}</main>

        <footer className="text-xs text-[var(--muted-fg)] flex flex-wrap items-center justify-between gap-2 px-2 py-3 border-t border-[var(--border)]">
          <span>
            F1 Performance Intelligence · Descriptive Analytics (2022–2026) · No forecasts or overall driver ratings
          </span>
          <span className="font-mono-tabular">
            Sprint excluded · &gt;=15 shared starts rule · Era-isolated
          </span>
        </footer>
      </div>

      {/* Mobile Bottom Dock */}
      <nav className="md:hidden fixed bottom-3 left-3 right-3 shell-surface rounded-[24px] px-2 py-2 flex items-center justify-around z-30">
        {NAV_ITEMS.slice(0, 6).map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              `flex flex-col items-center gap-0.5 px-2 py-1 rounded-xl text-[10px] ${
                isActive ? "text-[var(--f1-red)] font-semibold" : "text-[var(--muted-fg)]"
              }`
            }
          >
            <Icon className="h-4 w-4" />
            <span>{label.split(" ")[0]}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  );
};
