import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Chess } from "chess.js";
import type { OpeningColor, OpeningMove, OpeningState, OpeningSummary } from "@/api/client";
import { startOpening } from "@/api/client";
import { useOpeningBookMoves, usePlayOpeningMove } from "@/api/queries";
import { Board } from "@/components/Board";
import { DrillMoveHistory } from "@/components/DrillMoveHistory";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Loading } from "@/components/Loading";
import { PlayVsStockfish } from "@/components/PlayVsStockfish";
import { oppositeOrientation } from "@/lib/board";
import { lineHistory, parseMoveInput } from "@/lib/chessMoves";

const START_FEN = new Chess().fen();

type AvoidPlan = {
  uci: string;
  beforeHistoryLength: number;
};

function lastCoachHistoryIndex(historyLength: number, playerColor: OpeningColor): number | null {
  // History indices alternate White (even) and Black (odd); the coach plays the other side.
  const coachParity = playerColor === "white" ? 1 : 0;
  for (let index = historyLength - 1; index >= 0; index -= 1) {
    if (index % 2 === coachParity) {
      return index;
    }
  }
  return null;
}

export function OpeningTrainer({
  opening,
  playerColor,
  username,
}: {
  opening: OpeningSummary;
  playerColor: OpeningColor;
  username?: string;
}) {
  const [state, setState] = useState<OpeningState | null>(null);
  const [starting, setStarting] = useState(true);
  const [startError, setStartError] = useState<string | null>(null);
  const [moveInput, setMoveInput] = useState("");
  const [feedback, setFeedback] = useState<{ accepted: boolean; text: string } | null>(null);
  const [bookMoves, setBookMoves] = useState<OpeningMove[] | null>(null);
  const [hintError, setHintError] = useState<string | null>(null);
  const [flipped, setFlipped] = useState(false);
  const [viewPly, setViewPly] = useState<number | null>(null);
  const [avoidPlan, setAvoidPlan] = useState<AvoidPlan | null>(null);
  const [continuing, setContinuing] = useState(false);
  const requestSeq = useRef(0);
  const moveMutation = usePlayOpeningMove();
  const hintMutation = useOpeningBookMoves();

  const beginSession = useCallback(
    async (options: { avoidUci?: string | null; plan?: AvoidPlan | null } = {}) => {
      const seq = requestSeq.current + 1;
      requestSeq.current = seq;
      setStarting(true);
      setStartError(null);
      setState(null);
      setFeedback(null);
      setBookMoves(null);
      setHintError(null);
      setMoveInput("");
      setViewPly(null);
      setAvoidPlan(options.plan ?? null);
      setContinuing(false);
      try {
        const next = await startOpening(opening.id, playerColor, options.avoidUci ?? null);
        if (seq !== requestSeq.current) {
          return;
        }
        setState(next);
      } catch {
        if (seq !== requestSeq.current) {
          return;
        }
        setStartError("Could not start this opening.");
      } finally {
        if (seq === requestSeq.current) {
          setStarting(false);
        }
      }
    },
    [opening.id, playerColor],
  );

  useEffect(() => {
    void beginSession();
    return () => {
      requestSeq.current += 1;
    };
  }, [beginSession]);

  const restart = () => {
    if (!state) {
      void beginSession();
      return;
    }
    const coachIndex = lastCoachHistoryIndex(state.history_uci.length, playerColor);
    let avoidUci: string | null = null;
    let plan: AvoidPlan | null = null;
    if (coachIndex !== null) {
      const uci = state.history_uci[coachIndex];
      if (coachIndex === 0) {
        // A leading coach move is selected while starting a session.
        avoidUci = uci;
      } else {
        // Avoid this reply when the player reaches the same position again.
        plan = { uci, beforeHistoryLength: coachIndex - 1 };
      }
    }
    void beginSession({ avoidUci, plan });
  };

  const historyUci = useMemo(() => state?.history_uci ?? [], [state?.history_uci]);
  const historySan = state?.history_san ?? [];
  const { fens } = useMemo(() => lineHistory(START_FEN, historyUci), [historyUci]);

  const busy = starting || moveMutation.isPending || hintMutation.isPending;
  const viewingPast = state !== null && viewPly !== null && viewPly < historySan.length;
  const canMove =
    state !== null &&
    state.status === "your_move" &&
    state.side_to_move === playerColor &&
    !busy &&
    !viewingPast;
  const liveFen = state?.fen ?? START_FEN;
  const boardFen = viewingPast ? (fens[viewPly] ?? liveFen) : liveFen;
  const orientation = flipped ? oppositeOrientation(playerColor) : playerColor;
  const highlightedUci = viewingPast
    ? viewPly && viewPly > 0
      ? historyUci[viewPly - 1]
      : null
    : (state?.last_move?.uci ?? null);
  const highlight: [string, string] | null =
    highlightedUci && highlightedUci.length >= 4
      ? [highlightedUci.slice(0, 2), highlightedUci.slice(2, 4)]
      : null;

  const submitMove = (moveUci: string) => {
    if (!state || !canMove) {
      return;
    }
    const session = requestSeq.current;
    const currentHistory = state.history_uci;
    const avoidUci =
      avoidPlan && currentHistory.length === avoidPlan.beforeHistoryLength
        ? avoidPlan.uci
        : undefined;
    moveMutation.mutate(
      {
        openingId: opening.id,
        playerColor,
        historyUci: currentHistory,
        moveUci,
        avoidUci,
      },
      {
        onSuccess: (result) => {
          if (session !== requestSeq.current) {
            return;
          }
          setFeedback({ accepted: result.accepted, text: result.feedback });
          setMoveInput("");
          if (!result.accepted) {
            return;
          }
          setState(result.state);
          setBookMoves(null);
          setViewPly(null);
          setAvoidPlan((current) => {
            if (!current) {
              return current;
            }
            if (currentHistory.length === current.beforeHistoryLength) {
              return null;
            }
            if (result.state.history_uci.length > current.beforeHistoryLength + 2) {
              return null;
            }
            return current;
          });
        },
        onError: () => {
          if (session !== requestSeq.current) {
            return;
          }
          setFeedback({ accepted: false, text: "Could not submit that move. Try again." });
        },
      },
    );
  };

  const playBoardMove = (from: string, to: string) => {
    if (!state || !canMove) {
      return false;
    }
    try {
      const board = new Chess(state.fen);
      const moved = board.move({ from, to, promotion: "q" });
      submitMove(`${moved.from}${moved.to}${moved.promotion ?? ""}`);
      return true;
    } catch {
      return false;
    }
  };

  const onMoveInput = (event: FormEvent) => {
    event.preventDefault();
    if (!state || !canMove || !moveInput.trim()) {
      return;
    }
    const uci = parseMoveInput(state.fen, moveInput);
    if (!uci) {
      setFeedback({ accepted: false, text: "That move is not legal in this position." });
      return;
    }
    submitMove(uci);
  };

  const revealBookMoves = () => {
    if (!state || !canMove) {
      return;
    }
    const session = requestSeq.current;
    setHintError(null);
    hintMutation.mutate(
      { openingId: opening.id, playerColor, historyUci: state.history_uci },
      {
        onSuccess: (data) => {
          if (session !== requestSeq.current) {
            return;
          }
          setBookMoves(data.moves);
        },
        onError: () => {
          if (session !== requestSeq.current) {
            return;
          }
          setHintError("Could not load book moves. Try again.");
        },
      },
    );
  };

  const selectPly = (nextIndex: number) => {
    if (!state) {
      return;
    }
    setViewPly(nextIndex >= state.history_san.length ? null : Math.max(0, nextIndex));
  };

  if (startError && !state) {
    return (
      <div className="card">
        <ErrorBanner message={startError} onRetry={() => void beginSession()} />
      </div>
    );
  }
  if (!state) {
    return (
      <div className="card">
        <Loading label={`Starting ${opening.name}`} />
      </div>
    );
  }

  const statusText =
    state.status === "complete"
      ? "Line complete"
      : moveMutation.isPending
        ? "Coach is replying…"
        : "Your move";

  if (continuing) {
    return (
      <div className="space-y-4">
        <div className="card">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-xs uppercase tracking-[0.2em] text-accent">
                Opening trainer · Continue vs AI
              </p>
              <h2 className="mt-1 text-lg font-semibold">{opening.name}</h2>
              <p className="mt-1 text-xs text-ink-muted">{state.line_name}</p>
            </div>
            <div className="flex flex-wrap gap-1">
              <span className="chip">{opening.eco}</span>
              <span className="chip">as {playerColor}</span>
            </div>
          </div>
          <p className="mt-2 text-sm text-ink-muted">
            The book line ended here. Keep playing from this position against your configured AI
            opponent with full-strength top-move analysis and move ratings.
          </p>
        </div>
        <PlayVsStockfish
          initialFen={state.fen}
          startFen={START_FEN}
          playerColor={playerColor}
          initialMoves={state.history_uci.map((uci, index) => ({
            uci,
            san: state.history_san[index] ?? uci,
            player: "history",
          }))}
          label="Opening continuation board"
          username={username}
          onExit={() => setContinuing(false)}
          exitLabel="Back to opening"
        />
      </div>
    );
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
      <section>
        <Board
          fen={boardFen}
          orientation={orientation}
          highlight={highlight}
          interactive={canMove}
          onMove={playBoardMove}
          onFlip={() => setFlipped((value) => !value)}
          label="Opening trainer board"
        />
        {viewingPast ? (
          <div className="mt-3 flex flex-wrap items-center justify-center gap-2">
            <span className="chip">
              Reviewing move {viewPly}/{historySan.length}
            </span>
            <button
              type="button"
              className="btn-secondary px-2 py-1 text-xs"
              onClick={() => setViewPly(null)}
            >
              Back to live
            </button>
          </div>
        ) : null}
        {historySan.length > 0 ? (
          <div className="mt-4 text-left">
            <DrillMoveHistory
              startFen={START_FEN}
              sans={historySan}
              currentIndex={viewingPast ? (viewPly ?? historySan.length) : historySan.length}
              pastMoves={0}
              onSelect={selectPly}
              sourceLabel={state.line_name}
              description="Book moves played so far. Click a move to review the position."
            />
          </div>
        ) : null}
      </section>

      <aside className="space-y-4">
        <div className="card">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs uppercase tracking-[0.2em] text-accent">Opening trainer</span>
            <div className="flex flex-wrap gap-1">
              <span className="chip">{opening.eco}</span>
              <span className="chip">as {playerColor}</span>
            </div>
          </div>
          <h2 className="mt-2 text-lg font-semibold">{opening.name}</h2>
          <p className="mt-1 text-xs text-ink-muted">{state.line_name}</p>
          <p className="mt-2 text-sm text-ink-muted">{opening.summary}</p>
          <p
            aria-live="polite"
            className={`mt-3 text-sm font-medium ${
              state.status === "complete" ? "text-success" : "text-accent"
            }`}
          >
            {statusText}
          </p>
          {state.status === "complete" ? (
            <div className="mt-2 rounded-lg border border-success/40 bg-success/10 p-2">
              <p className="text-sm">
                Line complete: {state.line_name}. Restart to try another branch or switch sides.
              </p>
              <button
                type="button"
                className="btn-primary mt-2 text-xs"
                onClick={() => setContinuing(true)}
              >
                Continue vs AI
              </button>
            </div>
          ) : null}

          <form className="mt-3 flex gap-2" onSubmit={onMoveInput}>
            <label htmlFor="opening-move-input" className="sr-only">
              Move in UCI or SAN notation
            </label>
            <input
              id="opening-move-input"
              value={moveInput}
              onChange={(event) => setMoveInput(event.target.value)}
              placeholder="e2e4 or Nf3"
              className="w-full rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm"
              disabled={!canMove}
            />
            <button type="submit" className="btn-primary" disabled={!canMove}>
              Play
            </button>
          </form>

          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              className="btn-secondary text-xs"
              onClick={revealBookMoves}
              disabled={!canMove}
            >
              Reveal book moves
            </button>
            <button
              type="button"
              className="btn-secondary text-xs"
              onClick={restart}
              disabled={busy}
              title="Restart and ask the coach for a different reply when one is available"
            >
              Restart
            </button>
          </div>

          {hintError ? (
            <p role="alert" className="mt-3 text-sm text-danger">
              {hintError}
            </p>
          ) : null}

          {bookMoves ? (
            <div
              role="note"
              aria-label="Book moves"
              className="mt-3 rounded-lg border border-accent/30 bg-accent/5 p-2"
            >
              <p className="text-xs font-medium text-ink-muted">Book moves</p>
              <div className="mt-2 flex flex-wrap gap-1">
                {bookMoves.map((move) => (
                  <button
                    key={move.uci}
                    type="button"
                    className="btn-secondary px-2 py-1 text-xs"
                    onClick={() => submitMove(move.uci)}
                    disabled={!canMove}
                  >
                    {move.san}
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          {feedback ? (
            <p
              role="status"
              className={`mt-3 rounded-lg border p-2 text-sm ${
                feedback.accepted
                  ? "border-success/40 bg-success/10 text-success"
                  : "shake border-danger/40 bg-danger/10 text-danger"
              }`}
            >
              {feedback.text}
            </p>
          ) : null}
        </div>

        <div className="card text-xs text-ink-muted">
          <p>
            Only curated book moves are accepted. A wrong move is rejected without changing the
            board, so you can retry or reveal the book moves.
          </p>
          <p className="mt-1">
            Type UCI or SAN and press Enter, drag a piece, or pick a revealed book move. Click a
            move in the history to review it.
          </p>
        </div>
      </aside>
    </div>
  );
}
