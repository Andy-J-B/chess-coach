import { Chess } from "chess.js";

export function parseMoveInput(fen: string, raw: string): string | null {
  const input = raw.trim();
  if (!input) {
    return null;
  }
  const board = new Chess(fen);
  const uci = input.toLowerCase();
  try {
    if (/^[a-h][1-8][a-h][1-8][qrbn]?$/.test(uci)) {
      const move = board.move({
        from: uci.slice(0, 2),
        to: uci.slice(2, 4),
        promotion: uci.slice(4, 5) || "q",
      });
      return `${move.from}${move.to}${move.promotion ?? ""}`;
    }
    const move = board.move(input);
    return `${move.from}${move.to}${move.promotion ?? ""}`;
  } catch {
    return null;
  }
}

export function applyUci(fen: string, uci: string): string | null {
  try {
    const board = new Chess(fen);
    board.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci.slice(4, 5) || "q" });
    return board.fen();
  } catch {
    return null;
  }
}

export function lineHistory(fen: string, moves: string[]): { fens: string[]; moves: string[] } {
  const fens = [fen];
  const played: string[] = [];
  let current = fen;
  for (const uci of moves) {
    const next = applyUci(current, uci);
    if (!next) {
      break;
    }
    fens.push(next);
    played.push(uci);
    current = next;
  }
  return { fens, moves: played };
}

export function formatSolutionLine(fen: string, moves: string[]): string {
  const board = new Chess(fen);
  const [, turn = "w", , , , fullmove = "1"] = fen.split(" ");
  let whiteToMove = turn !== "b";
  let moveNumber = Number(fullmove) || 1;
  const parts: string[] = [];
  moves.forEach((uci, index) => {
    let san = uci;
    try {
      const move = board.move({
        from: uci.slice(0, 2),
        to: uci.slice(2, 4),
        promotion: uci.slice(4, 5) || "q",
      });
      san = move.san;
    } catch {
      // Keep the raw UCI token if the stored line is malformed.
    }
    if (whiteToMove) {
      parts.push(`${moveNumber}. ${san}`);
    } else if (index === 0) {
      parts.push(`${moveNumber}... ${san}`);
    } else {
      parts.push(san);
    }
    if (!whiteToMove) {
      moveNumber += 1;
    }
    whiteToMove = !whiteToMove;
  });
  return parts.join(" ");
}

export type HistoryMove = {
  ply: number;
  san: string;
  uci: string;
  fen_before: string;
  fen_after: string;
};

/**
 * Build the move history from the source game up to (but not including) the
 * drill position. Returns an empty history if the stored game does not line up
 * with the scenario FEN, so a bad link never corrupts the board.
 */
export function priorMoveHistory(
  scenarioFen: string,
  sourcePly: number | null | undefined,
  moves: HistoryMove[],
): { fens: string[]; moves: string[]; sans: string[] } {
  const empty = { fens: [scenarioFen], moves: [], sans: [] };
  if (!sourcePly || sourcePly <= 1) {
    return empty;
  }
  const prior = [...moves].filter((move) => move.ply < sourcePly).sort((a, b) => a.ply - b.ply);
  if (prior.length !== sourcePly - 1) {
    return empty;
  }
  if (prior.some((move, index) => move.ply !== index + 1)) {
    return empty;
  }
  if (prior[prior.length - 1].fen_after !== scenarioFen) {
    return empty;
  }
  return {
    fens: [prior[0].fen_before, ...prior.map((move) => move.fen_after)],
    moves: prior.map((move) => move.uci),
    sans: prior.map((move) => move.san),
  };
}

/** Convert a list of UCI moves from a starting FEN into SAN notation. */
export function sanList(startFen: string, moves: string[]): string[] {
  if (!moves.length || startFen.split(" ").length < 4) {
    return [];
  }
  const board = new Chess(startFen);
  const sans: string[] = [];
  for (const uci of moves) {
    try {
      const move = board.move({
        from: uci.slice(0, 2),
        to: uci.slice(2, 4),
        promotion: uci.slice(4, 5) || "q",
      });
      sans.push(move.san);
    } catch {
      sans.push(uci);
    }
  }
  return sans;
}
