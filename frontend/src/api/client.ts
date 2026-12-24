import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type GameSummary = components["schemas"]["GameSummary"];
export type GameDetail = components["schemas"]["GameDetail"];
export type MoveOut = components["schemas"]["MoveOut"];
export type SkillDimensionScore = components["schemas"]["SkillDimensionScore"];
export type WeaknessItem = components["schemas"]["WeaknessItem"];
export type ScenarioPublic = components["schemas"]["ScenarioPublic"];
export type AttemptResult = components["schemas"]["AttemptResult"];
export type CoachExplanation = components["schemas"]["CoachExplanation"];
export type JobOut = components["schemas"]["JobOut"];
export type SyncResponse = components["schemas"]["SyncResponse"];
export type MistakeExample = components["schemas"]["MistakeExample"];
export type MistakesResponse = components["schemas"]["MistakesResponse"];
export type EngineMoveResponse = components["schemas"]["EngineMoveResponse"];
export type OpponentMoveResponse = components["schemas"]["OpponentMoveResponse"];
export type PlayRating = components["schemas"]["PlayRating"];
export type PlayRatingsResponse = components["schemas"]["PlayRatingsResponse"];
export type EngineEvaluationResponse = components["schemas"]["EngineEvaluationResponse"];
export type EngineLineOut = components["schemas"]["EngineLineOut"];
export type PlayedMoveAssessment = components["schemas"]["PlayedMoveAssessment"];
export type OpeningSummary = components["schemas"]["OpeningSummary"];
export type OpeningList = components["schemas"]["OpeningList"];
export type OpeningMove = components["schemas"]["OpeningMove"];
export type OpeningState = components["schemas"]["OpeningState"];
export type OpeningMoveResponse = components["schemas"]["OpeningMoveResponse"];
export type OpeningHintResponse = components["schemas"]["OpeningHintResponse"];
export type OpeningColor = "white" | "black";

export const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

// Resolve fetch lazily: openapi-fetch captures it at client creation, which would
// bypass MSW's patched global fetch in tests.
export const api = createClient<paths>({
  baseUrl: API_URL,
  fetch: (input: Request) => globalThis.fetch(input),
});

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(message: string, status: number, code = "request_failed") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

type Result<T> = {
  data?: T;
  error?: unknown;
  response: Response;
};

function problem(error: unknown): { detail?: string; code?: string } {
  if (typeof error === "object" && error !== null) {
    const value = error as Record<string, unknown>;
    return {
      detail: typeof value.detail === "string" ? value.detail : undefined,
      code: typeof value.code === "string" ? value.code : undefined,
    };
  }
  return {};
}

async function unwrap<T>(pending: Promise<Result<T>>): Promise<T> {
  const result = await pending;
  if (result.response.ok && result.data !== undefined) {
    return result.data;
  }
  const info = problem(result.error);
  console.error("API failure", result.response.url, result.response.status, result.error);
  throw new ApiError(
    info.detail ?? `Request failed (${result.response.status})`,
    result.response.status,
    info.code,
  );
}

export function syncUser(username: string) {
  return unwrap(
    api.POST("/api/users/{username}/sync", {
      params: { path: { username } },
      body: { max_games: 50, months: 3 },
    }),
  );
}

export function fetchJob(jobId: number) {
  return unwrap(api.GET("/api/jobs/{job_id}", { params: { path: { job_id: jobId } } }));
}

export function fetchGames(
  username: string,
  query: { limit?: number; time_class?: string; cursor?: string } = {},
) {
  return unwrap(
    api.GET("/api/users/{username}/games", {
      params: { path: { username }, query },
    }),
  );
}

export function fetchGame(gameId: number) {
  return unwrap(api.GET("/api/games/{game_id}", { params: { path: { game_id: gameId } } }));
}

export function fetchSkills(username: string, scope: string) {
  return unwrap(
    api.GET("/api/users/{username}/skills", {
      params: { path: { username }, query: { scope } },
    }),
  );
}

export function fetchWeaknesses(username: string, scope: string) {
  return unwrap(
    api.GET("/api/users/{username}/weaknesses", {
      params: { path: { username }, query: { scope } },
    }),
  );
}

export function fetchMistakes(
  username: string,
  query: {
    scope?: string;
    weakness?: string | null;
    sort?: "worst" | "recent";
    limit?: number;
  } = {},
) {
  return unwrap(
    api.GET("/api/users/{username}/mistakes", {
      params: { path: { username }, query },
    }),
  );
}

export function fetchSummary(username: string) {
  return unwrap(api.GET("/api/users/{username}/summary", { params: { path: { username } } }));
}

export function fetchScenarioQueue(username: string, limit = 10) {
  return unwrap(
    api.GET("/api/users/{username}/scenarios/queue", {
      params: { path: { username }, query: { limit } },
    }),
  );
}

export function fetchScenario(scenarioId: number) {
  return unwrap(
    api.GET("/api/scenarios/{scenario_id}", { params: { path: { scenario_id: scenarioId } } }),
  );
}

export function fetchHint(scenarioId: number, level: 1 | 2) {
  return unwrap(
    api.GET("/api/scenarios/{scenario_id}/hint", {
      params: { path: { scenario_id: scenarioId }, query: { level } },
    }),
  );
}

export function submitAttempt(
  scenarioId: number,
  movesUci: string[],
  options: { timeMs?: number; reveal?: boolean } = {},
) {
  return unwrap(
    api.POST("/api/scenarios/{scenario_id}/attempts", {
      params: { path: { scenario_id: scenarioId } },
      body: {
        moves_uci: movesUci,
        reveal: options.reveal ?? false,
        time_ms: options.timeMs ?? null,
      },
    }),
  );
}

export function fetchMoveExplanation(moveId: number) {
  return unwrap(
    api.GET("/api/moves/{move_id}/explanation", {
      params: { path: { move_id: moveId } },
    }),
  );
}

export function generateScenarios(username: string, count = 20) {
  return unwrap(
    api.POST("/api/users/{username}/scenarios/generate", {
      params: { path: { username } },
      body: { count, focus_tags: null },
    }),
  );
}

export function fetchEngineMove(fen: string) {
  return unwrap(api.POST("/api/engine/move", { body: { fen } }));
}

export function fetchOpponentMove(fen: string, targetElo: number, seed: string) {
  return unwrap(
    api.POST("/api/engine/opponent-move", {
      body: { fen, target_elo: targetElo, seed },
    }),
  );
}

export function fetchPlayRatings(username: string) {
  return unwrap(
    api.GET("/api/users/{username}/play-ratings", {
      params: { path: { username } },
    }),
  );
}

export function fetchEngineEvaluation(fen: string, move?: string) {
  return unwrap(
    api.POST("/api/engine/evaluate", {
      body: { fen, move: move ?? null },
    }),
  );
}

export function fetchOpenings() {
  return unwrap(api.GET("/api/openings"));
}

export function startOpening(
  openingId: string,
  playerColor: OpeningColor,
  avoidUci?: string | null,
) {
  return unwrap(
    api.POST("/api/openings/{opening_id}/start", {
      params: { path: { opening_id: openingId } },
      body: { player_color: playerColor, avoid_uci: avoidUci ?? null },
    }),
  );
}

export function playOpeningMove(
  openingId: string,
  body: {
    playerColor: OpeningColor;
    historyUci: string[];
    moveUci: string;
    avoidUci?: string | null;
  },
) {
  return unwrap(
    api.POST("/api/openings/{opening_id}/moves", {
      params: { path: { opening_id: openingId } },
      body: {
        player_color: body.playerColor,
        history_uci: body.historyUci,
        move_uci: body.moveUci,
        avoid_uci: body.avoidUci ?? null,
      },
    }),
  );
}

export function fetchOpeningBookMoves(
  openingId: string,
  playerColor: OpeningColor,
  historyUci: string[],
) {
  return unwrap(
    api.POST("/api/openings/{opening_id}/hint", {
      params: { path: { opening_id: openingId } },
      body: { player_color: playerColor, history_uci: historyUci },
    }),
  );
}
