import { Link } from "react-router-dom";
import type { WeaknessItem } from "@/api/client";

export function WeaknessCard({
  item,
  username,
  rank,
  maxSeverity,
}: {
  item: WeaknessItem;
  username: string;
  rank: number;
  maxSeverity: number;
}) {
  const width = maxSeverity > 0 ? Math.max(6, (item.severity / maxSeverity) * 100) : 0;
  return (
    <article className="rounded-xl border border-white/10 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-medium">
            <span className="mr-2 text-ink-muted">#{rank}</span>
            {item.label}
          </h3>
          <p className="mt-1 text-xs text-ink-muted">
            {item.occurrences}/{item.sample_size} opportunities · avg −
            {item.avg_win_loss.toFixed(1)}% win chances
          </p>
        </div>
        {item.low_confidence ? (
          <span className="chip border-warning/40 text-warning">Low evidence</span>
        ) : null}
      </div>
      <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/10" aria-hidden="true">
        <div className="h-full rounded-full bg-danger" style={{ width: `${width}%` }} />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Link
          to={`/u/${username}/drills?focus=${encodeURIComponent(item.key)}`}
          className="btn-primary px-3 py-1.5 text-xs"
        >
          Practice this
        </Link>
        <Link
          to={`/u/${username}/review?focus=${encodeURIComponent(item.key)}`}
          className="btn-secondary px-3 py-1.5 text-xs"
        >
          Review {item.occurrences} mistake{item.occurrences === 1 ? "" : "s"}
        </Link>
        {item.example_move_ids?.length ? (
          <details className="text-xs text-ink-muted">
            <summary className="cursor-pointer select-none hover:text-ink">See examples</summary>
            <ul className="mt-2 flex flex-wrap gap-1">
              {item.example_move_ids.map((moveId) => (
                <li key={moveId} className="chip">
                  move #{moveId}
                </li>
              ))}
            </ul>
          </details>
        ) : null}
      </div>
    </article>
  );
}
