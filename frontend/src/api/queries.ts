import { useMutation, useQuery } from "@tanstack/react-query";
import {
  fetchEngineEvaluation,
  fetchGame,
  fetchGames,
  fetchHint,
  fetchJob,
  fetchMistakes,
  fetchMoveExplanation,
  fetchOpeningBookMoves,
  fetchPlayRatings,
  fetchOpenings,
  fetchScenarioQueue,
  fetchSkills,
  fetchSummary,
  fetchWeaknesses,
  generateScenarios,
  playOpeningMove,
  startOpening,
  submitAttempt,
  syncUser,
} from "./client";
import type { OpeningColor } from "./client";

export function useSyncUser() {
  return useMutation({ mutationFn: (username: string) => syncUser(username) });
}

export function useJob(jobId: number | null) {
  return useQuery({
    queryKey: ["job", jobId],
    queryFn: () => fetchJob(jobId as number),
    enabled: jobId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "done" || status === "failed" ? false : 1500;
    },
  });
}

export function useGames(username: string, timeClass?: string, limit = 50) {
  return useQuery({
    queryKey: ["games", username, timeClass ?? "all", limit],
    queryFn: () => fetchGames(username, { limit, time_class: timeClass }),
    enabled: Boolean(username),
  });
}

export function useGame(gameId: number | null) {
  return useQuery({
    queryKey: ["game", gameId],
    queryFn: () => fetchGame(gameId as number),
    enabled: gameId !== null && Number.isFinite(gameId),
  });
}

export function useEngineEvaluation(fen: string | null) {
  return useQuery({
    queryKey: ["engine-eval", fen],
    queryFn: () => fetchEngineEvaluation(fen as string),
    enabled: Boolean(fen),
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
}

export function useSkills(username: string, scope: string) {
  return useQuery({
    queryKey: ["skills", username, scope],
    queryFn: () => fetchSkills(username, scope),
    enabled: Boolean(username),
  });
}

export function useWeaknesses(username: string, scope: string) {
  return useQuery({
    queryKey: ["weaknesses", username, scope],
    queryFn: () => fetchWeaknesses(username, scope),
    enabled: Boolean(username),
  });
}

export function useMistakes(
  username: string,
  options: {
    scope?: string;
    weakness?: string | null;
    sort?: "worst" | "recent";
    limit?: number;
  } = {},
) {
  const { scope = "all", weakness = null, sort = "worst", limit = 20 } = options;
  return useQuery({
    queryKey: ["mistakes", username, scope, weakness, sort, limit],
    queryFn: () => fetchMistakes(username, { scope, weakness, sort, limit }),
    enabled: Boolean(username),
  });
}

export function useSummary(username: string) {
  return useQuery({
    queryKey: ["summary", username],
    queryFn: () => fetchSummary(username),
    enabled: Boolean(username),
  });
}

export function useScenarioQueue(username: string, limit = 20) {
  return useQuery({
    queryKey: ["scenario-queue", username, limit],
    queryFn: () => fetchScenarioQueue(username, limit),
    enabled: Boolean(username),
  });
}

export function useHint() {
  return useMutation({
    mutationFn: ({ scenarioId, level }: { scenarioId: number; level: 1 | 2 }) =>
      fetchHint(scenarioId, level),
  });
}

export function useAttempt() {
  return useMutation({
    mutationFn: ({
      scenarioId,
      movesUci,
      timeMs,
      reveal,
    }: {
      scenarioId: number;
      movesUci: string[];
      timeMs?: number;
      reveal?: boolean;
    }) => submitAttempt(scenarioId, movesUci, { timeMs, reveal }),
  });
}

export function useGenerateScenarios(username: string) {
  return useMutation({ mutationFn: () => generateScenarios(username) });
}

export function useMoveExplanation(moveId: number | null) {
  return useQuery({
    queryKey: ["move-explanation", moveId],
    queryFn: () => fetchMoveExplanation(moveId as number),
    enabled: moveId !== null,
  });
}

export function usePlayRatings(username: string) {
  return useQuery({
    queryKey: ["play-ratings", username],
    queryFn: () => fetchPlayRatings(username),
    enabled: Boolean(username),
  });
}

export function useOpenings() {
  return useQuery({
    queryKey: ["openings"],
    queryFn: () => fetchOpenings(),
  });
}

export function useStartOpening() {
  return useMutation({
    mutationFn: ({
      openingId,
      playerColor,
      avoidUci,
    }: {
      openingId: string;
      playerColor: OpeningColor;
      avoidUci?: string | null;
    }) => startOpening(openingId, playerColor, avoidUci),
  });
}

export function usePlayOpeningMove() {
  return useMutation({
    mutationFn: ({
      openingId,
      playerColor,
      historyUci,
      moveUci,
      avoidUci,
    }: {
      openingId: string;
      playerColor: OpeningColor;
      historyUci: string[];
      moveUci: string;
      avoidUci?: string | null;
    }) => playOpeningMove(openingId, { playerColor, historyUci, moveUci, avoidUci }),
  });
}

export function useOpeningBookMoves() {
  return useMutation({
    mutationFn: ({
      openingId,
      playerColor,
      historyUci,
    }: {
      openingId: string;
      playerColor: OpeningColor;
      historyUci: string[];
    }) => fetchOpeningBookMoves(openingId, playerColor, historyUci),
  });
}
