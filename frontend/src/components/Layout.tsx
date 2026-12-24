import { Link, NavLink, Outlet } from "react-router-dom";
import { useTheme } from "@/hooks/useTheme";

const navClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-1.5 text-sm font-medium transition ${
    isActive ? "bg-accent/15 text-accent" : "text-ink-muted hover:text-ink"
  }`;

export function Layout() {
  const { dark, toggle } = useTheme();
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-white/10 bg-surface/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <Link to="/" className="flex items-center gap-2 font-semibold tracking-tight">
            <span aria-hidden="true" className="text-2xl">
              ♞
            </span>
            <span>Chess Helper</span>
          </Link>
          <nav aria-label="Main" className="flex items-center gap-1">
            <NavLink to="/" end className={navClass}>
              Sync
            </NavLink>
            <NavLink to="/u/demo" className={navClass}>
              Dashboard
            </NavLink>
            <NavLink to="/u/demo/analysis" className={navClass}>
              Analysis
            </NavLink>
            <NavLink to="/u/demo/review" className={navClass}>
              Review
            </NavLink>
            <NavLink to="/u/demo/revisit" className={navClass}>
              Revisit
            </NavLink>
            <NavLink to="/u/demo/drills" className={navClass}>
              Drills
            </NavLink>
            <NavLink to="/u/demo/openings" className={navClass}>
              Openings
            </NavLink>
            <NavLink to="/u/demo/play" className={navClass}>
              Play
            </NavLink>
            <button
              type="button"
              onClick={toggle}
              className="ml-2 rounded-lg border border-white/15 px-3 py-1.5 text-sm"
              aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
            >
              {dark ? "☀" : "☾"}
            </button>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8">
        <Outlet />
      </main>
      <footer className="mx-auto max-w-6xl px-4 pb-8 text-xs text-ink-muted">
        Deterministic analysis. The coach explains engine-verified facts only.
      </footer>
    </div>
  );
}
