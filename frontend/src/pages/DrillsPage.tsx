import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Chess } from "chess.js";
import { Link, useParams, useSearchParams } from "react-router-dom";
import type { AttemptResult } from "@/api/client";
import { useAttempt, useGame, useHint, useScenarioQueue } from "@/api/queries";
import { Board } from "@/components/Board";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Loading } from "@/components/Loading";
import { DrillMoveHistory } from "@/components/DrillMoveHistory";
import { PlayVsStockfish } from "@/components/PlayVsStockfish";
import { TagChip } from "@/components/TagChip";
import { orientationFor, oppositeOrientation } from "@/lib/board";
import {
  applyUci,
  formatSolutionLine,
  lineHistory,
  parseMoveInput,
  priorMoveHistory,
  sanList,
} from "@/lib/chessMoves";
import { parseDrillFocus } from "@/lib/drillFocus";

type Stats = {
  solved: number;
  attempts: number;
  hints: number;
  timeMs: number;
  missed: string[];
};

const EMPTY_STATS: Stats = { solved: 0, attempts: 0, hints: 0, timeMs: 0, missed: [] };

const OPPONENT_MOVE_DELAY_MS = 1000;
const OPPONENT_MOVE_ANIMATION_MS = 700;

type MoveHistory = { fens: string[]; moves: string[]; index: number };

export function DrillsPage() {
  const { username = "demo" } = useParams();
  const [searchParams] = useSearchParams();
  const focus = useMemo(() => parseDrillFocus(searchParams.get("focus")), [searchParams]);
  const requestedScenario = Number(searchParams.get("scenario") ?? "");
  // Focused sessions need a wider queue so a lower-ranked opening/endgame drill
  // is not hidden behind twenty tactical scenarios.
  const queue = useScenarioQueue(username, focus ? 50 : 20);

  const all = useMemo(() => queue.data ?? [], [queue.data]);
  const scenarios = useMemo(() => (focus ? all.filter(focus.matches) : all), [all, focus]);

  const [index, setIndex] = useState(0);
  const [moveHistory, setMoveHistory] = useState<MoveHistory>({
    fens: [],
    moves: [],
    index: 0,
  });
  const [userMoves, setUserMoves] = useState<string[]>([]);
  const [pendingOpponent, setPendingOpponent] = useState(false);
  const [feedback, setFeedback] = useState<{ correct: boolean; text: string } | null>(null);
  const [wrongCount, setWrongCount] = useState(0);
  const [hint, setHint] = useState<string | null>(null);
  const [hintLevel, setHintLevel] = useState(0);
  const [done, setDone] = useState(false);
  const [solution, setSolution] = useState<string[] | null>(null);
  const [stats, setStats] = useState<Stats>(EMPTY_STATS);
  const [finished, setFinished] = useState(false);
  const [flipped, setFlipped] = useState(false);
  const [moveInput, setMoveInput] = useState("");
  const [playFromFen, setPlayFromFen] = useState<string | null>(null);
  const startedAt = useRef(performance.now());
  const moveInputRef = useRef<HTMLInputElement | null>(null);
  const opponentTimer = useRef<number | null>(null);
  const scenarioId = useRef<number | null>(null);
  const wasViewingPast = useRef(false);
  const wasPendingOpponent = useRef(false);
  const attempt = useAttempt();
  const hintMutation = useHint();

  const scenario = scenarios[index];
  scenarioId.current = scenario?.id ?? null;
  const sourceGame = useGame(scenario?.source_game_id ?? null);
  const past = useMemo(
    () =>
      scenario && scenario.source_game_id && scenario.source_ply && sourceGame.data
        ? priorMoveHistory(scenario.fen, scenario.source_ply, sourceGame.data.moves)
        : null,
    [scenario, sourceGame.data],
  );
  const pastMoves = past?.moves.length ?? 0;
  const liveFen = moveHistory.fens[moveHistory.fens.length - 1] ?? scenario?.fen ?? "";
  const boardFen = moveHistory.fens[moveHistory.index] ?? scenario?.fen ?? "";
  const viewingPast = moveHistory.index < moveHistory.fens.length - 1;
  const moveCount = Math.max(0, moveHistory.fens.length - 1);
  const moveSans = useMemo(
    () => sanList(moveHistory.fens[0] ?? scenario?.fen ?? "start", moveHistory.moves),
    [moveHistory.fens, moveHistory.moves, scenario?.fen],
  );

  useEffect(() => {
    if (!Number.isFinite(requestedScenario) || requestedScenario <= 0 || !scenarios.length) {
      return;
    }
    const found = scenarios.findIndex((item) => item.id === requestedScenario);
    if (found >= 0) {
      setIndex(found);
    }
  }, [requestedScenario, scenarios]);

  useEffect(() => {
    if (opponentTimer.current !== null) {
      window.clearTimeout(opponentTimer.current);
      opponentTimer.current = null;
    }
    if (!scenario) {
      return;
    }
    setMoveHistory({ fens: [scenario.fen], moves: [], index: 0 });
    setUserMoves([]);
    setPendingOpponent(false);
    setFeedback(null);
    setWrongCount(0);
    setHint(null);
    setHintLevel(0);
    setDone(false);
    setSolution(null);
    setFlipped(false);
    setMoveInput("");
    setPlayFromFen(null);
    startedAt.current = performance.now();
    moveInputRef.current?.focus();
  }, [scenario]);

  useEffect(() => {
    if (!scenario || !past || past.moves.length === 0) {
      return;
    }
    setMoveHistory((current) => {
      if (
        current.fens.length >= past.fens.length &&
        current.fens[0] === past.fens[0] &&
        current.fens[past.fens.length - 1] === scenario.fen
      ) {
        return current;
      }
      if (current.fens[0] !== scenario.fen) {
        return current;
      }
      const added = past.moves.length;
      return {
        fens: [...past.fens, ...current.fens.slice(1)],
        moves: [...past.moves, ...current.moves],
        index: current.index + added,
      };
    });
  }, [past, scenario]);

  useEffect(() => {
    return () => {
      if (opponentTimer.current !== null) {
        window.clearTimeout(opponentTimer.current);
      }
    };
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (finished || playFromFen || event.metaKey || event.ctrlKey || event.altKey) {
        return;
      }
      const target = event.target as HTMLElement | null;
      if (target) {
        if (target.tagName === "TEXTAREA" || target.tagName === "SELECT") {
          return;
        }
        if (target.tagName === "INPUT" && (target as HTMLInputElement).value !== "") {
          return;
        }
      }
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        setMoveHistory((current) => ({
          ...current,
          index: Math.max(0, current.index - 1),
        }));
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        setMoveHistory((current) => ({
          ...current,
          index: Math.min(Math.max(0, current.fens.length - 1), current.index + 1),
        }));
      } else if (event.key === "Home") {
        event.preventDefault();
        setMoveHistory((current) => ({ ...current, index: 0 }));
      } else if (event.key === "End") {
        event.preventDefault();
        setMoveHistory((current) => ({
          ...current,
          index: Math.max(0, current.fens.length - 1),
        }));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [finished, playFromFen]);

  useEffect(() => {
    if (viewingPast) {
      wasViewingPast.current = true;
    } else if (wasViewingPast.current) {
      wasViewingPast.current = false;
      if (!done && !pendingOpponent) {
        moveInputRef.current?.focus();
      }
    }
  }, [viewingPast, done, pendingOpponent]);

  useEffect(() => {
    if (pendingOpponent) {
      wasPendingOpponent.current = true;
    } else if (wasPendingOpponent.current) {
      wasPendingOpponent.current = false;
      if (!done && !viewingPast) {
        moveInputRef.current?.focus();
      }
    }
  }, [pendingOpponent, done, viewingPast]);

  if (queue.isPending) {
    return <Loading label="Loading drills" />;
  }
  if (queue.error) {
    return (
      <ErrorBanner message="Could not load the drill queue." onRetry={() => queue.refetch()} />
    );
  }
  if (!scenario) {
    if (focus && all.length > 0) {
      return (
        <div className="card mx-auto max-w-xl text-center">
          <h1 className="text-xl font-semibold">No {focus.label} drills yet</h1>
          <p className="mt-2 text-sm text-ink-muted">
            Your queue has {all.length} drill{all.length === 1 ? "" : "s"}, but none practise this
            weakness yet. Sync more games so the generator has examples to work from.
          </p>
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            <Link to={`/u/${username}/drills`} className="btn-primary">
              Show all drills
            </Link>
            <Link to={`/u/${username}`} className="btn-secondary">
              Back to dashboard
            </Link>
          </div>
        </div>
      );
    }
    return (
      <div className="card mx-auto max-w-xl text-center">
        <h1 className="text-xl font-semibold">No drills yet</h1>
        <p className="mt-2 text-sm text-ink-muted">
          Sync and analyse a few games, then generate drills from your weaknesses.
        </p>
        <Link to={`/u/${username}`} className="btn-primary mt-4">
          Back to dashboard
        </Link>
      </div>
    );
  }

  if (finished) {
    const accuracy = stats.attempts ? Math.round((stats.solved / stats.attempts) * 100) : 0;
    return (
      <div className="card mx-auto max-w-2xl">
        <h1 className="text-2xl font-bold">Session complete</h1>
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-xl border border-white/10 p-3">
            <p className="text-xs text-ink-muted">Solved</p>
            <p className="text-2xl font-bold">
              {stats.solved}/{scenarios.length}
            </p>
          </div>
          <div className="rounded-xl border border-white/10 p-3">
            <p className="text-xs text-ink-muted">Attempt accuracy</p>
            <p className="text-2xl font-bold">{accuracy}%</p>
          </div>
          <div className="rounded-xl border border-white/10 p-3">
            <p className="text-xs text-ink-muted">Hints used</p>
            <p className="text-2xl font-bold">{stats.hints}</p>
          </div>
          <div className="rounded-xl border border-white/10 p-3">
            <p className="text-xs text-ink-muted">Avg time / scenario</p>
            <p className="text-2xl font-bold">
              {(stats.timeMs / 1000 / Math.max(1, scenarios.length)).toFixed(0)}s
            </p>
          </div>
        </div>
        <h2 className="mt-5 text-sm font-semibold">Themes missed</h2>
        <div className="mt-2 flex flex-wrap gap-1">
          {[...new Set(stats.missed)].filter(Boolean).map((theme) => (
            <TagChip key={theme} tag={theme} />
          ))}
          {stats.missed.length === 0 ? (
            <p className="text-sm text-ink-muted">None. Nice work.</p>
          ) : null}
        </div>
        <div className="mt-5 flex flex-wrap gap-2">
          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              setIndex(0);
              setStats(EMPTY_STATS);
              setFinished(false);
            }}
          >
            Practice again
          </button>
          <Link to={`/u/${username}`} className="btn-secondary">
            Dashboard
          </Link>
        </div>
      </div>
    );
  }

  const playerColor = orientationFor(scenario.user_color ?? scenario.side_to_move);

  if (playFromFen) {
    return (
      <div className="space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <Link to={`/u/${username}`} className="text-xs text-accent hover:underline">
              ← Dashboard
            </Link>
            <h1 className="text-2xl font-bold">Keep playing</h1>
            <p className="text-sm text-ink-muted">
              Continuing from the final position of this drill against your configured AI opponent.
            </p>
          </div>
        </header>
        <PlayVsStockfish
          initialFen={playFromFen}
          playerColor={playerColor}
          startFen={moveHistory.fens[0] ?? scenario.fen}
          initialMoves={moveHistory.moves.map((uci, moveIndex) => ({
            uci,
            san: moveSans[moveIndex] ?? uci,
            player: "history",
          }))}
          label="Drill play board"
          username={username}
          onExit={() => setPlayFromFen(null)}
          exitLabel="Back to drill"
        />
      </div>
    );
  }

  // Orient to the player's colour in the source game (not necessarily the side
  // to move after an opponent reply or in a curated position).
  const baseOrientation = playerColor;
  const orientation = flipped ? oppositeOrientation(baseOrientation) : baseOrientation;
  const lastMoveUci = moveHistory.index > 0 ? moveHistory.moves[moveHistory.index - 1] : null;
  const lastMoveHighlight: [string, string] | null = lastMoveUci
    ? [lastMoveUci.slice(0, 2), lastMoveUci.slice(2, 4)]
    : null;

  const appendPosition = (nextFen: string, uci: string) => {
    setMoveHistory((current) => {
      if (current.fens[current.fens.length - 1] === nextFen) {
        return current;
      }
      const wasLive = current.index === current.fens.length - 1;
      const fens = current.fens.length ? [...current.fens, nextFen] : [scenario.fen, nextFen];
      const moves = current.fens.length ? [...current.moves, uci] : [uci];
      return { fens, moves, index: wasLive ? fens.length - 1 : current.index };
    });
  };

  const stepBack = () => {
    setMoveHistory((current) => ({ ...current, index: Math.max(0, current.index - 1) }));
  };

  const stepForward = () => {
    setMoveHistory((current) => ({
      ...current,
      index: Math.min(Math.max(0, current.fens.length - 1), current.index + 1),
    }));
  };

  const goLive = () => {
    setMoveHistory((current) => ({
      ...current,
      index: Math.max(0, current.fens.length - 1),
    }));
  };

  const advance = () => {
    const elapsed = performance.now() - startedAt.current;
    setStats((current) => ({ ...current, timeMs: current.timeMs + elapsed }));
    if (index + 1 >= scenarios.length) {
      setFinished(true);
    } else {
      setIndex((value) => value + 1);
    }
  };

  const onResult = (result: AttemptResult, nextMoves: string[]) => {
    setStats((current) => ({ ...current, attempts: current.attempts + 1 }));
    if (!result.correct) {
      setWrongCount((count) => count + 1);
      setFeedback({ correct: false, text: result.feedback });
      setStats((current) => ({
        ...current,
        missed: [...new Set([...current.missed, scenario.theme_tags[0] ?? scenario.scenario_type])],
      }));
      return;
    }

    setUserMoves(nextMoves);
    const afterUser = applyUci(liveFen, nextMoves[nextMoves.length - 1]);
    if (afterUser) {
      appendPosition(afterUser, nextMoves[nextMoves.length - 1]);
    }
    setFeedback({ correct: true, text: result.feedback });

    if (result.done) {
      setDone(true);
      setSolution(result.solution_pv ?? null);
      setStats((current) => ({ ...current, solved: current.solved + 1 }));
      return;
    }

    if (result.next_opponent_move) {
      const opponentMove = result.next_opponent_move;
      const fromFen = afterUser ?? liveFen;
      const id = scenario.id;
      setPendingOpponent(true);
      if (opponentTimer.current !== null) {
        window.clearTimeout(opponentTimer.current);
      }
      opponentTimer.current = window.setTimeout(() => {
        opponentTimer.current = null;
        if (scenarioId.current !== id) {
          return;
        }
        const afterOpponent = applyUci(fromFen, opponentMove);
        if (afterOpponent) {
          appendPosition(afterOpponent, opponentMove);
        }
        setPendingOpponent(false);
      }, OPPONENT_MOVE_DELAY_MS);
    }
  };

  const submitUci = (uci: string) => {
    if (done || attempt.isPending || pendingOpponent || viewingPast) {
      return;
    }
    const nextMoves = [...userMoves, uci];
    const elapsed = Math.round(performance.now() - startedAt.current);
    attempt.mutate(
      { scenarioId: scenario.id, movesUci: nextMoves, timeMs: elapsed },
      { onSuccess: (result) => onResult(result, nextMoves) },
    );
  };

  const playMove = (from: string, to: string) => {
    if (done || attempt.isPending || pendingOpponent || viewingPast) {
      return false;
    }
    try {
      const board = new Chess(liveFen);
      const move = board.move({ from, to, promotion: "q" });
      submitUci(`${move.from}${move.to}${move.promotion ?? ""}`);
      return true;
    } catch {
      return false;
    }
  };

  const onMoveInput = (event: FormEvent) => {
    event.preventDefault();
    if (done || attempt.isPending || pendingOpponent || viewingPast) {
      return;
    }
    if (!moveInput.trim()) {
      return;
    }
    const uci = parseMoveInput(liveFen, moveInput);
    if (!uci) {
      setFeedback({ correct: false, text: "That move is not legal in this position." });
      return;
    }
    submitUci(uci);
    setMoveInput("");
  };

  const requestHint = () => {
    if (hintLevel >= 2) {
      return;
    }
    const level = hintLevel === 0 ? 1 : 2;
    hintMutation.mutate(
      { scenarioId: scenario.id, level },
      {
        onSuccess: (data) => {
          setHint(data.hint);
          setHintLevel(level);
          setStats((current) => ({ ...current, hints: current.hints + 1 }));
        },
      },
    );
  };

  const reveal = () => {
    attempt.mutate(
      { scenarioId: scenario.id, movesUci: userMoves, reveal: true },
      {
        onSuccess: (result) => {
          setDone(true);
          setSolution(result.solution_pv ?? null);
          setFeedback({ correct: false, text: result.feedback });
          const line = result.solution_pv ?? [];
          if (line.length) {
            const lineHist = lineHistory(scenario.fen, line);
            const prefixFens = past && past.moves.length ? past.fens : [scenario.fen];
            const prefixMoves = past && past.moves.length ? past.moves : [];
            setMoveHistory({
              fens: [...prefixFens, ...lineHist.fens.slice(1)],
              moves: [...prefixMoves, ...lineHist.moves],
              index: prefixMoves.length,
            });
          }
        },
      },
    );
  };

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to={`/u/${username}`} className="text-xs text-accent hover:underline">
            ← Dashboard
          </Link>
          <h1 className="text-2xl font-bold">Drills</h1>
          <p className="text-sm text-ink-muted">
            Scenario {index + 1} of {scenarios.length}
            {focus ? ` · focused on ${focus.label}` : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1">
          {scenario.theme_tags.map((tag) => (
            <TagChip key={tag} tag={tag} />
          ))}
          <span className="chip">difficulty {scenario.difficulty}/5</span>
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section>
          <Board
            fen={boardFen}
            orientation={orientation}
            highlight={lastMoveHighlight}
            interactive={!done && !attempt.isPending && !pendingOpponent && !viewingPast}
            animationDuration={OPPONENT_MOVE_ANIMATION_MS}
            onMove={playMove}
            onFlip={() => setFlipped((value) => !value)}
            label="Drill board"
          />
          <div className="mt-3 flex flex-wrap items-center justify-center gap-2">
            <button
              type="button"
              className="btn-secondary px-2 py-1 text-xs"
              onClick={stepBack}
              disabled={moveHistory.index <= 0}
              aria-label="Previous move"
            >
              ← Back
            </button>
            <span className="chip" aria-live="polite">
              Move {moveHistory.index}/{moveCount}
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
          {pendingOpponent ? (
            <p className="mt-2 text-center text-xs text-ink-muted">Opponent is moving…</p>
          ) : null}
          {pastMoves > 0 || moveSans.length > 0 ? (
            <div className="mt-4 text-left">
              <DrillMoveHistory
                startFen={moveHistory.fens[0] ?? scenario.fen}
                sans={moveSans}
                currentIndex={moveHistory.index}
                pastMoves={pastMoves}
                onSelect={(nextIndex) =>
                  setMoveHistory((current) => ({
                    ...current,
                    index: Math.max(0, Math.min(current.fens.length - 1, nextIndex)),
                  }))
                }
                sourceLabel={
                  sourceGame.data
                    ? [
                        sourceGame.data.opponent ? `vs ${sourceGame.data.opponent}` : null,
                        sourceGame.data.opening_name,
                      ]
                        .filter(Boolean)
                        .join(" · ")
                    : null
                }
              />
            </div>
          ) : null}
        </section>

        <aside className="space-y-4">
          <div className="card">
            <h2 className="text-sm font-semibold">
              {scenario.scenario_type === "opening_repair"
                ? "Find the theory move"
                : "Find the best move"}
            </h2>
            <p className="mt-1 text-xs text-ink-muted">
              {scenario.scenario_type === "opening_repair"
                ? "Recall the opening plan and play the move that keeps it on track."
                : `Goal: ${scenario.goal.replaceAll("_", " ")}.`}{" "}
              Drag a piece or type a move (UCI like e2e4, or SAN like Nf3).
            </p>

            <form className="mt-3 flex gap-2" onSubmit={onMoveInput}>
              <label htmlFor="move-input" className="sr-only">
                Move in UCI or SAN notation
              </label>
              <input
                ref={moveInputRef}
                id="move-input"
                value={moveInput}
                onChange={(event) => setMoveInput(event.target.value)}
                placeholder="e2e4 or Nf3"
                className="w-full rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm"
                disabled={done || pendingOpponent || viewingPast}
              />
              <button
                type="submit"
                className="btn-primary"
                disabled={done || attempt.isPending || pendingOpponent || viewingPast}
              >
                Play
              </button>
            </form>

            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                className="btn-secondary text-xs"
                onClick={requestHint}
                disabled={hintLevel >= 2 || hintMutation.isPending}
              >
                {hintLevel === 0 ? "Hint" : hintLevel === 1 ? "Another hint" : "No more hints"}
              </button>
              {wrongCount >= 3 && !done ? (
                <button type="button" className="btn-secondary text-xs" onClick={reveal}>
                  Reveal solution
                </button>
              ) : null}
              <span className="chip">hints {hintLevel}/2</span>
            </div>

            {hint ? (
              <p
                className="mt-3 rounded-lg border border-accent/30 bg-accent/5 p-2 text-sm"
                role="note"
              >
                {hint}
              </p>
            ) : null}

            {feedback ? (
              <p
                role="status"
                className={`mt-3 rounded-lg border p-2 text-sm ${
                  feedback.correct
                    ? "border-success/40 bg-success/10 text-success"
                    : "shake border-danger/40 bg-danger/10 text-danger"
                }`}
              >
                {feedback.text}
              </p>
            ) : null}

            {attempt.error ? (
              <p className="mt-3 text-sm text-danger">Could not submit that move. Try again.</p>
            ) : null}
          </div>

          {done ? (
            <div className="card">
              <h2 className="text-sm font-semibold">Solution</h2>
              <p className="mt-2 font-mono text-sm">
                {solution ? formatSolutionLine(scenario.fen, solution) : ""}
              </p>
              <p className="mt-1 text-[11px] text-ink-muted">
                Use ← / → or the buttons under the board to step through the moves.
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                {scenario.source_game_id && scenario.source_ply ? (
                  <Link
                    to={`/games/${scenario.source_game_id}?ply=${scenario.source_ply}`}
                    className="btn-secondary px-3 py-1.5 text-xs"
                  >
                    View the original mistake
                  </Link>
                ) : null}
                {scenario.theme_tags[0] ? (
                  <Link
                    to={`/u/${username}/review?focus=${encodeURIComponent(
                      `tag:${scenario.theme_tags[0]}`,
                    )}`}
                    className="btn-secondary px-3 py-1.5 text-xs"
                  >
                    Review this pattern
                  </Link>
                ) : null}
                <button
                  type="button"
                  className="btn-secondary px-3 py-1.5 text-xs"
                  onClick={() => setPlayFromFen(liveFen)}
                >
                  Keep playing
                </button>
                <button type="button" className="btn-primary mt-0 text-xs" onClick={advance}>
                  {index + 1 >= scenarios.length ? "Finish session" : "Next scenario"}
                </button>
              </div>
            </div>
          ) : null}

          <div className="card text-xs text-ink-muted">
            <p>
              Solved {stats.solved} · attempts {stats.attempts} · hints {stats.hints}
            </p>
            <p className="mt-1">
              Keyboard: type a UCI or SAN move and press Enter. Use ← / → to step through played
              moves.
            </p>
          </div>
        </aside>
      </div>
    </div>
  );
}
