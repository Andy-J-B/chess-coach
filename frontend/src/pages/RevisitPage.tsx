import { useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import type { MistakeExample } from "@/api/client";
import { useGame, useMistakes } from "@/api/queries";
import { ClassificationBadge } from "@/components/ClassificationBadge";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Loading } from "@/components/Loading";
import { PlayVsStockfish } from "@/components/PlayVsStockfish";
import { TagChip } from "@/components/TagChip";
import { orientationFor } from "@/lib/board";

const SCOPES = ["all", "bullet", "blitz", "rapid"] as const;
type Sort = "recent" | "worst";

function dateLabel(value: string | null | undefined): string | null {
  if (!value) {
    return null;
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? null
    : date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function MistakeButton({
  item,
  selected,
  onSelect,
}: {
  item: MistakeExample;
  selected: boolean;
  onSelect: () => void;
}) {
  const date = dateLabel(item.end_time);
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
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-2">
          <ClassificationBadge classification={item.classification} />
          <span className="font-semibold">{item.san}</span>
        </span>
        <span className="chip">−{Math.round(item.win_loss ?? 0)}%</span>
      </div>
      <p className="mt-1 text-xs text-ink-muted">
        {item.best_san ? `engine: ${item.best_san} · ` : ""}vs {item.opponent ?? "opponent"}
        {date ? ` · ${date}` : ""}
      </p>
    </button>
  );
}

export function RevisitPage() {
  const { username = "demo" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const scopeParam = searchParams.get("scope");
  const scope = SCOPES.includes(scopeParam as (typeof SCOPES)[number])
    ? (scopeParam as (typeof SCOPES)[number])
    : "all";
  const sort: Sort = searchParams.get("sort") === "worst" ? "worst" : "recent";
  const mistakes = useMistakes(username, { scope, sort, limit: 50 });
  const items = useMemo(() => mistakes.data?.items ?? [], [mistakes.data]);
  const [selectedMoveId, setSelectedMoveId] = useState<number | null>(null);
  const selected = items.find((item) => item.move_id === selectedMoveId) ?? items[0] ?? null;
  const game = useGame(selected?.game_id ?? null);
  const selectedMove =
    selected && game.data
      ? (game.data.moves.find((move) => move.ply === selected.ply) ?? null)
      : null;

  const setParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(searchParams);
    if (value === null) {
      next.delete(key);
    } else {
      next.set(key, value);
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
          <h1 className="text-2xl font-bold">Revisit</h1>
          <p className="text-sm text-ink-muted">
            Go back to a costly position from your recent games and play on against your configured
            AI opponent.
          </p>
        </div>
        <div className="flex flex-wrap gap-1" role="tablist" aria-label="Time class">
          {SCOPES.map((item) => (
            <button
              key={item}
              type="button"
              role="tab"
              aria-selected={scope === item}
              onClick={() => setParam("scope", item === "all" ? null : item)}
              className={`rounded-lg px-3 py-1.5 text-sm capitalize ${
                scope === item ? "bg-accent text-black" : "border border-white/15 text-ink-muted"
              }`}
            >
              {item}
            </button>
          ))}
        </div>
      </header>

      <section className="flex flex-wrap items-center justify-between gap-3">
        <span className="text-sm text-ink-muted">
          {mistakes.data
            ? `${mistakes.data.total} position${mistakes.data.total === 1 ? "" : "s"} to revisit`
            : "Finding your costly positions…"}
        </span>
        <div className="flex gap-1" role="group" aria-label="Sort positions">
          {(
            [
              ["recent", "Most recent"],
              ["worst", "Most costly"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={sort === value}
              onClick={() => setParam("sort", value === "recent" ? null : value)}
              className={`rounded-lg px-3 py-1.5 text-xs ${
                sort === value ? "bg-accent text-black" : "border border-white/15 text-ink-muted"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </section>

      {mistakes.isPending ? (
        <Loading label="Loading positions" />
      ) : mistakes.error ? (
        <ErrorBanner message="Could not load your mistakes." onRetry={() => mistakes.refetch()} />
      ) : !selected ? (
        <div className="card text-center">
          <h2 className="text-lg font-semibold">No positions to revisit</h2>
          <p className="mt-2 text-sm text-ink-muted">
            Sync and analyse more games, then come back to replay the costly moments against
            Stockfish.
          </p>
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            <Link to={`/u/${username}`} className="btn-secondary">
              Back to dashboard
            </Link>
            <Link to={`/u/${username}/review`} className="btn-secondary">
              Open mistake review
            </Link>
          </div>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
          <section className="space-y-4">
            {game.isPending ? (
              <Loading label="Loading position" />
            ) : game.error ? (
              <ErrorBanner
                message="Could not load this game's position."
                onRetry={() => game.refetch()}
              />
            ) : game.data && selectedMove ? (
              <PlayVsStockfish
                key={selected.move_id}
                initialFen={selectedMove.fen_before}
                playerColor={orientationFor(game.data.user_color)}
                label="Revisit board"
                username={username}
              />
            ) : (
              <div className="card">
                <p className="text-sm text-ink-muted">
                  This move's position is not available in the stored game.
                </p>
              </div>
            )}
          </section>

          <aside className="space-y-4">
            {selected ? (
              <div className="card">
                <div className="flex flex-wrap items-center gap-2">
                  <ClassificationBadge classification={selected.classification} showLabel />
                  <span className="chip">−{Math.round(selected.win_loss ?? 0)}% win chances</span>
                </div>
                <h2 className="mt-2 text-lg font-semibold">{selected.san}</h2>
                <p className="mt-1 text-sm text-ink-muted">
                  You played {selected.san}
                  {selected.best_san ? (
                    <>
                      {" "}
                      · engine preferred{" "}
                      <span className="font-medium text-success">{selected.best_san}</span>
                    </>
                  ) : null}
                </p>
                <p className="mt-2 text-sm text-ink-muted">
                  {selected.opening_name ?? "Unknown opening"} · vs{" "}
                  {selected.opponent ?? "opponent"} · {selected.result ?? "result unknown"}
                  {selected.time_class ? ` · ${selected.time_class}` : ""}
                  {dateLabel(selected.end_time) ? ` · ${dateLabel(selected.end_time)}` : ""}
                </p>
                <div className="mt-3 flex flex-wrap items-center gap-1">
                  {(selected.tags ?? []).map((tag) => (
                    <TagChip key={tag} tag={tag} />
                  ))}
                  {selected.phase ? <span className="chip">{selected.phase}</span> : null}
                </div>
                <p className="mt-3 text-xs text-ink-muted">
                  You are playing from the position before your move. Try a better move and keep
                  going against your configured AI opponent.
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Link
                    to={`/games/${selected.game_id}?ply=${selected.ply}`}
                    className="btn-secondary px-3 py-1.5 text-xs"
                  >
                    Open in game review
                  </Link>
                  {selected.scenario_id ? (
                    <Link
                      to={`/u/${username}/drills?scenario=${selected.scenario_id}`}
                      className="btn-secondary px-3 py-1.5 text-xs"
                    >
                      Practise this drill
                    </Link>
                  ) : null}
                </div>
              </div>
            ) : null}

            <div className="card max-h-[420px] overflow-y-auto">
              <h2 className="text-sm font-semibold">Pick a past position</h2>
              <div className="mt-3 space-y-2">
                {items.map((item) => (
                  <MistakeButton
                    key={item.move_id}
                    item={item}
                    selected={item.move_id === selected.move_id}
                    onSelect={() => setSelectedMoveId(item.move_id)}
                  />
                ))}
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
