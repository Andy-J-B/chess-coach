import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Chess } from "chess.js";
import {
  fetchEngineEvaluation,
  fetchEngineMove,
  fetchOpponentMove,
  type EngineLineOut,
  type PlayedMoveAssessment,
} from "@/api/client";
import { Board } from "@/components/Board";
import { ClassificationBadge } from "@/components/ClassificationBadge";
import { DrillMoveHistory } from "@/components/DrillMoveHistory";
import { useConfiguredOpponent } from "@/hooks/useConfiguredOpponent";
import { orientationFor, oppositeOrientation, type Orientation } from "@/lib/board";
import { applyUci, parseMoveInput } from "@/lib/chessMoves";
import { newGameSeed } from "@/lib/opponent";

export type PlayedMove = {
  uci: string;
  san: string;
  player: "you" | "stockfish" | "history";
};

type PlayHistory = {
  fens: string[];
  moves: PlayedMove[];
  index: number;
};

type PlayVsStockfishProps = {
  initialFen: string;
  playerColor: Orientation;
  /** Optional earlier moves (ending at initialFen) to show and review. */
  startFen?: string;
  initialMoves?: PlayedMove[];
  label?: string;
  onExit?: () => void;
  exitLabel?: string;
  /** Explicit locked opponent for a new game. */
  opponent?: { targetElo: number; seed: string };
  /** Resolve the saved approximate-strength opponent when no explicit one is given. */
  username?: string;
};

function buildInitialHistory(
  initialFen: string,
  startFen: string | undefined,
  moves: PlayedMove[] | undefined,
): PlayHistory {
  const root = startFen ?? initialFen;
  const fens = [root];
  const valid: PlayedMove[] = [];
  let current = root;
  for (const move of moves ?? []) {
    const next = applyUci(current, move.uci);
    if (!next) {
      break;
    }
    fens.push(next);
    valid.push(move);
    current = next;
  }
  if (current !== initialFen) {
    return { fens: [initialFen], moves: [], index: 0 };
  }
  return { fens, moves: valid, index: valid.length };
}

function appendStep(
  current: PlayHistory,
  expectedFen: string,
  move: PlayedMove,
  nextFen: string,
): PlayHistory {
  if (current.fens[current.fens.length - 1] !== expectedFen) {
    return current;
  }
  const wasLive = current.index === current.fens.length - 1;
  const fens = [...current.fens, nextFen];
  return {
    fens,
    moves: [...current.moves, move],
    index: wasLive ? fens.length - 1 : current.index,
  };
}

function branchStep(
  current: PlayHistory,
  expectedFen: string,
  move: PlayedMove,
  nextFen: string,
): PlayHistory {
  if (current.fens[current.index] !== expectedFen) {
    return current;
  }
  const fens = [...current.fens.slice(0, current.index + 1), nextFen];
  const moves = [...current.moves.slice(0, current.index), move];
  return { fens, moves, index: moves.length };
}

function gameOverMessage(
  board: Chess,
  playerColor: Orientation,
  opponentName: string,
): string | null {
  if (!board.isGameOver()) {
    return null;
  }
  if (board.isCheckmate()) {
    const loser = board.turn() === "w" ? "white" : "black";
    return loser === playerColor ? `Checkmate — ${opponentName} wins.` : "Checkmate — you win!";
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
  startFen,
  initialMoves,
  label = "Play vs Stockfish board",
  onExit,
  exitLabel = "Exit",
  opponent,
  username,
}: PlayVsStockfishProps) {
  const configured = useConfiguredOpponent(opponent ? undefined : username);
  const targetElo = opponent?.targetElo ?? configured.targetElo;
  const opponentName = targetElo === null ? "Stockfish" : "AI";
  const opponentReady = Boolean(opponent) || !username || !configured.loading;
  const seedRef = useRef(opponent?.seed ?? newGameSeed());
  const [history, setHistory] = useState<PlayHistory>(() =>
    buildInitialHistory(initialFen, startFen, initialMoves),
  );
  const [thinking, setThinking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [inputError, setInputError] = useState<string | null>(null);
  const [flipped, setFlipped] = useState(false);
  const [moveInput, setMoveInput] = useState("");
  const [analyses, setAnalyses] = useState<Record<string, EngineLineOut[]>>({});
  const [analysisError, setAnalysisError] = useState<{ fen: string; message: string } | null>(null);
  const [analysisRetry, setAnalysisRetry] = useState(0);
  const [assessment, setAssessment] = useState<PlayedMoveAssessment | null>(null);
  const [assessmentLoading, setAssessmentLoading] = useState(false);
  const [assessmentError, setAssessmentError] = useState<string | null>(null);
  const [revealedBestFen, setRevealedBestFen] = useState<string | null>(null);
  const requestIdRef = useRef(0);
  const inFlightFenRef = useRef<string | null>(null);
  const analysisRequestIdRef = useRef(0);
  const analysisInFlightFenRef = useRef<string | null>(null);
  const assessmentRequestIdRef = useRef(0);

  const positionKey = `${initialFen}|${playerColor}|${startFen ?? ""}|${(initialMoves ?? [])
    .map((move) => `${move.uci}:${move.san}`)
    .join(",")}`;
  const positionKeyRef = useRef(positionKey);

  const resetPlay = useCallback(() => {
    requestIdRef.current += 1;
    inFlightFenRef.current = null;
    analysisRequestIdRef.current += 1;
    analysisInFlightFenRef.current = null;
    assessmentRequestIdRef.current += 1;
    seedRef.current = newGameSeed();
    setHistory(buildInitialHistory(initialFen, startFen, initialMoves));
    setThinking(false);
    setError(null);
    setInputError(null);
    setMoveInput("");
    setFlipped(false);
    setAnalyses({});
    setAnalysisError(null);
    setAnalysisRetry((value) => value + 1);
    setAssessment(null);
    setAssessmentLoading(false);
    setAssessmentError(null);
    setRevealedBestFen(null);
  }, [initialFen, startFen, initialMoves]);

  useEffect(() => {
    if (positionKeyRef.current === positionKey) {
      return;
    }
    positionKeyRef.current = positionKey;
    resetPlay();
  }, [positionKey, resetPlay]);

  const fen = history.fens[history.index] ?? initialFen;
  const liveFen = history.fens[history.fens.length - 1] ?? initialFen;
  const viewingPast = history.index < history.fens.length - 1;
  const board = useMemo(() => new Chess(fen), [fen]);
  const liveBoard = useMemo(() => new Chess(liveFen), [liveFen]);
  const sideToMove: Orientation = board.turn() === "w" ? "white" : "black";
  const orientation = flipped ? oppositeOrientation(playerColor) : orientationFor(playerColor);
  const gameOver = useMemo(
    () => gameOverMessage(liveBoard, playerColor, opponentName),
    [liveBoard, playerColor, opponentName],
  );
  const positionOver = board.isGameOver();
  const humanTurn = !positionOver && sideToMove === playerColor;
  const lastMove = history.index > 0 ? history.moves[history.index - 1] : null;
  const lastMoveHighlight: [string, string] | null = lastMove
    ? [lastMove.uci.slice(0, 2), lastMove.uci.slice(2, 4)]
    : null;
  const lastMoveLabel = lastMove
    ? lastMove.player === "you"
      ? `You ${lastMove.san}`
      : lastMove.player === "stockfish"
        ? `${opponentName} ${lastMove.san}`
        : lastMove.san
    : null;
  const moveSans = useMemo(() => history.moves.map((move) => move.san), [history.moves]);
  const shouldAnalyse = !positionOver && (viewingPast || humanTurn);
  const topLines = analyses[fen] ?? [];
  const currentAnalysisError =
    analysisError && analysisError.fen === fen ? analysisError.message : null;
  const analysisLoading = shouldAnalyse && !analyses[fen] && !currentAnalysisError;
  const showTopPlays = viewingPast || (humanTurn && !gameOver);
  const bestLine = topLines[0];
  const showBestMove = revealedBestFen === fen;
  const arrows: Array<[string, string, string?]> =
    showBestMove && bestLine && /^[a-h][1-8][a-h][1-8]/.test(bestLine.uci)
      ? [[bestLine.uci.slice(0, 2), bestLine.uci.slice(2, 4), "#34d399"]]
      : [];

  const requestEngineMove = useCallback(
    async (positionFen: string) => {
      if (inFlightFenRef.current === positionFen) {
        return;
      }
      const ticket = ++requestIdRef.current;
      inFlightFenRef.current = positionFen;
      setThinking(true);
      setError(null);
      const seeded = seedRef.current;
      try {
        const result =
          targetElo === null
            ? await fetchEngineMove(positionFen)
            : await fetchOpponentMove(positionFen, targetElo, seeded);
        if (requestIdRef.current !== ticket) {
          return;
        }
        inFlightFenRef.current = null;
        setHistory((current) =>
          appendStep(
            current,
            positionFen,
            { uci: result.uci, san: result.san, player: "stockfish" },
            result.fen,
          ),
        );
        setThinking(false);
      } catch (caught) {
        if (requestIdRef.current !== ticket) {
          return;
        }
        inFlightFenRef.current = null;
        setThinking(false);
        setError(caught instanceof Error ? caught.message : `${opponentName} could not move.`);
      }
    },
    [targetElo, opponentName],
  );

  useEffect(() => {
    if (!opponentReady || viewingPast || gameOver || thinking || error) {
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
  }, [fen, viewingPast, gameOver, thinking, error, playerColor, opponentReady, requestEngineMove]);

  useEffect(() => {
    if (!shouldAnalyse || analyses[fen] || analysisInFlightFenRef.current === fen) {
      return;
    }
    const ticket = ++analysisRequestIdRef.current;
    analysisInFlightFenRef.current = fen;
    setAnalysisError((current) => (current?.fen === fen ? null : current));
    void fetchEngineEvaluation(fen)
      .then((result) => {
        if (analysisRequestIdRef.current !== ticket) {
          return;
        }
        analysisInFlightFenRef.current = null;
        setAnalyses((current) => ({ ...current, [fen]: result.lines }));
      })
      .catch((caught: unknown) => {
        if (analysisRequestIdRef.current !== ticket) {
          return;
        }
        analysisInFlightFenRef.current = null;
        setAnalysisError({
          fen,
          message:
            caught instanceof Error ? caught.message : "Could not load Stockfish's top moves.",
        });
      });
  }, [fen, shouldAnalyse, analyses, analysisRetry]);

  const goToIndex = (nextIndex: number) => {
    setHistory((current) => ({
      ...current,
      index: Math.max(0, Math.min(current.fens.length - 1, nextIndex)),
    }));
  };

  const stepBack = () => {
    setHistory((current) => ({ ...current, index: Math.max(0, current.index - 1) }));
  };

  const stepForward = () => {
    setHistory((current) => ({
      ...current,
      index: Math.min(Math.max(0, current.fens.length - 1), current.index + 1),
    }));
  };

  const goLive = () => {
    setHistory((current) => ({
      ...current,
      index: Math.max(0, current.fens.length - 1),
    }));
  };

  const commitHumanMove = (from: string, to: string, promotion = "q"): boolean => {
    if (!humanTurn || thinking) {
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
    if (viewingPast) {
      // Branching away from the reviewed position: cancel any engine reply that
      // was still being calculated for the old live position.
      requestIdRef.current += 1;
      inFlightFenRef.current = null;
      setThinking(false);
    }
    setHistory((current) =>
      branchStep(current, preFen, { uci, san: move.san, player: "you" }, nextBoard.fen()),
    );
    setInputError(null);

    const ticket = ++assessmentRequestIdRef.current;
    setAssessment(null);
    setAssessmentError(null);
    setAssessmentLoading(true);
    void fetchEngineEvaluation(preFen, uci)
      .then((result) => {
        if (assessmentRequestIdRef.current !== ticket) {
          return;
        }
        if (result.lines.length) {
          setAnalyses((current) =>
            current[preFen] ? current : { ...current, [preFen]: result.lines },
          );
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
    if (!humanTurn || thinking) {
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

  const status = positionOver
    ? (gameOver ?? "This position is over.")
    : !opponentReady
      ? "Loading opponent strength…"
      : thinking
        ? `${opponentName} is thinking…`
        : humanTurn
          ? viewingPast
            ? "Play a new move from this position"
            : "Your move"
          : viewingPast
            ? `Reviewing move ${history.index} of ${history.moves.length}`
            : `${opponentName} to move`;

  return (
    <section className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
      <div className="space-y-3">
        <Board
          fen={fen}
          orientation={orientation}
          arrows={arrows}
          highlight={lastMoveHighlight}
          interactive={humanTurn && !thinking}
          animationDuration={300}
          onMove={(from, to) => commitHumanMove(from, to)}
          onFlip={() => setFlipped((value) => !value)}
          label={label}
        />
        <div className="flex flex-wrap items-center justify-center gap-2">
          <button
            type="button"
            className="btn-secondary px-2 py-1 text-xs"
            onClick={stepBack}
            disabled={history.index <= 0}
            aria-label="Previous move"
          >
            ← Back
          </button>
          <span className="chip" aria-live="polite">
            Move {history.index}/{history.moves.length}
          </span>
          <button
            type="button"
            className="btn-secondary px-2 py-1 text-xs"
            onClick={stepForward}
            disabled={!viewingPast}
            aria-label="Next move"
          >
            Forward →
          </button>
          {viewingPast ? (
            <button type="button" className="btn-secondary px-2 py-1 text-xs" onClick={goLive}>
              Live position
            </button>
          ) : null}
        </div>
        <div className="card text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-ink-muted">
              You play {playerColor}; {opponentName} replies automatically.
            </p>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-secondary text-xs" onClick={resetPlay}>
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
            {lastMoveLabel ? <span className="chip">last: {lastMoveLabel}</span> : null}
            <span className="chip" title={configured.basisLabel || undefined}>
              {targetElo === null
                ? "Opponent: full-strength Stockfish"
                : `Opponent: Approx. ${targetElo}`}
            </span>
            <span className="chip">Analysis: full-strength Stockfish</span>
          </div>
        </div>
      </div>

      <aside className="space-y-4">
        <div className="card">
          {showTopPlays ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold">Stockfish&apos;s top plays</h3>
                <button
                  type="button"
                  className="btn-secondary px-2 py-1 text-xs"
                  onClick={() => setRevealedBestFen((current) => (current === fen ? null : fen))}
                  disabled={!bestLine}
                >
                  {showBestMove ? "Hide best move" : "Show best move"}
                </button>
              </div>
              {viewingPast ? (
                <p className="mt-1 text-[11px] text-ink-muted">
                  For the position after move {history.index} of {history.moves.length}.
                </p>
              ) : null}
              {positionOver ? (
                <p className="mt-2 text-xs text-ink-muted">This position is already over.</p>
              ) : analysisLoading ? (
                <p className="mt-2 text-xs text-ink-muted" aria-live="polite">
                  Checking Stockfish&apos;s top plays…
                </p>
              ) : currentAnalysisError ? (
                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-danger">
                  <span>{currentAnalysisError}</span>
                  <button
                    type="button"
                    className="btn-secondary text-xs"
                    onClick={() => {
                      setAnalysisError((current) => (current?.fen === fen ? null : current));
                      setAnalysisRetry((value) => value + 1);
                    }}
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
                        <span className="font-mono">
                          {formatEngineScore(line.score, sideToMove)}
                        </span>
                        {line.rank === 1 ? <span className="chip">Best</span> : null}
                      </span>
                    </li>
                  ))}
                </ol>
              ) : null}
            </>
          ) : null}

          <form className={`${showTopPlays ? "mt-3 " : ""}flex gap-2`} onSubmit={onMoveInput}>
            <label htmlFor="play-move-input" className="sr-only">
              Move in UCI or SAN notation
            </label>
            <input
              id="play-move-input"
              value={moveInput}
              onChange={(event) => setMoveInput(event.target.value)}
              placeholder="e2e4 or Nf3"
              className="w-full rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm"
              disabled={!humanTurn || thinking}
            />
            <button type="submit" className="btn-primary" disabled={!humanTurn || thinking}>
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

          {!viewingPast && assessmentLoading ? (
            <p className="mt-3 text-xs text-ink-muted" aria-live="polite">
              Rating your move with Stockfish…
            </p>
          ) : null}

          {!viewingPast && assessmentError ? (
            <p className="mt-2 rounded-lg border border-danger/40 bg-danger/10 p-2 text-xs text-danger">
              {assessmentError}
            </p>
          ) : null}

          {!viewingPast && assessment ? (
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

          {history.moves.length === 0 ? (
            <p className="mt-3 text-xs text-ink-muted">
              Drag a piece or type a move (UCI like e2e4, or SAN like Nf3) and press Enter.
            </p>
          ) : null}
        </div>

        {history.moves.length > 0 ? (
          <DrillMoveHistory
            startFen={history.fens[0] ?? initialFen}
            sans={moveSans}
            currentIndex={history.index}
            pastMoves={0}
            onSelect={goToIndex}
            description="Click any move to review that position. Stockfish's top plays follow the position you're viewing."
          />
        ) : null}
      </aside>
    </section>
  );
}
