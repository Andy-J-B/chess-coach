import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useTheme } from "@/hooks/useTheme";
import { storedUsername } from "@/lib/username";

const navClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-1.5 text-sm font-medium transition ${
    isActive ? "bg-accent/15 text-accent" : "text-ink-muted hover:text-ink"
  }`;

function currentUsername(pathname: string): string {
  const match = pathname.match(/^\/u\/([^/]+)/);
  if (match?.[1]) {
    return decodeURIComponent(match[1]);
  }
  return storedUsername() ?? "demo";
}

export function Layout() {
  const { dark, toggle } = useTheme();
  const { pathname } = useLocation();
  const username = currentUsername(pathname);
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
            <NavLink to={`/u/${username}`} end className={navClass}>
              Dashboard
            </NavLink>
            <NavLink to={`/u/${username}/analysis`} className={navClass}>
              Analysis
            </NavLink>
            <NavLink to={`/u/${username}/review`} className={navClass}>
              Review
            </NavLink>
            <NavLink to={`/u/${username}/revisit`} className={navClass}>
              Revisit
            </NavLink>
            <NavLink to={`/u/${username}/drills`} className={navClass}>
              Drills
            </NavLink>
            <NavLink to={`/u/${username}/openings`} className={navClass}>
              Openings
            </NavLink>
            <NavLink to={`/u/${username}/play`} className={navClass}>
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
