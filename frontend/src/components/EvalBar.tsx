export function EvalBar({ winPct, label = "White" }: { winPct: number; label?: string }) {
  const clamped = Math.max(0, Math.min(100, winPct));
  return (
    <div
      className="space-y-1"
      aria-label={`${label} winning chances ${clamped.toFixed(0)} percent`}
    >
      <div className="flex justify-between text-xs text-ink-muted">
        <span>{label}</span>
        <span>{clamped.toFixed(0)}%</span>
      </div>
      <div className="h-3 overflow-hidden rounded-full bg-black/60">
        <div
          className="h-full bg-white transition-all duration-300"
          style={{ width: `${clamped}%` }}
        />
      </div>
    </div>
  );
}
