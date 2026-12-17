import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Chess } from "chess.js";
import { fetchEngineMove } from "@/api/client";
import { Board } from "@/components/Board";
import { orientationFor, oppositeOrientation, type Orientation } from "@/lib/board";
import { formatSolutionLine, parseMoveInput } from "@/lib/chessMoves";

export type PlayedMove = {
  uci: string;
  san: string;
  player: "you" | "stockfish";
};

type PlayVsStockfishProps = {
  initialFen: string;
  playerColor: Orientation;
  label?: string;
  onExit?: () => void;
  exitLabel?: string;
};

function gameOverMessage(board: Chess, playerColor: Orientation): string | null {
  if (!board.isGameOver()) {
    return null;
  }
  if (board.isCheckmate()) {
    const loser = board.turn() === "w" ? "white" : "black";
    return loser === playerColor ? "Checkmate — Stockfish wins." : "Checkmate — you win!";
  }
  if (board.isStalemate()) {
    return "Draw by stalemate.";
  }
  if (board.isInsufficientMaterial()) {
    return "Draw by insufficient material.";
  }
  if (board.isThreefoldRepetition()) {
    return "Draw by repetition.";
  }
  return "Draw.";
}

export function PlayVsStockfish({
  initialFen,
  playerColor,
  label = "Play vs Stockfish board",
  onExit,
  exitLabel = "Exit",
}: PlayVsStockfishProps) {
  const [fen, setFen] = useState(initialFen);
  const [moves, setMoves] = useState<PlayedMove[]>([]);
  const [thinking, setThinking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [inputError, setInputError] = useState<string | null>(null);
  const [gameOver, setGameOver] = useState<string | null>(() =>
    gameOverMessage(new Chess(initialFen), playerColor),
  );
  const [flipped, setFlipped] = useState(false);
  const [moveInput, setMoveInput] = useState("");
  const requestIdRef = useRef(0);
  const inFlightFenRef = useRef<string | null>(null);
  const positionKeyRef = useRef(`${initialFen}|${playerColor}`);

  const board = useMemo(() => new Chess(fen), [fen]);
  const sideToMove: Orientation = board.turn() === "w" ? "white" : "black";
  const humanTurn = !board.isGameOver() && sideToMove === playerColor;
  const orientation = flipped ? oppositeOrientation(playerColor) : orientationFor(playerColor);
  const lastMove = moves.length ? moves[moves.length - 1] : null;
  const lastMoveHighlight: [string, string] | null = lastMove
    ? [lastMove.uci.slice(0, 2), lastMove.uci.slice(2, 4)]
    : null;
  const line = formatSolutionLine(
    initialFen,
    moves.map((move) => move.uci),
  );

  const requestEngineMove = useCallback(
    async (positionFen: string) => {
      if (inFlightFenRef.current === positionFen) {
        return;
      }
      const ticket = ++requestIdRef.current;
      inFlightFenRef.current = positionFen;
      setThinking(true);
      setError(null);
      try {
        const result = await fetchEngineMove(positionFen);
        if (requestIdRef.current !== ticket) {
          return;
        }
        inFlightFenRef.current = null;
        setFen(result.fen);
        setMoves((current) => [
          ...current,
          { uci: result.uci, san: result.san, player: "stockfish" },
        ]);
        setThinking(false);
        setGameOver(gameOverMessage(new Chess(result.fen), playerColor));
      } catch (caught) {
        if (requestIdRef.current !== ticket) {
          return;
        }
        inFlightFenRef.current = null;
        setThinking(false);
        setError(caught instanceof Error ? caught.message : "Stockfish could not move.");
      }
    },
    [playerColor],
  );

  useEffect(() => {
    const nextKey = `${initialFen}|${playerColor}`;
    if (positionKeyRef.current === nextKey) {
      return;
    }
    positionKeyRef.current = nextKey;
    requestIdRef.current += 1;
    inFlightFenRef.current = null;
    setFen(initialFen);
    setMoves([]);
    setThinking(false);
    setError(null);
    setInputError(null);
    setGameOver(gameOverMessage(new Chess(initialFen), playerColor));
    setFlipped(false);
    setMoveInput("");
  }, [initialFen, playerColor]);

  useEffect(() => {
    if (gameOver || thinking || error) {
      return;
    }
    const current = new Chess(fen);
    if (current.isGameOver()) {
      return;
    }
    const toMove: Orientation = current.turn() === "w" ? "white" : "black";
    if (toMove === playerColor) {
      return;
    }
    void requestEngineMove(fen);
  }, [fen, playerColor, thinking, error, gameOver, requestEngineMove]);

  const restart = () => {
    requestIdRef.current += 1;
    inFlightFenRef.current = null;
    setFen(initialFen);
    setMoves([]);
    setThinking(false);
    setError(null);
    setInputError(null);
    setMoveInput("");
    setFlipped(false);
    setGameOver(gameOverMessage(new Chess(initialFen), playerColor));
  };

  const commitHumanMove = (from: string, to: string, promotion = "q"): boolean => {
    if (!humanTurn || thinking || gameOver) {
      return false;
    }
    const nextBoard = new Chess(fen);
    let move;
    try {
      move = nextBoard.move({ from, to, promotion });
    } catch {
      return false;
    }
    const uci = `${move.from}${move.to}${move.promotion ?? ""}`;
    setFen(nextBoard.fen());
    setMoves((current) => [...current, { uci, san: move.san, player: "you" }]);
    setInputError(null);
    setGameOver(gameOverMessage(nextBoard, playerColor));
    return true;
  };

  const onMoveInput = (event: FormEvent) => {
    event.preventDefault();
    if (!humanTurn || thinking || gameOver) {
      return;
    }
    if (!moveInput.trim()) {
      return;
    }
    const uci = parseMoveInput(fen, moveInput);
    if (!uci) {
      setInputError("That move is not legal in this position.");
      return;
    }
    const played = commitHumanMove(uci.slice(0, 2), uci.slice(2, 4), uci.slice(4, 5) || "q");
    if (!played) {
      setInputError("That move is not legal in this position.");
      return;
    }
    setMoveInput("");
  };

  const status = gameOver
    ? gameOver
    : thinking
      ? "Stockfish is thinking…"
      : humanTurn
        ? "Your move"
        : "Stockfish to move";

  return (
    <section className="space-y-3">
      <Board
        fen={fen}
        orientation={orientation}
        highlight={lastMoveHighlight}
        interactive={humanTurn && !thinking && !gameOver}
        animationDuration={300}
        onMove={(from, to) => commitHumanMove(from, to)}
        onFlip={() => setFlipped((value) => !value)}
        label={label}
      />

      <div className="card">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold">Play against Stockfish</h2>
            <p className="mt-1 text-xs text-ink-muted">
              You play {playerColor}; Stockfish replies automatically.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-secondary text-xs" onClick={restart}>
              Restart position
            </button>
            {onExit ? (
              <button type="button" className="btn-secondary text-xs" onClick={onExit}>
                {exitLabel}
              </button>
            ) : null}
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2">
          <span
            className={`chip ${gameOver ? "border-accent/40 text-accent" : ""}`}
            role="status"
            aria-live="polite"
          >
            {status}
          </span>
          {lastMove ? (
            <span className="chip">
              last: {lastMove.player === "you" ? "You" : "Stockfish"} {lastMove.san}
            </span>
          ) : null}
        </div>

        <form className="mt-3 flex gap-2" onSubmit={onMoveInput}>
          <label htmlFor="play-move-input" className="sr-only">
            Move in UCI or SAN notation
          </label>
          <input
            id="play-move-input"
            value={moveInput}
            onChange={(event) => setMoveInput(event.target.value)}
            placeholder="e2e4 or Nf3"
            className="w-full rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm"
            disabled={!humanTurn || thinking || Boolean(gameOver)}
          />
          <button
            type="submit"
            className="btn-primary"
            disabled={!humanTurn || thinking || Boolean(gameOver)}
          >
            Play
          </button>
        </form>

        {inputError ? (
          <p className="mt-2 text-sm text-danger" role="alert">
            {inputError}
          </p>
        ) : null}

        {error ? (
          <div className="mt-2 flex flex-wrap items-center gap-2 rounded-lg border border-danger/40 bg-danger/10 p-2 text-sm text-danger">
            <span>{error}</span>
            <button
              type="button"
              className="btn-secondary text-xs"
              onClick={() => {
                setError(null);
              }}
            >
              Retry
            </button>
          </div>
        ) : null}

        {line ? (
          <p className="mt-3 font-mono text-sm">{line}</p>
        ) : (
          <p className="mt-3 text-xs text-ink-muted">
            Drag a piece or type a move (UCI like e2e4, or SAN like Nf3) and press Enter.
          </p>
        )}
      </div>
    </section>
  );
}
