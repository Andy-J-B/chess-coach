import { Chess } from "chess.js";
import type {
  CoachExplanation,
  GameDetail,
  GameSummary,
  JobOut,
  MistakeExample,
  MoveOut,
  ScenarioPublic,
  SkillDimensionScore,
  WeaknessItem,
} from "@/api/client";

export type MockScenario = ScenarioPublic & {
  accepted_moves: string[];
  solution_pv_uci: string[];
  hint: Record<string, string>;
};

export const DEMO_USERNAME = "demo";

const PGN =
  "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. d3 Nf6 5. O-O d6 6. Re1 O-O 7. c3 a6 8. Bb3 Be6 9. Nbd2 Qd7 10. Nf1 Rfe8";

function buildMoves(): MoveOut[] {
  const chess = new Chess();
  chess.loadPgn(PGN);
  const history = chess.history({ verbose: true });
  const moves: MoveOut[] = [];
  // Replay so each move carries the exact before/after FEN.
  const board = new Chess();
  history.forEach((played, index) => {
    const ply = index + 1;
    const fenBefore = board.fen();
    const legalBefore = board.moves({ verbose: true });
    const best = legalBefore.find(
      (candidate) => candidate.from !== played.from || candidate.to !== played.to,
    );
    const result = board.move({ from: played.from, to: played.to, promotion: played.promotion });
    const isMistake = ply === 11 || ply === 15;
    const isInaccuracy = ply === 19;
    const evalAfter = 20 + Math.round(35 * Math.sin(ply / 2.2)) + (ply === 11 ? -220 : 0);
    const winBefore = 52 + Math.round(12 * Math.sin(ply / 3));
    const winAfter = isMistake ? winBefore - 24 : isInaccuracy ? winBefore - 7 : winBefore - 1;
    moves.push({
      id: 1000 + ply,
      ply,
      color: result.color === "w" ? "white" : "black",
      san: result.san,
      uci: `${result.from}${result.to}${result.promotion ?? ""}`,
      fen_before: fenBefore,
      fen_after: board.fen(),
      eval: { cp: evalAfter, mate: null },
      win_before: winBefore,
      win_after: Math.max(0, winAfter),
      win_loss: Math.max(0, winBefore - winAfter),
      accuracy: isMistake ? 34.2 : isInaccuracy ? 76.1 : 94.5,
      classification: isMistake
        ? "blunder"
        : isInaccuracy
          ? "inaccuracy"
          : ply % 3 === 0
            ? "excellent"
            : "good",
      phase: ply <= 12 ? "opening" : "middlegame",
      clock_ms_after: 280_000 - ply * 7_000,
      time_spent_ms: 4_000 + (ply % 5) * 1_200,
      is_user_move: result.color === "w",
      best_uci: isMistake && best ? `${best.from}${best.to}` : `${result.from}${result.to}`,
      best_san: isMistake && best ? best.san : result.san,
      tags:
        ply === 11
          ? [
              { tag: "hung_piece", role: "mistake_cause", details: { value: 5 } },
              { tag: "allowed_tactic", role: "mistake_cause", details: {} },
            ]
          : ply === 15
            ? [{ tag: "missed_tactic", role: "missed_opportunity", details: { motif: "fork" } }]
            : [],
    });
  });
  return moves;
}

const moves = buildMoves();

export const mockGameDetail: GameDetail = {
  id: 1,
  url: "https://www.chess.com/game/live/1",
  end_time: "2026-12-01T18:30:00Z",
  time_class: "blitz",
  time_control: "300+3",
  user_color: "white",
  opponent: "RookRaider",
  user_rating: 1487,
  opponent_rating: 1512,
  result: "loss",
  accuracy_user: 68.4,
  accuracy_opponent: 79.2,
  acpl_user: 46.8,
  acpl_opponent: 32.1,
  blunders_user: 2,
  mistakes_user: 1,
  inaccuracies_user: 3,
  opening_name: "Italian Game: Giuoco Piano",
  pgn: PGN,
  analysis_depth: 16,
  moves,
};

export const mockMistakes: MistakeExample[] = [
  {
    move_id: moves[10].id,
    game_id: 1,
    ply: moves[10].ply,
    san: moves[10].san,
    best_san: moves[10].best_san,
    classification: moves[10].classification,
    win_loss: moves[10].win_loss,
    phase: moves[10].phase,
    tags: ["hung_piece", "allowed_tactic"],
    weakness_key: "tag:hung_piece",
    opening_name: mockGameDetail.opening_name,
    time_class: mockGameDetail.time_class,
    end_time: mockGameDetail.end_time,
    opponent: mockGameDetail.opponent,
    result: mockGameDetail.result,
    game_url: mockGameDetail.url,
    scenario_id: 2,
  },
  {
    move_id: moves[14].id,
    game_id: 1,
    ply: moves[14].ply,
    san: moves[14].san,
    best_san: moves[14].best_san,
    classification: moves[14].classification,
    win_loss: moves[14].win_loss,
    phase: moves[14].phase,
    tags: ["missed_tactic"],
    weakness_key: "tag:missed_fork",
    opening_name: mockGameDetail.opening_name,
    time_class: mockGameDetail.time_class,
    end_time: mockGameDetail.end_time,
    opponent: mockGameDetail.opponent,
    result: mockGameDetail.result,
    game_url: mockGameDetail.url,
    scenario_id: 1,
  },
  {
    move_id: moves[18].id,
    game_id: 1,
    ply: moves[18].ply,
    san: moves[18].san,
    best_san: moves[18].best_san,
    classification: moves[18].classification,
    win_loss: moves[18].win_loss,
    phase: moves[18].phase,
    tags: [],
    weakness_key: null,
    opening_name: mockGameDetail.opening_name,
    time_class: mockGameDetail.time_class,
    end_time: mockGameDetail.end_time,
    opponent: mockGameDetail.opponent,
    result: mockGameDetail.result,
    game_url: mockGameDetail.url,
    scenario_id: null,
  },
];

export const mockGames: GameSummary[] = [
  {
    id: 1,
    url: "https://www.chess.com/game/live/1",
    end_time: "2026-12-01T18:30:00Z",
    time_class: "blitz",
    time_control: "300+3",
    user_color: "white",
    opponent: "RookRaider",
    user_rating: 1487,
    opponent_rating: 1512,
    result: "loss",
    accuracy_user: 68.4,
    accuracy_opponent: 79.2,
    acpl_user: 46.8,
    acpl_opponent: 32.1,
    blunders_user: 2,
    mistakes_user: 1,
    inaccuracies_user: 3,
    analysis_depth: 16,
    opening_name: "Italian Game: Giuoco Piano",
  },
  {
    id: 2,
    url: "https://www.chess.com/game/live/2",
    end_time: "2026-11-30T20:05:00Z",
    time_class: "blitz",
    time_control: "180+2",
    user_color: "black",
    opponent: "PawnStorm9",
    user_rating: 1490,
    opponent_rating: 1462,
    result: "win",
    accuracy_user: 82.1,
    accuracy_opponent: 74.3,
    acpl_user: 28.4,
    acpl_opponent: 41.2,
    blunders_user: 0,
    mistakes_user: 1,
    inaccuracies_user: 2,
    analysis_depth: 16,
    opening_name: "Sicilian Defense: Open",
  },
  {
    id: 3,
    url: "https://www.chess.com/game/live/3",
    end_time: "2026-11-29T17:10:00Z",
    time_class: "rapid",
    time_control: "600+5",
    user_color: "white",
    opponent: "QuietQueen",
    user_rating: 1495,
    opponent_rating: 1533,
    result: "draw",
    accuracy_user: 74.6,
    accuracy_opponent: 73.9,
    acpl_user: 38.2,
    acpl_opponent: 39.5,
    blunders_user: 1,
    mistakes_user: 2,
    inaccuracies_user: 1,
    analysis_depth: 16,
    opening_name: "Queen's Gambit Declined",
  },
  {
    id: 4,
    url: "https://www.chess.com/game/live/4",
    end_time: "2026-11-28T19:42:00Z",
    time_class: "blitz",
    time_control: "300+0",
    user_color: "black",
    opponent: "KnightForker",
    user_rating: 1481,
    opponent_rating: 1501,
    result: "loss",
    accuracy_user: 63.2,
    accuracy_opponent: 81.7,
    acpl_user: 54.3,
    acpl_opponent: 29.8,
    blunders_user: 3,
    mistakes_user: 1,
    inaccuracies_user: 2,
    analysis_depth: 16,
    opening_name: "Caro-Kann Defense",
  },
  {
    id: 5,
    url: "https://www.chess.com/game/live/5",
    end_time: "2026-11-27T21:15:00Z",
    time_class: "blitz",
    time_control: "180+2",
    user_color: "white",
    opponent: "EndgameEd",
    user_rating: 1502,
    opponent_rating: 1498,
    result: "win",
    accuracy_user: 88.7,
    accuracy_opponent: 71.4,
    acpl_user: 19.6,
    acpl_opponent: 45.1,
    blunders_user: 0,
    mistakes_user: 0,
    inaccuracies_user: 1,
    analysis_depth: 16,
    opening_name: "London System",
  },
  {
    id: 6,
    url: "https://www.chess.com/game/live/6",
    end_time: "2026-11-26T16:55:00Z",
    time_class: "bullet",
    time_control: "60+0",
    user_color: "black",
    opponent: "Speedster",
    user_rating: 1470,
    opponent_rating: 1519,
    result: "loss",
    accuracy_user: 57.9,
    accuracy_opponent: 84.2,
    acpl_user: 66.1,
    acpl_opponent: 27.4,
    blunders_user: 4,
    mistakes_user: 2,
    inaccuracies_user: 3,
    analysis_depth: 16,
    opening_name: "Scandinavian Defense",
  },
  {
    id: 7,
    url: "https://www.chess.com/game/live/7",
    end_time: "2026-11-25T18:20:00Z",
    time_class: "rapid",
    time_control: "900+10",
    user_color: "white",
    opponent: "SlowHand",
    user_rating: 1508,
    opponent_rating: 1489,
    result: "win",
    accuracy_user: 91.2,
    accuracy_opponent: 79.8,
    acpl_user: 16.4,
    acpl_opponent: 36.7,
    blunders_user: 0,
    mistakes_user: 1,
    inaccuracies_user: 0,
    analysis_depth: 16,
    opening_name: "Ruy Lopez: Morphy Defense",
  },
  {
    id: 8,
    url: "https://www.chess.com/game/live/8",
    end_time: "2026-11-24T19:00:00Z",
    time_class: "blitz",
    time_control: "300+3",
    user_color: "black",
    opponent: "TrapMaster",
    user_rating: 1496,
    opponent_rating: 1522,
    result: "loss",
    accuracy_user: 66.5,
    accuracy_opponent: 80.5,
    acpl_user: 49.2,
    acpl_opponent: 31.6,
    blunders_user: 2,
    mistakes_user: 2,
    inaccuracies_user: 2,
    analysis_depth: 16,
    opening_name: "Pirc Defense",
  },
  {
    id: 9,
    url: "https://www.chess.com/game/live/9",
    end_time: "2026-11-23T14:30:00Z",
    time_class: "rapid",
    time_control: "600+5",
    user_color: "white",
    opponent: "CalmCarlsen",
    user_rating: 1510,
    opponent_rating: 1504,
    result: "draw",
    accuracy_user: 79.8,
    accuracy_opponent: 77.1,
    acpl_user: 31.3,
    acpl_opponent: 36.0,
    blunders_user: 1,
    mistakes_user: 1,
    inaccuracies_user: 1,
    analysis_depth: 16,
    opening_name: "Italian Game",
  },
  {
    id: 10,
    url: "https://www.chess.com/game/live/10",
    end_time: "2026-11-22T11:05:00Z",
    time_class: "bullet",
    time_control: "60+1",
    user_color: "black",
    opponent: "BlitzBella",
    user_rating: 1465,
    opponent_rating: 1471,
    result: "win",
    accuracy_user: 80.3,
    accuracy_opponent: 72.6,
    acpl_user: 30.8,
    acpl_opponent: 42.3,
    blunders_user: 1,
    mistakes_user: 0,
    inaccuracies_user: 1,
    analysis_depth: 16,
    opening_name: "French Defense",
  },
];

export const mockSkills: SkillDimensionScore[] = [
  {
    key: "tactics",
    score: 42,
    baseline_score: 55,
    delta_vs_baseline: -13,
    trend: 2.4,
    sample_size: 184,
    confidence: "medium",
    components: { blunder_rate: 3.2, missed_motif_rate: 5.8, avg_win_loss: 18.4 },
    baseline_source: "opponents rated 1387-1587",
    baseline_estimated: false,
  },
  {
    key: "opening",
    score: 61,
    baseline_score: 60,
    delta_vs_baseline: 1,
    trend: -0.8,
    sample_size: 10,
    confidence: "low",
    components: { theory_games: 6, avg_ply20_eval: -18 },
    baseline_source: "approximate rating-band table",
    baseline_estimated: true,
  },
  {
    key: "endgame",
    score: 48,
    baseline_score: 54,
    delta_vs_baseline: -6,
    trend: 1.1,
    sample_size: 7,
    confidence: "low",
    components: { conversion_rate: 0.55, hold_rate: 0.5 },
    baseline_source: "approximate rating-band table",
    baseline_estimated: true,
  },
  {
    key: "time_management",
    score: 66,
    baseline_score: 62,
    delta_vs_baseline: 4,
    trend: 3.2,
    sample_size: 10,
    confidence: "medium",
    components: { time_trouble_games: 3, blunders_in_trouble: 2 },
    baseline_source: "opponents rated 1387-1587",
    baseline_estimated: false,
  },
  {
    key: "overall_accuracy",
    score: 73.4,
    baseline_score: 70,
    delta_vs_baseline: 3.4,
    trend: 0.9,
    sample_size: 184,
    confidence: "high",
    components: { accuracy: 73.4, acpl: 42.6 },
    baseline_source: "opponents rated 1387-1587",
    baseline_estimated: false,
  },
];

export const mockWeaknesses: WeaknessItem[] = [
  {
    key: "tag:missed_fork",
    category: "tactic",
    label: "Missed knight forks (8 per 100 moves)",
    occurrences: 6,
    sample_size: 74,
    rate: 0.081,
    avg_win_loss: 18.2,
    severity: 1.47,
    example_move_ids: [1011, 1015, 1005],
    low_confidence: false,
  },
  {
    key: "tag:hung_piece",
    category: "tactic",
    label: "Left pieces hanging (5 per 100 moves)",
    occurrences: 4,
    sample_size: 74,
    rate: 0.054,
    avg_win_loss: 21.7,
    severity: 1.17,
    example_move_ids: [1011, 1019],
    low_confidence: false,
  },
  {
    key: "time:trouble",
    category: "time",
    label: "Enters time trouble in 3/10 games",
    occurrences: 3,
    sample_size: 10,
    rate: 0.3,
    avg_win_loss: 12.4,
    severity: 3.72,
    example_move_ids: [1019],
    low_confidence: false,
  },
  {
    key: "conversion:lost_won",
    category: "conversion",
    label: "Lost won positions in 2/10 games",
    occurrences: 2,
    sample_size: 10,
    rate: 0.2,
    avg_win_loss: 28.1,
    severity: 5.62,
    example_move_ids: [1015],
    low_confidence: true,
  },
  {
    key: "opening:B12:black",
    category: "opening",
    label: "Caro-Kann as black: 2/3 games leave theory",
    occurrences: 2,
    sample_size: 3,
    rate: 0.67,
    avg_win_loss: 7.5,
    severity: 5.0,
    example_move_ids: [1009],
    low_confidence: true,
  },
  {
    key: "endgame:rook",
    category: "endgame",
    label: "Rook endings: 2/4 failed",
    occurrences: 2,
    sample_size: 4,
    rate: 0.5,
    avg_win_loss: 11.3,
    severity: 5.65,
    example_move_ids: [1021],
    low_confidence: true,
  },
];

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

function scenario(
  id: number,
  scenarioType: MockScenario["scenario_type"],
  goal: MockScenario["goal"],
  theme: string[],
  accepted: string[],
  solution: string[],
  difficulty: number,
): MockScenario {
  return {
    id,
    fen: START,
    side_to_move: "white",
    user_color: "white",
    scenario_type: scenarioType,
    goal,
    theme_tags: theme,
    difficulty,
    hint_levels: 2,
    source_game_id: 1,
    source_ply: 11,
    accepted_moves: accepted,
    solution_pv_uci: solution,
    hint: {
      level1: "Look for a forcing move that improves your position.",
      level2: `Consider the ${theme[0]?.replaceAll("_", " ") ?? "tactical"} motif and calculate checks first.`,
    },
  };
}

const openingScenario = scenario(
  4,
  "opening_repair",
  "find_best_move",
  ["opening_deviation", "B12"],
  ["c2c4"],
  ["c2c4", "d7d5"],
  2,
);
// Keep this scenario's FEN/ply consistent with the mock source game so drills
// can show the opening moves that led to the position.
openingScenario.fen = mockGameDetail.moves[4].fen_before;
openingScenario.source_ply = 5;

export const mockScenarios: MockScenario[] = [
  scenario(1, "missed_tactic", "win_material", ["fork"], ["e2e4"], ["e2e4", "e7e5", "g1f3"], 2),
  scenario(2, "blunder_fix", "find_best_move", ["hanging_piece"], ["d2d4"], ["d2d4", "d7d5"], 3),
  scenario(3, "recurring_motif", "find_best_move", ["pin"], ["g1f3"], ["g1f3", "d7d5"], 2),
  openingScenario,
  scenario(
    5,
    "endgame_drill",
    "convert_advantage",
    ["failed_conversion", "rook"],
    ["e2e4"],
    ["e2e4", "e7e5"],
    4,
  ),
  scenario(6, "missed_tactic", "force_mate", ["back_rank"], ["d2d4"], ["d2d4", "g8f6"], 4),
  scenario(7, "recurring_motif", "find_best_move", ["skewer"], ["g1f3"], ["g1f3", "g8f6"], 3),
  scenario(
    8,
    "endgame_drill",
    "hold_position",
    ["failed_to_hold", "rook"],
    ["e2e4"],
    ["e2e4", "c7c5"],
    5,
  ),
];

export function publicScenario(item: MockScenario): ScenarioPublic {
  return {
    id: item.id,
    fen: item.fen,
    side_to_move: item.side_to_move,
    user_color: item.user_color,
    scenario_type: item.scenario_type,
    goal: item.goal,
    theme_tags: item.theme_tags,
    difficulty: item.difficulty,
    hint_levels: item.hint_levels,
    source_game_id: item.source_game_id,
    source_ply: item.source_ply,
  };
}

export const mockSummary: CoachExplanation = {
  headline: "Your biggest leak is missed knight forks",
  what_happened:
    "You missed forks in 6 of 74 tactical opportunities. Most of them appeared when a knight could attack two loose pieces at once.",
  what_was_better:
    "Before every quiet move, scan for checks, captures and knight jumps that attack two targets. Your hanging-piece rate is the next priority.",
  lesson: "Slow down when the position contains forcing moves and loose pieces.",
  drill_tag: "fork",
  used_fallback: true,
  validated: true,
  cached: false,
};

export function explanationFor(move: MoveOut): CoachExplanation {
  return {
    headline: `${move.san} was a ${move.classification ?? "weak"} move`,
    what_happened: `You played ${move.san}. Your winning chances dropped from ${Math.round(
      move.win_before ?? 50,
    )}% to ${Math.round(move.win_after ?? 40)}%.`,
    what_was_better: move.best_san
      ? `The engine preferred ${move.best_san}. Compare the first difference in the line.`
      : "Review the engine's preferred continuation.",
    lesson:
      move.tags?.[0]?.tag === "hung_piece"
        ? "Loose pieces drop off: keep every piece defended."
        : "Scan checks, captures and threats before committing to a move.",
    drill_tag: move.tags?.[0]?.tag ?? null,
    used_fallback: true,
    validated: true,
    cached: false,
  };
}

export const mockJob: JobOut = {
  id: 9001,
  status: "queued",
  stage: "queued",
  progress: 0,
  error: null,
  finished_at: null,
};

export const JOB_STAGES = ["ingest", "analysis", "tagging", "scoring", "scenarios"] as const;

let jobStep = 0;

export function nextJobState(): JobOut {
  const steps: Array<Partial<JobOut> & { progress: number; stage: string }> = [
    { progress: 0.08, stage: "ingest" },
    { progress: 0.28, stage: "analysis" },
    { progress: 0.55, stage: "analysis" },
    { progress: 0.72, stage: "tagging" },
    { progress: 0.84, stage: "scoring" },
    { progress: 0.94, stage: "scenarios" },
    { progress: 1, stage: "done" },
  ];
  const step = steps[Math.min(jobStep, steps.length - 1)];
  jobStep += 1;
  const done = step.progress === 1;
  return {
    ...mockJob,
    status: done ? "done" : "running",
    stage: step.stage,
    progress: step.progress,
    error: null,
    finished_at: done ? new Date().toISOString() : null,
  };
}

export function resetMockState() {
  jobStep = 0;
}
