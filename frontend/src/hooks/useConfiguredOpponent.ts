import { useEffect, useState } from "react";
import { fetchPlayRatings } from "@/api/client";
import {
  fallbackOpponent,
  loadOpponentPreference,
  resolveOpponent,
  clampTarget,
} from "@/lib/opponent";

export type ConfiguredOpponent = {
  loading: boolean;
  targetElo: number | null;
  basisLabel: string;
};

/**
 * Resolve the saved opponent once when a continuation board mounts. The target
 * stays fixed for that game even if the preference or synced rating changes.
 */
export function useConfiguredOpponent(username?: string): ConfiguredOpponent {
  const [state, setState] = useState<ConfiguredOpponent>(() => ({
    loading: Boolean(username),
    targetElo: null,
    basisLabel: "",
  }));

  useEffect(() => {
    if (!username) {
      setState({ loading: false, targetElo: null, basisLabel: "" });
      return;
    }
    let cancelled = false;
    const preference = loadOpponentPreference(username);
    if (preference.source === "custom") {
      setState({
        loading: false,
        targetElo: clampTarget(preference.customTarget),
        basisLabel: "Custom target",
      });
      return;
    }

    setState((current) => ({ ...current, loading: true }));
    void fetchPlayRatings(username)
      .then((ratings) => {
        if (cancelled) {
          return;
        }
        const resolved = resolveOpponent(preference, ratings);
        setState({
          loading: false,
          targetElo: resolved.targetElo ?? fallbackOpponent(preference),
          basisLabel:
            resolved.targetElo === null
              ? "Synced rating unavailable · using default"
              : resolved.basisLabel,
        });
      })
      .catch(() => {
        if (cancelled) {
          return;
        }
        setState({
          loading: false,
          targetElo: fallbackOpponent(preference),
          basisLabel: "Rating lookup failed · using default",
        });
      });
    return () => {
      cancelled = true;
    };
  }, [username]);

  return state;
}
