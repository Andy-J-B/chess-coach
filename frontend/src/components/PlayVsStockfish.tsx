import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Chess } from "chess.js";
import {
  fetchEngineEvaluation,
  fetchEngineMove,
  type EngineLineOut,
  type PlayedMoveAssessment,
} from "@/api/client";
import { Board } from "@/components/Board";
import { ClassificationBadge } from "@/components/ClassificationBadge";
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

const CLASSIFICATION_LABELS: Record<string, string> = {
  best: "Best move",
  excellent: "Excellent move",
  good: "Good move",
  inaccuracy: "Inaccuracy",
  mistake: "Mistake",
  blunder: "Blunder",
};

function formatEngineScore(
  score: { cp: number; mate?: number | null },
  color: Orientation,
): string {
  if (score.mate != null) {
    const mate = color === "white" ? score.mate : -score.mate;
    const moves = Math.max(1, Math.ceil(Math.abs(mate) / 2));
    return `${mate >= 0 ? "+" : "-"}M${moves}`;
  }
  const cp = (color === "white" ? score.cp : -score.cp) / 100;
  return `${cp >= 0 ? "+" : ""}${cp.toFixed(2)}`;
}

function assessmentMessage(assessment: PlayedMoveAssessment): string {
  if (assessment.played_best) {
    return "Best move — Stockfish rates this as the top choice in the position.";
  }
  const label = CLASSIFICATION_LABELS[assessment.classification] ?? "Rated move";
  if (assessment.cp_loss > 0) {
    return `${label} — Stockfish preferred ${assessment.best_san} (${(
      assessment.cp_loss / 100
    ).toFixed(2)} pawns better).`;
  }
  return `${label} — Stockfish preferred ${assessment.best_san}.`;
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
  const [analysis, setAnalysis] = useState<{ fen: string; lines: EngineLineOut[] } | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [analysisRetry, setAnalysisRetry] = useState(0);
  const [assessment, setAssessment] = useState<PlayedMoveAssessment | null>(null);
  const [assessmentLoading, setAssessmentLoading] = useState(false);
  const [assessmentError, setAssessmentError] = useState<string | null>(null);
  const requestIdRef = useRef(0);
  const inFlightFenRef = useRef<string | null>(null);
  const analysisRequestIdRef = useRef(0);
  const analysisInFlightFenRef = useRef<string | null>(null);
  const assessmentRequestIdRef = useRef(0);
  const positionKeyRef = useRef(`${initialFen}|${playerColor}`);

  const board = useMemo(() => new Chess(fen), [fen]);
  const sideToMove: Orientation = board.turn() === "w" ? "white" : "black";
  const humanTurn = !board.isGameOver() && sideToMove === playerColor;
  const orientation = flipped ? oppositeOrientation(playerColor) : orientationFor(playerColor);
  const lastMove = moves.length ? moves[moves.length - 1] : null;
  const lastMoveHighlight: [string, string] | null = lastMove
    ? [lastMove.uci.slice(0, 2), lastMove.uci.slice(2, 4)]
    : null;
  const topLines = humanTurn && analysis?.fen === fen ? analysis.lines : [];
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
    analysisRequestIdRef.current += 1;
    analysisInFlightFenRef.current = null;
    assessmentRequestIdRef.current += 1;
    setFen(initialFen);
    setMoves([]);
    setThinking(false);
    setError(null);
    setInputError(null);
    setGameOver(gameOverMessage(new Chess(initialFen), playerColor));
    setFlipped(false);
    setMoveInput("");
    setAnalysis(null);
    setAnalysisLoading(false);
    setAnalysisError(null);
    setAnalysisRetry((value) => value + 1);
    setAssessment(null);
    setAssessmentLoading(false);
    setAssessmentError(null);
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

  useEffect(() => {
    if (gameOver || !humanTurn) {
      return;
    }
    if (analysis?.fen === fen || analysisInFlightFenRef.current === fen) {
      return;
    }
    const ticket = ++analysisRequestIdRef.current;
    analysisInFlightFenRef.current = fen;
    setAnalysisLoading(true);
    setAnalysisError(null);
    void fetchEngineEvaluation(fen)
      .then((result) => {
        if (analysisRequestIdRef.current !== ticket) {
          return;
        }
        analysisInFlightFenRef.current = null;
        setAnalysis({ fen: result.fen, lines: result.lines });
        setAnalysisLoading(false);
      })
      .catch((caught: unknown) => {
        if (analysisRequestIdRef.current !== ticket) {
          return;
        }
        analysisInFlightFenRef.current = null;
        setAnalysisLoading(false);
        setAnalysisError(
          caught instanceof Error ? caught.message : "Could not load Stockfish's top moves.",
        );
      });
  }, [fen, humanTurn, gameOver, analysis, analysisRetry]);

  const restart = () => {
    requestIdRef.current += 1;
    inFlightFenRef.current = null;
    analysisRequestIdRef.current += 1;
    analysisInFlightFenRef.current = null;
    assessmentRequestIdRef.current += 1;
    setFen(initialFen);
    setMoves([]);
    setThinking(false);
    setError(null);
    setInputError(null);
    setMoveInput("");
    setFlipped(false);
    setGameOver(gameOverMessage(new Chess(initialFen), playerColor));
    setAnalysis(null);
    setAnalysisLoading(false);
    setAnalysisError(null);
    setAnalysisRetry((value) => value + 1);
    setAssessment(null);
    setAssessmentLoading(false);
    setAssessmentError(null);
  };

  const commitHumanMove = (from: string, to: string, promotion = "q"): boolean => {
    if (!humanTurn || thinking || gameOver) {
      return false;
    }
    const preFen = fen;
    const nextBoard = new Chess(preFen);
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

    const ticket = ++assessmentRequestIdRef.current;
    setAssessment(null);
    setAssessmentError(null);
    setAssessmentLoading(true);
    void fetchEngineEvaluation(preFen, uci)
      .then((result) => {
        if (assessmentRequestIdRef.current !== ticket) {
          return;
        }
        setAssessment(result.played ?? null);
        setAssessmentLoading(false);
      })
      .catch((caught: unknown) => {
        if (assessmentRequestIdRef.current !== ticket) {
          return;
        }
        setAssessmentLoading(false);
        setAssessmentError(caught instanceof Error ? caught.message : "Could not rate that move.");
      });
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

        {humanTurn ? (
          <div className="mt-3 rounded-lg border border-white/10 bg-surface/40 p-3">
            <h3 className="text-xs font-semibold">Stockfish&apos;s top plays</h3>
            {analysisLoading ? (
              <p className="mt-2 text-xs text-ink-muted" aria-live="polite">
                Checking Stockfish&apos;s top plays…
              </p>
            ) : analysisError ? (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-danger">
                <span>{analysisError}</span>
                <button
                  type="button"
                  className="btn-secondary text-xs"
                  onClick={() => setAnalysisRetry((value) => value + 1)}
                >
                  Retry
                </button>
              </div>
            ) : topLines.length ? (
              <ol className="mt-2 space-y-1 text-sm">
                {topLines.map((line) => (
                  <li key={line.uci} className="flex items-center justify-between gap-2">
                    <span>
                      <span className="mr-2 text-xs text-ink-muted">{line.rank}.</span>
                      <span className="font-medium">{line.san}</span>
                    </span>
                    <span className="flex items-center gap-2 text-xs text-ink-muted">
                      <span className="font-mono">{formatEngineScore(line.score, sideToMove)}</span>
                      {line.rank === 1 ? <span className="chip">Best</span> : null}
                    </span>
                  </li>
                ))}
              </ol>
            ) : null}
          </div>
        ) : null}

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

        {assessmentLoading ? (
          <p className="mt-3 text-xs text-ink-muted" aria-live="polite">
            Rating your move with Stockfish…
          </p>
        ) : null}

        {assessmentError ? (
          <p className="mt-2 rounded-lg border border-danger/40 bg-danger/10 p-2 text-xs text-danger">
            {assessmentError}
          </p>
        ) : null}

        {assessment ? (
          <div
            className={`mt-3 rounded-lg border p-3 ${
              assessment.played_best ? "border-accent/40 bg-accent/5" : "border-white/10"
            }`}
          >
            <div className="flex flex-wrap items-center gap-2">
              <ClassificationBadge classification={assessment.classification} showLabel />
              <span className="text-sm font-semibold">{assessment.san}</span>
            </div>
            <p className="mt-1 text-sm">{assessmentMessage(assessment)}</p>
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
