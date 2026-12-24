import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { SkillDimensionScore } from "@/api/client";
import { ApiError } from "@/api/client";
import { useGames, useSkills, useSummary, useWeaknesses } from "@/api/queries";
import { ConfidenceBadge } from "@/components/ConfidenceBadge";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Loading } from "@/components/Loading";
import { SkillRadar } from "@/components/SkillRadar";
import { WeaknessCard } from "@/components/WeaknessCard";

const SCOPES = ["all", "bullet", "blitz", "rapid"] as const;

const LABELS: Record<string, string> = {
  tactics: "Tactics",
  opening: "Opening",
  endgame: "Endgame",
  time_management: "Time management",
  overall_accuracy: "Overall accuracy",
};

function delta(value: number | null | undefined) {
  if (value === null || value === undefined) {
    return <span className="text-ink-muted">no baseline</span>;
  }
  const positive = value >= 0;
  return (
    <span className={positive ? "text-success" : "text-danger"}>
      {positive ? "▲" : "▼"} {Math.abs(value).toFixed(1)}
    </span>
  );
}

function SkillCard({ dimension }: { dimension: SkillDimensionScore }) {
  return (
    <article className="rounded-xl border border-white/10 p-4">
      <div className="flex items-start justify-between gap-2">
        <h3 className="font-medium">{LABELS[dimension.key] ?? dimension.key}</h3>
        <ConfidenceBadge confidence={dimension.confidence} />
      </div>
      <div className="mt-2 flex items-baseline gap-2">
        <span className="text-3xl font-bold">{Math.round(dimension.score)}</span>
        <span className="text-xs text-ink-muted">/ 100</span>
        <span className="ml-auto text-xs">
          {delta(dimension.delta_vs_baseline)}
          {dimension.baseline_estimated ? (
            <span
              title="Baseline is approximate, not population data."
              className="ml-1 cursor-help"
            >
              ⓘ
            </span>
          ) : null}
        </span>
      </div>
      <p className="mt-1 text-xs text-ink-muted">
        trend{" "}
        {dimension.trend === null || dimension.trend === undefined
          ? "—"
          : dimension.trend.toFixed(1)}{" "}
        · {dimension.sample_size} samples
      </p>
      {Object.keys(dimension.components ?? {}).length ? (
        <details className="mt-2 text-xs text-ink-muted">
          <summary className="cursor-pointer select-none hover:text-ink">Components</summary>
          <ul className="mt-1 space-y-0.5">
            {Object.entries(dimension.components ?? {}).map(([key, value]) => (
              <li key={key} className="flex justify-between gap-3">
                <span>{key.replaceAll("_", " ")}</span>
                <span>{value}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </article>
  );
}

export function DashboardPage() {
  const { username = "" } = useParams();
  const [scope, setScope] = useState<(typeof SCOPES)[number]>("all");
  const skills = useSkills(username, scope);
  const weaknesses = useWeaknesses(username, scope);
  const summary = useSummary(username);
  const games = useGames(username);

  const unsynced = games.error instanceof ApiError && games.error.code === "user_not_synced";
  const maxSeverity = Math.max(0, ...(weaknesses.data?.items.map((item) => item.severity) ?? []));

  if (unsynced) {
    return (
      <div className="mx-auto max-w-xl">
        <ErrorBanner message={`No analysed games for “${username}” yet.`} />
        <Link to="/" className="btn-primary mt-4">
          Sync this player
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.2em] text-accent">Dashboard</p>
          <h1 className="text-3xl font-bold">{username}</h1>
          <p className="text-sm text-ink-muted">Last {skills.data?.window_games ?? 10} games</p>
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

      <section className="grid gap-6 lg:grid-cols-[0.9fr_1.1fr]">
        <div className="card">
          <h2 className="text-lg font-semibold">Skill profile</h2>
          <p className="text-xs text-ink-muted">Green is you; grey is the baseline.</p>
          {skills.isPending ? (
            <Loading label="Loading skills" />
          ) : skills.error ? (
            <ErrorBanner message="Could not load skill scores." onRetry={() => skills.refetch()} />
          ) : (
            <SkillRadar dimensions={skills.data?.dimensions ?? []} />
          )}
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {skills.data?.dimensions.map((dimension) => (
            <SkillCard key={dimension.key} dimension={dimension} />
          ))}
          {skills.isPending ? <Loading label="Loading skill cards" /> : null}
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-[1.15fr_0.85fr]">
        <div className="card">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-semibold">Weakness ranking</h2>
            <div className="flex items-center gap-3">
              <span className="text-xs text-ink-muted">severity = rate × win% lost</span>
              <Link to={`/u/${username}/review`} className="text-xs text-accent hover:underline">
                Review mistakes →
              </Link>
            </div>
          </div>
          {weaknesses.isPending ? (
            <Loading label="Loading weaknesses" />
          ) : weaknesses.error ? (
            <ErrorBanner
              message="Could not load weaknesses."
              onRetry={() => weaknesses.refetch()}
            />
          ) : weaknesses.data?.items.length ? (
            <div className="mt-4 space-y-3">
              {weaknesses.data.items.map((item, index) => (
                <WeaknessCard
                  key={item.key}
                  item={item}
                  username={username}
                  rank={index + 1}
                  maxSeverity={maxSeverity}
                />
              ))}
            </div>
          ) : (
            <p className="mt-4 text-sm text-ink-muted">
              No recurring weakness crossed the evidence threshold yet.
            </p>
          )}
        </div>

        <div className="space-y-6">
          <section className="card">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-lg font-semibold">Coach summary</h2>
              {summary.data?.summary.used_fallback ? (
                <span className="chip border-warning/40 text-warning">template fallback</span>
              ) : null}
            </div>
            {summary.isPending ? (
              <Loading label="Loading coach summary" />
            ) : summary.error ? (
              <ErrorBanner
                message="Could not load the summary."
                onRetry={() => summary.refetch()}
              />
            ) : summary.data ? (
              <div className="mt-3 space-y-2 text-sm">
                <h3 className="font-medium text-accent">{summary.data.summary.headline}</h3>
                <p>{summary.data.summary.what_happened}</p>
                <p className="text-ink-muted">{summary.data.summary.what_was_better}</p>
                <p className="italic text-ink-muted">{summary.data.summary.lesson}</p>
              </div>
            ) : null}
          </section>

          <section className="card">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-lg font-semibold">Recent games</h2>
              <Link to={`/u/${username}/analysis`} className="text-xs text-accent hover:underline">
                All game analysis →
              </Link>
            </div>
            {games.isPending ? (
              <Loading label="Loading games" />
            ) : games.error ? (
              <ErrorBanner message="Could not load games." onRetry={() => games.refetch()} />
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-xs uppercase tracking-wide text-ink-muted">
                    <tr>
                      <th scope="col" className="py-1">
                        Opponent
                      </th>
                      <th scope="col" className="py-1">
                        Result
                      </th>
                      <th scope="col" className="py-1">
                        Acc.
                      </th>
                      <th scope="col" className="py-1">
                        Blunders
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {games.data?.items.map((game) => (
                      <tr key={game.id} className="border-t border-white/5">
                        <td className="py-2">
                          <Link to={`/games/${game.id}`} className="hover:text-accent">
                            {game.opponent ?? "Unknown"}
                          </Link>
                          <div className="text-xs text-ink-muted">{game.opening_name}</div>
                        </td>
                        <td className="py-2 capitalize">{game.result}</td>
                        <td className="py-2">{game.accuracy_user?.toFixed(1) ?? "—"}</td>
                        <td className="py-2">{game.blunders_user ?? 0}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {games.data?.items.length === 0 ? (
                  <p className="text-sm text-ink-muted">No games yet.</p>
                ) : null}
              </div>
            )}
          </section>
        </div>
      </section>
    </div>
  );
}
