const STAGES = ["ingest", "analysis", "tagging", "scoring", "scenarios"] as const;

const LABELS: Record<string, string> = {
  ingest: "Fetch games",
  analysis: "Engine analysis",
  tagging: "Find weaknesses",
  scoring: "Score skills",
  scenarios: "Build drills",
};

export function ProgressStepper({
  stage,
  progress,
}: {
  stage: string | null | undefined;
  progress: number;
}) {
  const normalized = stage === "starting" || stage === "queued" ? "ingest" : (stage ?? "ingest");
  const active = STAGES.indexOf(normalized as (typeof STAGES)[number]);
  return (
    <div aria-live="polite" className="space-y-3">
      <div className="h-2 overflow-hidden rounded-full bg-white/10">
        <div
          className="h-full rounded-full bg-accent transition-all duration-500"
          style={{ width: `${Math.round(Math.min(1, Math.max(0, progress)) * 100)}%` }}
        />
      </div>
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {STAGES.map((item, index) => {
          const state = index < active ? "done" : index === active ? "active" : "pending";
          return (
            <li
              key={item}
              className={`rounded-lg border px-2 py-1.5 text-xs ${
                state === "done"
                  ? "border-accent/30 text-accent"
                  : state === "active"
                    ? "border-accent bg-accent/10 text-ink"
                    : "border-white/10 text-ink-muted"
              }`}
            >
              <span aria-hidden="true">
                {state === "done" ? "✓ " : state === "active" ? "● " : "○ "}
              </span>
              {LABELS[item] ?? item}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
