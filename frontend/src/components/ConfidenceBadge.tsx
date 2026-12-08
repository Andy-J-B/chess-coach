const STYLES = {
  low: "border-warning/40 text-warning",
  medium: "border-accent/40 text-accent",
  high: "border-success/40 text-success",
};

export function ConfidenceBadge({ confidence }: { confidence: "low" | "medium" | "high" }) {
  return (
    <span
      className={`rounded-full border px-2 py-0.5 text-[11px] uppercase tracking-wide ${STYLES[confidence]}`}
    >
      {confidence} confidence
    </span>
  );
}
