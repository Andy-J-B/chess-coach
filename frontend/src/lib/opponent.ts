import type { PlayRating, PlayRatingsResponse } from "@/api/client";

export const MIN_TARGET_ELO = 400;
export const MAX_TARGET_ELO = 3000;
export const FALLBACK_TARGET_ELO = 1200;
export const TIME_CLASSES = ["rapid", "blitz", "bullet", "daily"] as const;

export type TimeClass = (typeof TIME_CLASSES)[number];
export type OpponentSource = "latest" | TimeClass | "custom";
export type PlayerColorPreference = "white" | "black";

export type OpponentPreference = {
  source: OpponentSource;
  offset: number;
  customTarget: number;
  color: PlayerColorPreference;
};

export type ResolvedOpponent = {
  targetElo: number | null;
  basisLabel: string;
  rating: PlayRating | null;
  clamped: boolean;
};

export const DEFAULT_OPPONENT_PREFERENCE: OpponentPreference = {
  source: "latest",
  offset: 0,
  customTarget: FALLBACK_TARGET_ELO,
  color: "white",
};

const PREFERENCE_EVENT = "chess-helper:opponent-preference";

function storageKey(username: string): string {
  return `chess-helper:opponent:v1:${username.trim().toLowerCase()}`;
}

function isTimeClass(value: unknown): value is TimeClass {
  return typeof value === "string" && TIME_CLASSES.includes(value as TimeClass);
}

function isSource(value: unknown): value is OpponentSource {
  return value === "latest" || value === "custom" || isTimeClass(value);
}

function clamp(value: number, low: number, high: number): number {
  return Math.max(low, Math.min(high, value));
}

export function clampTarget(target: number): number {
  return clamp(Math.round(target), MIN_TARGET_ELO, MAX_TARGET_ELO);
}

export function loadOpponentPreference(username: string): OpponentPreference {
  if (typeof window === "undefined") {
    return DEFAULT_OPPONENT_PREFERENCE;
  }
  try {
    const raw = window.localStorage.getItem(storageKey(username));
    if (!raw) {
      return DEFAULT_OPPONENT_PREFERENCE;
    }
    const value = JSON.parse(raw) as Partial<OpponentPreference>;
    const offset = Number(value.offset);
    const customTarget = Number(value.customTarget);
    return {
      source: isSource(value.source) ? value.source : DEFAULT_OPPONENT_PREFERENCE.source,
      offset: Number.isFinite(offset) ? clamp(Math.round(offset / 50) * 50, -300, 500) : 0,
      customTarget: Number.isFinite(customTarget) ? clampTarget(customTarget) : FALLBACK_TARGET_ELO,
      color: value.color === "black" ? "black" : "white",
    };
  } catch {
    return DEFAULT_OPPONENT_PREFERENCE;
  }
}

export function saveOpponentPreference(username: string, preference: OpponentPreference) {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(storageKey(username), JSON.stringify(preference));
  window.dispatchEvent(new CustomEvent(PREFERENCE_EVENT));
}

export function subscribeOpponentPreference(listener: () => void): () => void {
  if (typeof window === "undefined") {
    return () => undefined;
  }
  window.addEventListener(PREFERENCE_EVENT, listener);
  return () => window.removeEventListener(PREFERENCE_EVENT, listener);
}

export function resolveOpponent(
  preference: OpponentPreference,
  ratings: PlayRatingsResponse,
): ResolvedOpponent {
  if (preference.source === "custom") {
    return {
      targetElo: clampTarget(preference.customTarget),
      basisLabel: "Custom target",
      rating: null,
      clamped: false,
    };
  }

  const rating =
    preference.source === "latest"
      ? ratings.latest_rated
      : (ratings.by_time_class.find((item) => item.time_class === preference.source) ?? null);
  if (!rating) {
    return {
      targetElo: null,
      basisLabel:
        preference.source === "latest"
          ? "No rated games synced yet"
          : `No rated ${labelForTimeClass(preference.source)} games synced yet`,
      rating: null,
      clamped: false,
    };
  }

  const raw = rating.rating + preference.offset;
  const target = clampTarget(raw);
  const className = rating.time_class ? labelForTimeClass(rating.time_class) : "rated";
  const source =
    preference.source === "latest" ? "Latest rated game" : `Latest ${className} rated game`;
  const offsetLabel =
    preference.offset === 0 ? "" : ` · ${preference.offset > 0 ? "+" : ""}${preference.offset}`;
  return {
    targetElo: target,
    basisLabel: `${source} · ${rating.rating}${offsetLabel}`,
    rating,
    clamped: target !== raw,
  };
}

export function fallbackOpponent(preference: OpponentPreference): number {
  return preference.source === "custom"
    ? clampTarget(preference.customTarget)
    : FALLBACK_TARGET_ELO;
}

export function labelForTimeClass(timeClass: string): string {
  return timeClass.charAt(0).toUpperCase() + timeClass.slice(1);
}

export function newGameSeed(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `game-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}
