const STYLES: Record<string, { label: string; symbol: string; className: string }> = {
  best: { label: "Best", symbol: "★", className: "text-accent" },
  excellent: { label: "Excellent", symbol: "!", className: "text-success" },
  good: { label: "Good", symbol: "✓", className: "text-ink-muted" },
  inaccuracy: { label: "Inaccuracy", symbol: "?!", className: "text-warning" },
  mistake: { label: "Mistake", symbol: "?", className: "text-warning" },
  blunder: { label: "Blunder", symbol: "??", className: "text-danger" },
};

export function ClassificationBadge({
  classification,
  showLabel = false,
}: {
  classification: string | null | undefined;
  showLabel?: boolean;
}) {
  if (!classification) {
    return null;
  }
  const style = STYLES[classification] ?? {
    label: classification,
    symbol: "•",
    className: "text-ink-muted",
  };
  return (
    <span
      className={`inline-flex items-center gap-1 text-xs font-bold ${style.className}`}
      aria-label={style.label}
      title={style.label}
    >
      <span aria-hidden="true">{style.symbol}</span>
      {showLabel ? <span className="font-medium">{style.label}</span> : null}
    </span>
  );
}
