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
