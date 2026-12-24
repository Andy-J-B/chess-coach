import { useCallback, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import type { GameSummary } from "@/api/client";
import { useGames } from "@/api/queries";
import { ErrorBanner } from "@/components/ErrorBanner";
import { GameAnalysisView } from "@/components/GameAnalysisView";
import { Loading } from "@/components/Loading";

const SCOPES = ["all", "bullet", "blitz", "rapid"] as const;

function dateLabel(value: string | null | undefined): string | null {
  if (!value) {
    return null;
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? null
    : date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function resultTone(result: string | null | undefined): string {
  if (result === "win") {
    return "border-success/40 text-success";
  }
  if (result === "loss") {
    return "border-danger/40 text-danger";
  }
  return "border-white/15 text-ink-muted";
}

function Stat({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div>
      <dt className="text-[11px] uppercase tracking-wide text-ink-muted">{label}</dt>
      <dd className="mt-0.5 text-sm font-semibold">{value}</dd>
    </div>
  );
}

function GameListItem({
  game,
  selected,
  onSelect,
}: {
  game: GameSummary;
  selected: boolean;
  onSelect: () => void;
}) {
  const when = dateLabel(game.end_time);
  const color = game.user_color === "white" ? "White" : "Black";
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onSelect}
      className={`w-full rounded-xl border p-3 text-left transition ${
        selected
          ? "border-accent/60 bg-accent/10"
          : "border-white/10 hover:border-white/25 hover:bg-white/5"
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold">
            {color} vs {game.opponent ?? "Opponent"}
          </p>
          <p className="mt-0.5 truncate text-[11px] text-ink-muted">
            {game.opening_name ?? "Unknown opening"}
          </p>
        </div>
        <span className={`chip shrink-0 capitalize ${resultTone(game.result)}`}>
          {game.result ?? "—"}
        </span>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-ink-muted">
        {game.analysis_depth != null ? (
          <span className="font-medium text-ink">
            {game.accuracy_user != null ? `${game.accuracy_user.toFixed(1)}%` : "—"}
          </span>
        ) : (
          <span className="text-warning">Not analysed</span>
        )}
        {when ? <span>· {when}</span> : null}
        {game.time_class ? <span>· {game.time_class}</span> : null}
      </div>
      {game.analysis_depth != null ? (
        <dl className="mt-3 grid grid-cols-2 gap-2">
          <Stat
            label="Blunders"
            value={
              <>
                {game.blunders_user ?? 0} / {game.mistakes_user ?? 0} /{" "}
                {game.inaccuracies_user ?? 0}
              </>
            }
          />
          <Stat label="ACPL" value={game.acpl_user != null ? game.acpl_user.toFixed(1) : "—"} />
        </dl>
      ) : null}
    </button>
  );
}

export function AnalysisPage() {
  const { username = "demo" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const scopeParam = searchParams.get("scope");
  const scope = SCOPES.includes(scopeParam as (typeof SCOPES)[number])
    ? (scopeParam as (typeof SCOPES)[number])
    : "all";
  const games = useGames(username, scope === "all" ? undefined : scope, 10);
  const items = games.data?.items ?? [];
  const analysed = items.filter((game) => game.analysis_depth != null).length;
  const accuracies = items
    .map((game) => game.accuracy_user)
    .filter((value): value is number => typeof value === "number");
  const averageAccuracy = accuracies.length
    ? accuracies.reduce((total, value) => total + value, 0) / accuracies.length
    : null;

  const gameParam = Number(searchParams.get("game") ?? "");
  const selectedGame = items.find((game) => game.id === gameParam) ?? items[0] ?? null;
  const plyParam = Number(searchParams.get("ply") ?? "");
  const initialPly = Number.isFinite(plyParam) && plyParam >= 1 ? plyParam : undefined;

  const setScope = (value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value === "all") {
      next.delete("scope");
    } else {
      next.set("scope", value);
    }
    setSearchParams(next);
  };

  const selectGame = (gameId: number) => {
    const next = new URLSearchParams(searchParams);
    next.set("game", String(gameId));
    next.delete("ply");
    setSearchParams(next);
  };

  const handlePlyChange = useCallback(
    (ply: number) => {
      setSearchParams(
        (previous) => {
          const next = new URLSearchParams(previous);
          if (selectedGame) {
            next.set("game", String(selectedGame.id));
          }
          next.set("ply", String(ply));
          return next;
        },
        { replace: true },
      );
    },
    [selectedGame, setSearchParams],
  );

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link to={`/u/${username}`} className="text-xs text-accent hover:underline">
            ← Dashboard
          </Link>
          <h1 className="text-2xl font-bold">Analysis</h1>
          <p className="text-sm text-ink-muted">
            Most recent 10 games, evaluated move-by-move with Stockfish. Pick a game to see the full
            analysis, study its opening, drill the mistakes, or keep playing from any position.
          </p>
        </div>
        <div className="flex flex-wrap gap-1" role="tablist" aria-label="Time class">
          {SCOPES.map((item) => (
            <button
              key={item}
              type="button"
              role="tab"
              aria-selected={scope === item}
              onClick={() => setScope(item)}
              className={`rounded-lg px-3 py-1.5 text-sm capitalize ${
                scope === item ? "bg-accent text-black" : "border border-white/15 text-ink-muted"
              }`}
            >
              {item}
            </button>
          ))}
        </div>
      </header>

      <section className="flex flex-wrap items-center gap-3 text-sm text-ink-muted">
        {games.data ? (
          <>
            <span>{items.length} games</span>
            <span>·</span>
            <span>{analysed} analysed</span>
            {averageAccuracy != null ? (
              <>
                <span>·</span>
                <span>average accuracy {averageAccuracy.toFixed(1)}%</span>
              </>
            ) : null}
          </>
        ) : (
          <span>Loading your recent games…</span>
        )}
      </section>

      {games.isPending ? (
        <Loading label="Loading games" />
      ) : games.error ? (
        <ErrorBanner message="Could not load your games." onRetry={() => games.refetch()} />
      ) : items.length === 0 ? (
        <div className="card text-center">
          <h2 className="text-lg font-semibold">No analysed games yet</h2>
          <p className="mt-2 text-sm text-ink-muted">
            Sync your Chess.com account to fetch your recent games and run Stockfish over them.
          </p>
          <Link to="/" className="btn-primary mt-4">
            Sync games
          </Link>
        </div>
      ) : (
        <div className="grid gap-6 xl:grid-cols-[300px_minmax(0,1fr)]">
          <aside
            aria-label="Past games"
            className="space-y-2 xl:max-h-[80vh] xl:overflow-y-auto xl:pr-1"
          >
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold">Past games</h2>
              <span className="text-xs text-ink-muted">{items.length} shown</span>
            </div>
            <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-1">
              {items.map((game) => (
                <GameListItem
                  key={game.id}
                  game={game}
                  selected={selectedGame?.id === game.id}
                  onSelect={() => selectGame(game.id)}
                />
              ))}
            </div>
          </aside>

          {selectedGame ? (
            <section aria-label="Selected game analysis" className="min-w-0">
              <div className="card">
                <GameAnalysisView
                  key={selectedGame.id}
                  gameId={selectedGame.id}
                  username={username}
                  initialPly={initialPly}
                  onPlyChange={handlePlyChange}
                  headingLevel="h2"
                  showFullReviewLink
                />
              </div>
            </section>
          ) : null}
        </div>
      )}
    </div>
  );
}
