import { Link, useParams, useSearchParams } from "react-router-dom";
import type { MistakeExample } from "@/api/client";
import { useMistakes } from "@/api/queries";
import { ClassificationBadge } from "@/components/ClassificationBadge";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Loading } from "@/components/Loading";
import { TagChip } from "@/components/TagChip";

const SCOPES = ["all", "bullet", "blitz", "rapid"] as const;
type Sort = "worst" | "recent";

function weaknessLabel(key: string | null): string | null {
  if (!key) {
    return null;
  }
  const [prefix, ...rest] = key.split(":");
  const value = rest.join(":").replace(/^(missed_|allowed_)/, "");
  if (prefix === "tag") {
    return value.replaceAll("_", " ");
  }
  if (prefix === "opening") {
    return `opening ${value.replaceAll(":", " as ")}`;
  }
  if (prefix === "endgame") {
    return `${value.replaceAll("_", " ")} endings`;
  }
  if (prefix === "time") {
    return "time trouble";
  }
  if (prefix === "conversion") {
    return "converting won positions";
  }
  return value.replaceAll("_", " ");
}

function dateLabel(value: string | null | undefined): string | null {
  if (!value) {
    return null;
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? null
    : date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function MistakeCard({ item, username }: { item: MistakeExample; username: string }) {
  const practiceHref = item.scenario_id
    ? `/u/${username}/drills?scenario=${item.scenario_id}`
    : item.weakness_key
      ? `/u/${username}/drills?focus=${encodeURIComponent(item.weakness_key)}`
      : `/u/${username}/drills`;
  return (
    <article className="rounded-xl border border-white/10 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <ClassificationBadge classification={item.classification} showLabel />
          <h3 className="text-lg font-semibold">{item.san}</h3>
          {item.best_san ? (
            <span className="text-xs text-ink-muted">
              engine preferred <span className="font-medium text-success">{item.best_san}</span>
            </span>
          ) : null}
        </div>
        <span className="chip">−{Math.round(item.win_loss ?? 0)}% win chances</span>
      </div>

      <p className="mt-2 text-sm text-ink-muted">
        {item.opening_name ?? "Unknown opening"} · vs {item.opponent ?? "opponent"} ·{" "}
        {item.result ?? "result unknown"}
        {item.time_class ? ` · ${item.time_class}` : ""}
        {dateLabel(item.end_time) ? ` · ${dateLabel(item.end_time)}` : ""}
      </p>

      <div className="mt-3 flex flex-wrap items-center gap-1">
        {(item.tags ?? []).map((tag) => (
          <TagChip key={tag} tag={tag} />
        ))}
        {item.phase ? <span className="chip">{item.phase}</span> : null}
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <Link
          to={`/games/${item.game_id}?ply=${item.ply}`}
          className="btn-primary px-3 py-1.5 text-xs"
        >
          Open this position
        </Link>
        <Link to={practiceHref} className="btn-secondary px-3 py-1.5 text-xs">
          {item.scenario_id ? "Practise this drill" : "Practise this pattern"}
        </Link>
      </div>
    </article>
  );
}

export function ReviewPage() {
  const { username = "" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const focus = searchParams.get("focus");
  const scopeParam = searchParams.get("scope");
  const scope = SCOPES.includes(scopeParam as (typeof SCOPES)[number])
    ? (scopeParam as (typeof SCOPES)[number])
    : "all";
  const sort: Sort = searchParams.get("sort") === "recent" ? "recent" : "worst";
  const mistakes = useMistakes(username, { scope, weakness: focus, sort });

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
          <h1 className="text-2xl font-bold">Mistake review</h1>
          <p className="text-sm text-ink-muted">
            Real positions from your games, ordered by how much winning chances they cost.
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
        <div className="flex flex-wrap items-center gap-2">
          {focus ? (
            <>
              <span className="chip border-accent/40 text-accent">
                focused on {weaknessLabel(focus) ?? focus}
              </span>
              <button
                type="button"
                className="text-xs text-ink-muted underline hover:text-ink"
                onClick={() => setParam("focus", null)}
              >
                clear filter
              </button>
            </>
          ) : (
            <span className="text-sm text-ink-muted">
              {mistakes.data
                ? `${mistakes.data.total} mistake${mistakes.data.total === 1 ? "" : "s"} found`
                : "Finding your recurring mistakes…"}
            </span>
          )}
        </div>
        <div className="flex gap-1" role="group" aria-label="Sort mistakes">
          {(
            [
              ["worst", "Most costly"],
              ["recent", "Most recent"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={sort === value}
              onClick={() => setParam("sort", value === "worst" ? null : value)}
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
        <Loading label="Loading mistakes" />
      ) : mistakes.error ? (
        <ErrorBanner message="Could not load your mistakes." onRetry={() => mistakes.refetch()} />
      ) : mistakes.data?.items.length ? (
        <section className="grid gap-3 lg:grid-cols-2">
          {mistakes.data.items.map((item) => (
            <MistakeCard key={item.move_id} item={item} username={username} />
          ))}
        </section>
      ) : (
        <div className="card text-center">
          <h2 className="text-lg font-semibold">No mistakes in this view</h2>
          <p className="mt-2 text-sm text-ink-muted">
            {focus
              ? "This weakness has no analysed positions in the selected time class yet."
              : "Sync and analyse more games, then come back to replay the costly moments."}
          </p>
          <Link to={`/u/${username}`} className="btn-secondary mt-4">
            Back to dashboard
          </Link>
        </div>
      )}
    </div>
  );
}
