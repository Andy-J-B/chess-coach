import type { Orientation } from "@/lib/board";

export type EngineScore = { cp: number; mate?: number | null };

/** Format an engine score from the given side's point of view. */
export function formatEngineScore(score: EngineScore, color: Orientation): string {
  if (score.mate != null) {
    const mate = color === "white" ? score.mate : -score.mate;
    const moves = Math.max(1, Math.ceil(Math.abs(mate) / 2));
    return `${mate >= 0 ? "+" : "-"}M${moves}`;
  }
  const cp = (color === "white" ? score.cp : -score.cp) / 100;
  return `${cp >= 0 ? "+" : ""}${cp.toFixed(2)}`;
}
