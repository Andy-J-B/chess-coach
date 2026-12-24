import { Chess } from "chess.js";
import { http, HttpResponse } from "msw";
import type { components } from "@/api/schema";
import {
  DEMO_USERNAME,
  explanationFor,
  mockGameDetail,
  mockGames,
  mockMistakes,
  mockScenarios,
  mockSkills,
  mockSummary,
  mockWeaknesses,
  nextJobState,
  publicScenario,
  resetMockState,
} from "./data";
import {
  MockOpeningError,
  mockListOpenings,
  mockOpeningHint,
  mockPlayOpeningMove,
  mockStartOpening,
} from "./openings";

const problem = (status: number, code: string, detail: string) =>
  HttpResponse.json(
    { type: `about:blank#${code}`, title: detail, status, detail, code },
    { status },
  );

export const handlers = [
  http.get("*/api/health", () => HttpResponse.json({ status: "ok", db: true, stockfish: true })),

  http.get("*/api/users/:username/play-ratings", () =>
    HttpResponse.json({
      latest_rated: {
        game_id: 101,
        rating: 1350,
        time_class: "blitz",
        end_time: "2026-12-01T19:00:00Z",
      },
      by_time_class: [
        {
          game_id: 102,
          rating: 1310,
          time_class: "rapid",
          end_time: "2026-11-28T19:00:00Z",
        },
        {
          game_id: 101,
          rating: 1350,
          time_class: "blitz",
          end_time: "2026-12-01T19:00:00Z",
        },
      ],
    }),
  ),

  http.get("*/api/openings", () => HttpResponse.json(mockListOpenings())),

  http.post("*/api/openings/:openingId/start", async ({ params, request }) => {
    const body = (await request.json()) as components["schemas"]["OpeningStartRequest"];
    try {
      return HttpResponse.json(mockStartOpening(String(params.openingId), body));
    } catch (error) {
      if (error instanceof MockOpeningError) {
        return problem(error.status, error.code, error.message);
      }
      throw error;
    }
  }),

  http.post("*/api/openings/:openingId/moves", async ({ params, request }) => {
    const body = (await request.json()) as components["schemas"]["OpeningMoveRequest"];
    try {
      return HttpResponse.json(mockPlayOpeningMove(String(params.openingId), body));
    } catch (error) {
      if (error instanceof MockOpeningError) {
        return problem(error.status, error.code, error.message);
      }
      throw error;
    }
  }),

  http.post("*/api/openings/:openingId/hint", async ({ params, request }) => {
    const body = (await request.json()) as components["schemas"]["OpeningHintRequest"];
    try {
      return HttpResponse.json(mockOpeningHint(String(params.openingId), body));
    } catch (error) {
      if (error instanceof MockOpeningError) {
        return problem(error.status, error.code, error.message);
      }
      throw error;
    }
  }),

  http.post("*/api/users/:username/sync", ({ params }) => {
    if (String(params.username).toLowerCase() === "unknown") {
      return problem(404, "user_not_found", "Chess.com user not found");
    }
    resetMockState();
    return HttpResponse.json({ job_id: 9001 }, { status: 202 });
  }),

  http.get("*/api/jobs/:jobId", () => HttpResponse.json(nextJobState())),

  http.get("*/api/users/:username/games", ({ request }) => {
    const url = new URL(request.url);
    const timeClass = url.searchParams.get("time_class");
    const result = url.searchParams.get("result");
    const items = mockGames.filter(
      (game) =>
        (!timeClass || game.time_class === timeClass) && (!result || game.result === result),
    );
    return HttpResponse.json({ items, next_cursor: null });
  }),

  http.get("*/api/games/:gameId", ({ params }) => {
    const id = Number(params.gameId);
    const summary = mockGames.find((game) => game.id === id) ?? mockGames[0];
    return HttpResponse.json({
      ...mockGameDetail,
      ...summary,
      id,
      pgn: mockGameDetail.pgn,
      analysis_depth: 16,
      moves: mockGameDetail.moves,
    });
  }),

  http.get("*/api/users/:username/skills", ({ request }) => {
    const scope = new URL(request.url).searchParams.get("scope") ?? "all";
    const factor = scope === "all" ? 1 : scope === "rapid" ? 1.04 : 0.97;
    return HttpResponse.json({
      scope,
      computed_at: "2026-12-01T19:00:00Z",
      window_games: 10,
      dimensions: mockSkills.map((dimension) => ({
        ...dimension,
        score: Math.round(dimension.score * factor),
        baseline_score:
          dimension.baseline_score === null || dimension.baseline_score === undefined
            ? null
            : Math.round(dimension.baseline_score * factor),
      })),
    });
  }),

  http.get("*/api/users/:username/weaknesses", ({ request }) => {
    const scope = new URL(request.url).searchParams.get("scope") ?? "all";
    return HttpResponse.json({ scope, items: mockWeaknesses });
  }),

  http.get("*/api/users/:username/mistakes", ({ request }) => {
    const url = new URL(request.url);
    const scope = url.searchParams.get("scope") ?? "all";
    const weakness = url.searchParams.get("weakness");
    const sort = url.searchParams.get("sort") === "recent" ? "recent" : "worst";
    const limit = Number(url.searchParams.get("limit") ?? 20);
    const items = mockMistakes
      .filter(
        (item) =>
          (scope === "all" || item.time_class === scope) &&
          (!weakness || item.weakness_key === weakness),
      )
      .sort((a, b) =>
        sort === "recent"
          ? String(b.end_time ?? "").localeCompare(String(a.end_time ?? ""))
          : (b.win_loss ?? 0) - (a.win_loss ?? 0),
      );
    return HttpResponse.json({
      scope,
      sort,
      total: items.length,
      items: items.slice(0, limit),
    });
  }),

  http.get("*/api/users/:username/summary", () => HttpResponse.json({ summary: mockSummary })),

  http.get("*/api/users/:username/scenarios/queue", ({ request }) => {
    const limit = Number(new URL(request.url).searchParams.get("limit") ?? 10);
    return HttpResponse.json(mockScenarios.slice(0, limit).map(publicScenario));
  }),

  http.get("*/api/scenarios/:scenarioId", ({ params }) => {
    const scenario = mockScenarios.find((item) => item.id === Number(params.scenarioId));
    return scenario
      ? HttpResponse.json(publicScenario(scenario))
      : problem(404, "not_found", "Scenario not found");
  }),

  http.get("*/api/scenarios/:scenarioId/hint", ({ params, request }) => {
    const scenario = mockScenarios.find((item) => item.id === Number(params.scenarioId));
    if (!scenario) {
      return problem(404, "not_found", "Scenario not found");
    }
    const level = new URL(request.url).searchParams.get("level") === "2" ? "level2" : "level1";
    return HttpResponse.json({ hint: scenario.hint[level] });
  }),

  http.post("*/api/scenarios/:scenarioId/attempts", async ({ params, request }) => {
    const scenario = mockScenarios.find((item) => item.id === Number(params.scenarioId));
    if (!scenario) {
      return problem(404, "not_found", "Scenario not found");
    }
    const body = (await request.json()) as components["schemas"]["AttemptRequest"];
    const moves = body.moves_uci ?? [];
    if (moves.length === 0 && !body.reveal) {
      return problem(422, "validation_failed", "moves_uci must contain at least one move");
    }
    if (body.reveal) {
      return HttpResponse.json({
        correct: false,
        accepted: false,
        feedback: "Solution revealed. Replay it once slowly.",
        done: true,
        solution_pv: scenario.solution_pv_uci,
        next_opponent_move: null,
        box: 1,
        due_at: new Date().toISOString(),
      });
    }

    const correct = moves.every((move, index) => move === scenario.solution_pv_uci[index * 2]);
    if (!correct) {
      return HttpResponse.json({
        correct: false,
        accepted: true,
        feedback: "Not best: this move gives up the advantage. Try again.",
        done: false,
        solution_pv: null,
        next_opponent_move: null,
        box: 1,
        due_at: new Date().toISOString(),
      });
    }

    const done = moves.length * 2 >= scenario.solution_pv_uci.length;
    return HttpResponse.json({
      correct: true,
      accepted: true,
      feedback: done
        ? "Solved: that is the engine's main line."
        : "Correct: that is one of the engine's top moves.",
      done,
      solution_pv: done ? scenario.solution_pv_uci : null,
      next_opponent_move: done ? null : scenario.solution_pv_uci[moves.length * 2 - 1],
      box: Math.min(5, moves.length + 1),
      due_at: new Date().toISOString(),
    });
  }),

  http.post("*/api/engine/opponent-move", async ({ request }) => {
    const body = (await request.json()) as components["schemas"]["OpponentMoveRequest"];
    let board: Chess;
    try {
      board = new Chess(body.fen);
    } catch {
      return problem(422, "validation_failed", "Invalid FEN");
    }
    if (board.isGameOver()) {
      return problem(422, "validation_failed", "Position is already over");
    }
    const legal = board.moves({ verbose: true });
    if (!legal.length) {
      return problem(422, "validation_failed", "Position is already over");
    }
    const chosen = legal[0];
    const played = board.move({
      from: chosen.from,
      to: chosen.to,
      promotion: chosen.promotion ?? "q",
    });
    return HttpResponse.json({
      uci: `${played.from}${played.to}${played.promotion ?? ""}`,
      san: played.san,
      fen: board.fen(),
      target_elo: body.target_elo,
      policy_version: "elo-softmax-v1",
    });
  }),

  http.post("*/api/engine/move", async ({ request }) => {
    const body = (await request.json()) as components["schemas"]["EngineMoveRequest"];
    let board: Chess;
    try {
      board = new Chess(body.fen);
    } catch {
      return problem(422, "validation_failed", "Invalid FEN");
    }
    if (board.isGameOver()) {
      return problem(422, "validation_failed", "Position is already over");
    }
    const legal = board.moves({ verbose: true });
    if (!legal.length) {
      return problem(422, "validation_failed", "Position is already over");
    }
    const chosen = legal[0];
    const played = board.move({
      from: chosen.from,
      to: chosen.to,
      promotion: chosen.promotion ?? "q",
    });
    return HttpResponse.json({
      uci: `${played.from}${played.to}${played.promotion ?? ""}`,
      san: played.san,
      fen: board.fen(),
      score: { cp: 0, mate: null },
      depth: 16,
    });
  }),

  http.post("*/api/engine/evaluate", async ({ request }) => {
    const body = (await request.json()) as components["schemas"]["EngineEvaluationRequest"];
    let board: Chess;
    try {
      board = new Chess(body.fen);
    } catch {
      return problem(422, "validation_failed", "Invalid FEN");
    }
    if (board.isGameOver()) {
      return problem(422, "validation_failed", "Position is already over");
    }
    const legal = board.moves({ verbose: true });
    if (!legal.length) {
      return problem(422, "validation_failed", "Position is already over");
    }
    const whiteSign = board.turn() === "w" ? 1 : -1;
    const lines: components["schemas"]["EngineLineOut"][] = legal
      .slice(0, 3)
      .map((move, index) => ({
        rank: index + 1,
        uci: `${move.from}${move.to}${move.promotion ?? ""}`,
        san: move.san,
        score: { cp: whiteSign * (20 - index * 10), mate: null },
      }));

    let played: components["schemas"]["PlayedMoveAssessment"] | null = null;
    if (body.move) {
      const candidate = new Chess(body.fen);
      const raw = body.move.trim();
      let applied: ReturnType<Chess["move"]>;
      try {
        if (/^[a-h][1-8][a-h][1-8][qrbn]?$/i.test(raw)) {
          applied = candidate.move({
            from: raw.slice(0, 2).toLowerCase(),
            to: raw.slice(2, 4).toLowerCase(),
            promotion: raw.slice(4, 5).toLowerCase() || "q",
          });
        } else {
          applied = candidate.move(raw);
        }
      } catch {
        return problem(422, "validation_failed", "Move is not legal in this position");
      }
      const uci = `${applied.from}${applied.to}${applied.promotion ?? ""}`;
      const best = lines[0];
      const matchIndex = lines.findIndex((line) => line.uci === uci);
      const classification: components["schemas"]["PlayedMoveAssessment"]["classification"] =
        matchIndex === 0 ? "best" : matchIndex > 0 ? "good" : "inaccuracy";
      played = {
        uci,
        san: applied.san,
        classification,
        played_best: matchIndex === 0,
        cp_loss: matchIndex === 0 ? 0 : matchIndex > 0 ? matchIndex * 10 : 25,
        win_loss: matchIndex === 0 ? 0 : matchIndex > 0 ? matchIndex * 1.5 : 3.5,
        best_uci: best.uci,
        best_san: best.san,
      };
    }

    return HttpResponse.json({
      fen: board.fen(),
      side_to_move: board.turn() === "w" ? "white" : "black",
      depth: 16,
      lines,
      played,
    });
  }),

  http.get("*/api/moves/:moveId/explanation", ({ params }) => {
    const move =
      mockGameDetail.moves.find((item) => item.id === Number(params.moveId)) ??
      mockGameDetail.moves[10];
    return HttpResponse.json(explanationFor(move));
  }),

  http.get("*/api/users/:username", ({ params }) =>
    String(params.username).toLowerCase() === DEMO_USERNAME
      ? HttpResponse.json({ username: DEMO_USERNAME })
      : problem(404, "user_not_synced", "User has not been synced yet"),
  ),
];
