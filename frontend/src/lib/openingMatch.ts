import type { OpeningSummary } from "@/api/client";

function normalize(value: string): string {
  return value.trim().toLowerCase().replace(/\s+/g, " ");
}

/** Chess.com opening names often append the variation after a colon. */
export function baseOpeningName(value: string): string {
  return normalize(value.split(":")[0] ?? value);
}

/**
 * Match a game's opening name (e.g. "Italian Game: Giuoco Piano") to a curated
 * opening book entry. Prefers an exact base-name match, then the longest book
 * name contained in the game's base name.
 */
export function matchOpening(
  gameOpeningName: string | null | undefined,
  openings: OpeningSummary[],
): OpeningSummary | null {
  if (!gameOpeningName || openings.length === 0) {
    return null;
  }
  const base = baseOpeningName(gameOpeningName);
  if (!base) {
    return null;
  }
  const exact = openings.find((opening) => baseOpeningName(opening.name) === base);
  if (exact) {
    return exact;
  }
  const full = normalize(gameOpeningName);
  const ranked = [...openings].sort(
    (left, right) => baseOpeningName(right.name).length - baseOpeningName(left.name).length,
  );
  return (
    ranked.find((opening) => {
      const candidate = baseOpeningName(opening.name);
      return candidate.length > 0 && full.includes(candidate);
    }) ?? null
  );
}
