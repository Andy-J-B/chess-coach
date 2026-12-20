import type { ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useGames } from "@/api/queries";
import { ErrorBanner } from "@/components/ErrorBanner";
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
      <dd className="mt-0.5 text-lg font-semibold">{value}</dd>
    </div>
  );
}

export function GamesPage() {
  const { username = "" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const scopeParam = searchParams.get("scope");
  const scope = SCOPES.includes(scopeParam as (typeof SCOPES)[number])
    ? (scopeParam as (typeof SCOPES)[number])
    : "all";
  const games = useGames(username, scope === "all" ? undefined : scope);
  const items = games.data?.items ?? [];
  const analysed = items.filter((game) => game.analysis_depth != null).length;
  const accuracies = items
    .map((game) => game.accuracy_user)
    .filter((value): value is number => typeof value === "number");
  const averageAccuracy = accuracies.length
    ? accuracies.reduce((total, value) => total + value, 0) / accuracies.length
    : null;

  const setScope = (value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value === "all") {
      next.delete("scope");
    } else {
      next.set("scope", value);
    }
    setSearchParams(next);
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link to={`/u/${username}`} className="text-xs text-accent hover:underline">
            ← Dashboard
          </Link>
          <h1 className="text-2xl font-bold">Game analysis</h1>
          <p className="text-sm text-ink-muted">
            Your last 50 games, evaluated move-by-move with Stockfish. Open any game for the eval
            graph, classifications and coach notes.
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
            Sync your Chess.com account to fetch your last 50 games and run Stockfish over them.
          </p>
          <Link to="/" className="btn-primary mt-4">
            Sync games
          </Link>
        </div>
      ) : (
        <section className="grid gap-3 lg:grid-cols-2" aria-label="Games">
          {items.map((game) => {
            const when = dateLabel(game.end_time);
            const color = game.user_color === "white" ? "White" : "Black";
            return (
              <article key={game.id} className="card">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <Link
                      to={`/games/${game.id}`}
                      className="text-lg font-semibold hover:text-accent"
                    >
                      {color} vs {game.opponent ?? "Opponent"}
                    </Link>
                    <p className="mt-1 text-xs text-ink-muted">
                      {game.opening_name ?? "Unknown opening"}
                      {when ? ` · ${when}` : ""}
                      {game.time_class ? ` · ${game.time_class}` : ""}
                    </p>
                  </div>
                  <div className="flex shrink-0 flex-wrap justify-end gap-1">
                    <span className={`chip capitalize ${resultTone(game.result)}`}>
                      {game.result ?? "—"}
                    </span>
                    {game.time_control ? <span className="chip">{game.time_control}</span> : null}
                  </div>
                </div>

                {game.analysis_depth != null ? (
                  <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <Stat
                      label="Your accuracy"
                      value={game.accuracy_user != null ? `${game.accuracy_user.toFixed(1)}%` : "—"}
                    />
                    <Stat
                      label="Opponent acc."
                      value={
                        game.accuracy_opponent != null
                          ? `${game.accuracy_opponent.toFixed(1)}%`
                          : "—"
                      }
                    />
                    <Stat
                      label="Your ACPL"
                      value={game.acpl_user != null ? game.acpl_user.toFixed(1) : "—"}
                    />
                    <Stat
                      label="Blunders / mistakes / inacc."
                      value={`${game.blunders_user ?? 0} / ${game.mistakes_user ?? 0} / ${
                        game.inaccuracies_user ?? 0
                      }`}
                    />
                  </dl>
                ) : (
                  <p className="mt-4 rounded-lg border border-warning/40 bg-warning/10 p-2 text-xs text-warning">
                    Not analysed yet. Run a sync to send this game through Stockfish.
                  </p>
                )}

                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <Link to={`/games/${game.id}`} className="btn-secondary px-3 py-1.5 text-xs">
                    Open move-by-move review
                  </Link>
                  {game.url ? (
                    <a
                      href={game.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-xs text-accent hover:underline"
                    >
                      Chess.com ↗
                    </a>
                  ) : null}
                  {game.analysis_depth != null ? (
                    <span className="ml-auto text-[11px] text-ink-muted">
                      Stockfish depth {game.analysis_depth}
                    </span>
                  ) : null}
                </div>
              </article>
            );
          })}
        </section>
      )}
    </div>
  );
}
