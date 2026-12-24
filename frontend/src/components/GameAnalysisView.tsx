import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Chess } from "chess.js";
import { Link } from "react-router-dom";
import { useEngineEvaluation, useGame, useMoveExplanation, useOpenings } from "@/api/queries";
import { Board } from "@/components/Board";
import { ClassificationBadge } from "@/components/ClassificationBadge";
import { ErrorBanner } from "@/components/ErrorBanner";
import { EvalBar } from "@/components/EvalBar";
import { EvalGraph } from "@/components/EvalGraph";
import { Loading } from "@/components/Loading";
import { MoveList } from "@/components/MoveList";
import { PlayVsStockfish, type PlayedMove } from "@/components/PlayVsStockfish";
import { TagChip } from "@/components/TagChip";
import { useConfiguredOpponent } from "@/hooks/useConfiguredOpponent";
import { orientationFor, oppositeOrientation, type Orientation } from "@/lib/board";
import { formatEngineScore } from "@/lib/engine";
import { matchOpening } from "@/lib/openingMatch";
import {
  clampTarget,
  FALLBACK_TARGET_ELO,
  MAX_TARGET_ELO,
  MIN_TARGET_ELO,
  newGameSeed,
} from "@/lib/opponent";

const START_FEN = new Chess().fen();

function parseRatingInput(text: string): number | null {
  if (text.trim() === "") {
    return null;
  }
  const value = Number(text);
  return Number.isFinite(value) ? clampTarget(value) : null;
}

type AnalysisContinuationProps = {
  initialFen: string;
  startFen: string;
  initialMoves: PlayedMove[];
  playerColor: Orientation;
  username: string;
  selectedPly: number;
  totalMoves: number;
  onExit: () => void;
};

function AnalysisContinuation({
  initialFen,
  startFen,
  initialMoves,
  playerColor,
  username,
  selectedPly,
  totalMoves,
  onExit,
}: AnalysisContinuationProps) {
  const configured = useConfiguredOpponent(username);
  const [mode, setMode] = useState<"approximate" | "full">("approximate");
  const [committedTarget, setCommittedTarget] = useState<number | null>(null);
  const [ratingText, setRatingText] = useState("");
  const [seed, setSeed] = useState(() => newGameSeed());

  useEffect(() => {
    if (committedTarget !== null || configured.loading) {
      return;
    }
    const initial = configured.targetElo ?? FALLBACK_TARGET_ELO;
    setCommittedTarget(initial);
    setRatingText(String(initial));
  }, [committedTarget, configured.loading, configured.targetElo]);

  const parsedRating = parseRatingInput(ratingText);
  const applyRating = () => {
    if (parsedRating === null) {
      if (committedTarget !== null) {
        setRatingText(String(committedTarget));
      }
      return;
    }
    setRatingText(String(parsedRating));
    if (parsedRating !== committedTarget) {
      setCommittedTarget(parsedRating);
      setSeed(newGameSeed());
    }
  };

  const strengthLabel =
    committedTarget !== null && committedTarget === configured.targetElo
      ? configured.basisLabel || "Configured target"
      : "Custom target";

  return (
    <div className="space-y-3">
      <div className="card space-y-3">
        <div>
          <h2 className="text-sm font-semibold">Opponent strength</h2>
          <p className="mt-1 text-sm text-ink-muted">
            Continuing from move {selectedPly} of {totalMoves}. You play{" "}
            <span className="font-medium capitalize">{playerColor}</span>; earlier moves are kept in
            the move history.
          </p>
          <p className="mt-1 text-xs text-ink-muted">
            Opponent strength only changes how Stockfish replies. Top plays and move ratings stay
            full-strength Stockfish. Changing strength restarts this continuation.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm">
            <span className="block text-xs text-ink-muted">Opponent</span>
            <select
              aria-label="Continuation opponent strength"
              className="mt-1 rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm"
              value={mode}
              onChange={(event) => setMode(event.target.value === "full" ? "full" : "approximate")}
            >
              <option value="approximate">Approximate rating</option>
              <option value="full">Full-strength Stockfish</option>
            </select>
          </label>
          {mode === "approximate" ? (
            <>
              <label className="text-sm">
                <span className="block text-xs text-ink-muted">Approximate rating</span>
                <input
                  aria-label="Continuation approximate rating"
                  type="number"
                  min={MIN_TARGET_ELO}
                  max={MAX_TARGET_ELO}
                  step={50}
                  value={ratingText}
                  onChange={(event) => setRatingText(event.target.value)}
                  onBlur={applyRating}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      applyRating();
                    }
                  }}
                  disabled={configured.loading && committedTarget === null}
                  className="mt-1 w-36 rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm"
                />
              </label>
              <button
                type="button"
                className="btn-secondary text-xs"
                onClick={applyRating}
                disabled={parsedRating === null || parsedRating === committedTarget}
              >
                Apply rating
              </button>
            </>
          ) : null}
        </div>
        {mode === "approximate" ? (
          configured.loading && committedTarget === null ? (
            <p className="text-xs text-ink-muted" aria-live="polite">
              Looking up your saved opponent strength…
            </p>
          ) : committedTarget !== null ? (
            <p className="text-xs text-ink-muted">
              Opponent: Approx. {committedTarget} · {strengthLabel}. Limited to {MIN_TARGET_ELO}–
              {MAX_TARGET_ELO}.
            </p>
          ) : null
        ) : (
          <p className="text-xs text-ink-muted">
            Opponent: full-strength Stockfish. Every reply is Stockfish&apos;s top move at full
            strength.
          </p>
        )}
      </div>
      {mode === "full" ? (
        <PlayVsStockfish
          key="full-strength"
          initialFen={initialFen}
          startFen={startFen}
          initialMoves={initialMoves}
          playerColor={playerColor}
          label="Continue vs Stockfish board"
          onExit={onExit}
          exitLabel="Back to analysis"
        />
      ) : committedTarget !== null ? (
        <PlayVsStockfish
          key={`approximate:${committedTarget}:${seed}`}
          initialFen={initialFen}
          startFen={startFen}
          initialMoves={initialMoves}
          playerColor={playerColor}
          opponent={{ targetElo: committedTarget, seed }}
          label="Continue vs Stockfish board"
          onExit={onExit}
          exitLabel="Back to analysis"
        />
      ) : null}
    </div>
  );
}

function uciArrow(uci: string | null | undefined, color: string): [string, string, string] | null {
  if (!uci || uci.length < 4) {
    return null;
  }
  return [uci.slice(0, 2), uci.slice(2, 4), color];
}

type GameAnalysisViewProps = {
  gameId: number;
  username: string;
  initialPly?: number;
  onPlyChange?: (ply: number) => void;
  headingLevel?: "h1" | "h2";
  showDashboardLink?: boolean;
  showFullReviewLink?: boolean;
};

export function GameAnalysisView({
  gameId,
  username,
  initialPly,
  onPlyChange,
  headingLevel = "h2",
  showDashboardLink = false,
  showFullReviewLink = false,
}: GameAnalysisViewProps) {
  const game = useGame(gameId);
  const openings = useOpenings();
  const [selectedPly, setSelectedPly] = useState(1);
  const [onlyMistakes, setOnlyMistakes] = useState(false);
  const [retry, setRetry] = useState(false);
  const [retryFen, setRetryFen] = useState<string | null>(null);
  const [retryFeedback, setRetryFeedback] = useState<{
    correct: boolean;
    text: string;
  } | null>(null);
  const [retryInput, setRetryInput] = useState("");
  const [flipped, setFlipped] = useState(false);
  const [continuing, setContinuing] = useState(false);

  const moves = game.data?.moves ?? [];
  const safeInitialPly = useMemo(() => {
    if (!moves.length) {
      return 1;
    }
    return initialPly && initialPly >= 1 ? Math.min(moves.length, initialPly) : 1;
  }, [initialPly, moves.length]);

  useEffect(() => {
    if (!moves.length) {
      return;
    }
    setSelectedPly(safeInitialPly);
  }, [gameId, moves.length, safeInitialPly]);

  useEffect(() => {
    setFlipped(false);
    setContinuing(false);
  }, [gameId]);

  useEffect(() => {
    if (!moves.length) {
      return;
    }
    onPlyChange?.(selectedPly);
  }, [selectedPly, moves.length, onPlyChange]);

  const current = moves.find((move) => move.ply === selectedPly) ?? moves[0];
  const mistake = current
    ? ["inaccuracy", "mistake", "blunder"].includes(current.classification ?? "")
    : false;
  const explanation = useMoveExplanation(
    current && current.is_user_move && mistake ? current.id : null,
  );

  useEffect(() => {
    setRetry(false);
    setRetryFen(null);
    setRetryFeedback(null);
    setRetryInput("");
  }, [selectedPly]);

  useEffect(() => {
    if (continuing) {
      return;
    }
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) {
        return;
      }
      if (!moves.length) {
        return;
      }
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        setSelectedPly((ply) => Math.max(1, ply - 1));
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        setSelectedPly((ply) => Math.min(moves.length, ply + 1));
      } else if (event.key === "Home") {
        event.preventDefault();
        setSelectedPly(1);
      } else if (event.key === "End") {
        event.preventDefault();
        setSelectedPly(moves.length);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [moves.length, continuing]);

  const fen = current?.fen_after ?? moves[0]?.fen_before ?? START_FEN;
  const baseOrientation = orientationFor(game.data?.user_color);
  const orientation = flipped ? oppositeOrientation(baseOrientation) : baseOrientation;
  const arrows = useMemo(() => {
    if (!current || !mistake) {
      return [];
    }
    return [uciArrow(current.best_uci, "#34d399"), uciArrow(current.uci, "#f87171")].filter(
      (arrow): arrow is [string, string, string] => arrow !== null,
    );
  }, [current, mistake]);

  const positionOver = useMemo(() => {
    try {
      return new Chess(fen).isGameOver();
    } catch {
      return true;
    }
  }, [fen]);
  const sideToMove = useMemo(() => {
    try {
      return new Chess(fen).turn() === "w" ? "white" : "black";
    } catch {
      return "white";
    }
  }, [fen]);
  const evaluation = useEngineEvaluation(!continuing && !positionOver ? fen : null);
  const matchedOpening = useMemo(
    () => matchOpening(game.data?.opening_name, openings.data?.items ?? []),
    [game.data?.opening_name, openings.data?.items],
  );

  if (game.isPending) {
    return <Loading label="Loading game" />;
  }
  if (game.error) {
    return <ErrorBanner message="Could not load this game." onRetry={() => game.refetch()} />;
  }
  if (!game.data || moves.length === 0) {
    return <p className="text-sm text-ink-muted">This game has no analysed moves yet.</p>;
  }

  const whiteWin =
    current?.win_after === null || current?.win_after === undefined
      ? 50
      : game.data.user_color === "white"
        ? current.win_after
        : 100 - current.win_after;
  const focus = current?.tags?.[0]?.tag;
  const boardFen = retry ? (retryFen ?? current?.fen_before ?? fen) : fen;
  const Heading = headingLevel;

  const startRetry = () => {
    if (!current?.best_uci) {
      return;
    }
    setRetry(true);
    setRetryFen(current.fen_before);
    setRetryFeedback(null);
    setRetryInput("");
  };

  const scoreRetry = (uci: string, san: string, board: Chess) => {
    if (!current?.best_uci) {
      return;
    }
    const best = current.best_san ?? current.best_uci;
    const correct = uci === current.best_uci;
    setRetryFen(board.fen());
    setRetryFeedback({
      correct,
      text: correct
        ? `That matches Stockfish's top move (${best}).`
        : `Not the top move: ${san}. Stockfish preferred ${best}.`,
    });
  };

  const tryMove = (from: string, to: string) => {
    if (!current?.best_uci || !retryFen || retryFeedback) {
      return false;
    }
    try {
      const board = new Chess(retryFen);
      const move = board.move({ from, to, promotion: "q" });
      scoreRetry(`${move.from}${move.to}${move.promotion ?? ""}`, move.san, board);
      return true;
    } catch {
      return false;
    }
  };

  const submitRetry = (event: FormEvent) => {
    event.preventDefault();
    const uci = retryInput.trim().toLowerCase();
    if (!current?.best_uci || !retryFen || retryFeedback || uci.length < 4) {
      return;
    }
    try {
      const board = new Chess(retryFen);
      const move = board.move({
        from: uci.slice(0, 2),
        to: uci.slice(2, 4),
        promotion: uci.slice(4, 5) || "q",
      });
      scoreRetry(`${move.from}${move.to}${move.promotion ?? ""}`, move.san, board);
      setRetryInput("");
    } catch {
      setRetryFeedback({
        correct: false,
        text: "That move is not legal in this position.",
      });
    }
  };

  const continueMoves = moves.slice(0, selectedPly).map((move) => ({
    uci: move.uci,
    san: move.san,
    player: "history" as const,
  }));

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          {showDashboardLink ? (
            <Link to={`/u/${username}`} className="text-xs text-accent hover:underline">
              ← Dashboard
            </Link>
          ) : null}
          <Heading className="text-2xl font-bold">
            {game.data.user_color === "white" ? "White" : "Black"} vs{" "}
            {game.data.opponent ?? "Opponent"}
          </Heading>
          <p className="text-sm text-ink-muted">
            {game.data.opening_name ?? "Unknown opening"} · {game.data.time_class} ·{" "}
            <span className="capitalize">{game.data.result}</span>
          </p>
        </div>
        <label className="flex items-center gap-2 text-sm text-ink-muted">
          <input
            type="checkbox"
            checked={onlyMistakes}
            onChange={(event) => setOnlyMistakes(event.target.checked)}
          />
          Only my mistakes
        </label>
      </header>

      {game.data.analysis_depth != null ? (
        <section
          className="grid grid-cols-2 gap-3 sm:grid-cols-5"
          aria-label="Stockfish game analysis"
        >
          {[
            ["Your accuracy", `${game.data.accuracy_user?.toFixed(1) ?? "—"}%`],
            ["Opponent accuracy", `${game.data.accuracy_opponent?.toFixed(1) ?? "—"}%`],
            ["Your ACPL", game.data.acpl_user?.toFixed(1) ?? "—"],
            [
              "Blunders / mistakes / inacc.",
              `${game.data.blunders_user ?? 0} / ${game.data.mistakes_user ?? 0} / ${
                game.data.inaccuracies_user ?? 0
              }`,
            ],
            ["Stockfish depth", String(game.data.analysis_depth)],
          ].map(([label, value]) => (
            <div key={label} className="rounded-xl border border-white/10 p-3">
              <p className="text-[11px] uppercase tracking-wide text-ink-muted">{label}</p>
              <p className="mt-1 text-xl font-bold">{value}</p>
            </div>
          ))}
        </section>
      ) : null}

      <div className="flex flex-wrap items-center gap-2" aria-label="Game actions">
        {matchedOpening ? (
          <Link
            to={`/u/${encodeURIComponent(username)}/openings?opening=${encodeURIComponent(
              matchedOpening.id,
            )}&color=${game.data.user_color}`}
            className="btn-secondary px-3 py-1.5 text-xs"
          >
            Study this opening
          </Link>
        ) : (
          <span
            className="chip border-white/15 text-ink-muted"
            title={
              openings.isPending
                ? "Loading the opening book…"
                : "This opening is not in the curated book yet"
            }
          >
            Study this opening · not in book yet
          </span>
        )}
        <button
          type="button"
          className={
            continuing ? "btn-secondary px-3 py-1.5 text-xs" : "btn-primary px-3 py-1.5 text-xs"
          }
          onClick={() => setContinuing((value) => !value)}
          disabled={!continuing && positionOver}
          title={
            !continuing && positionOver
              ? "This position is already over — step back to continue playing"
              : undefined
          }
        >
          {continuing ? "Exit play mode" : "Continue vs Stockfish"}
        </button>
        {showFullReviewLink ? (
          <Link
            to={`/games/${gameId}?ply=${selectedPly}`}
            className="btn-secondary px-3 py-1.5 text-xs"
          >
            Open full page
          </Link>
        ) : null}
        {game.data.url ? (
          <a
            href={game.data.url}
            target="_blank"
            rel="noreferrer"
            className="text-xs text-accent hover:underline"
          >
            Chess.com ↗
          </a>
        ) : null}
      </div>

      {continuing ? (
        <AnalysisContinuation
          key={`${gameId}:${selectedPly}`}
          initialFen={fen}
          startFen={moves[0]?.fen_before ?? fen}
          initialMoves={continueMoves}
          playerColor={orientationFor(game.data.user_color)}
          username={username}
          selectedPly={selectedPly}
          totalMoves={moves.length}
          onExit={() => setContinuing(false)}
        />
      ) : (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
          <section className="space-y-4">
            <Board
              fen={boardFen}
              orientation={orientation}
              arrows={retry ? [] : arrows}
              highlight={
                retry ? null : current ? [current.uci.slice(0, 2), current.uci.slice(2, 4)] : null
              }
              interactive={retry && !retryFeedback}
              onMove={retry ? tryMove : undefined}
              onFlip={() => setFlipped((value) => !value)}
              label={retry ? "Practice board" : `Position after move ${current?.ply ?? 0}`}
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex gap-1">
                <button
                  type="button"
                  className="btn-secondary"
                  aria-label="First move"
                  onClick={() => setSelectedPly(1)}
                >
                  ⏮
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  aria-label="Previous move"
                  onClick={() => setSelectedPly((ply) => Math.max(1, ply - 1))}
                >
                  ←
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  aria-label="Next move"
                  onClick={() => setSelectedPly((ply) => Math.min(moves.length, ply + 1))}
                >
                  →
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  aria-label="Last move"
                  onClick={() => setSelectedPly(moves.length)}
                >
                  ⏭
                </button>
              </div>
              <div className="text-sm text-ink-muted">
                Ply {current?.ply} / {moves.length} · {current?.phase}
              </div>
            </div>
            <EvalBar winPct={whiteWin} />
            <div className="card">
              <h2 className="text-sm font-semibold">Winning chances</h2>
              <EvalGraph moves={moves} selectedPly={selectedPly} onSelect={setSelectedPly} />
              <p className="text-xs text-ink-muted">
                Click the graph or use ←/→, Home and End to navigate. Red markers are mistakes.
              </p>
            </div>
          </section>

          <aside className="space-y-4">
            <div className="card max-h-[360px] overflow-y-auto">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Moves</h2>
                {current ? (
                  <ClassificationBadge classification={current.classification} showLabel />
                ) : null}
              </div>
              <div className="mt-2">
                <MoveList
                  moves={moves}
                  selectedPly={selectedPly}
                  onSelect={setSelectedPly}
                  onlyMistakes={onlyMistakes}
                />
              </div>
            </div>

            {current ? (
              <div className="card">
                <div className="flex flex-wrap items-center gap-1">
                  {current.tags?.map((tag) => (
                    <TagChip key={`${tag.tag}-${tag.role}`} tag={tag.tag} title={tag.role} />
                  ))}
                  {current.clock_ms_after !== null && current.clock_ms_after !== undefined ? (
                    <span className="chip">
                      clock {(current.clock_ms_after / 1000).toFixed(0)}s
                    </span>
                  ) : null}
                  {current.time_spent_ms ? (
                    <span className="chip">{(current.time_spent_ms / 1000).toFixed(1)}s spent</span>
                  ) : null}
                </div>
              </div>
            ) : null}

            <div className="card">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold">Stockfish lines</h2>
                {evaluation.data ? (
                  <span className="chip">depth {evaluation.data.depth}</span>
                ) : null}
              </div>
              {positionOver ? (
                <p className="mt-2 text-sm text-ink-muted">This position is already over.</p>
              ) : evaluation.isPending ? (
                <p className="mt-2 text-sm text-ink-muted">Checking Stockfish…</p>
              ) : evaluation.error ? (
                <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-danger">
                  <span>Could not load Stockfish lines.</span>
                  <button
                    type="button"
                    className="btn-secondary text-xs"
                    onClick={() => void evaluation.refetch()}
                  >
                    Retry
                  </button>
                </div>
              ) : evaluation.data?.lines.length ? (
                <ol className="mt-2 space-y-1 text-sm">
                  {evaluation.data.lines.slice(0, 3).map((line) => (
                    <li key={line.uci} className="flex items-center justify-between gap-2">
                      <span>
                        <span className="mr-2 text-xs text-ink-muted">{line.rank}.</span>
                        <span className="font-medium">{line.san}</span>
                      </span>
                      <span className="font-mono text-xs text-ink-muted">
                        {formatEngineScore(line.score, sideToMove)}
                      </span>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="mt-2 text-sm text-ink-muted">No engine lines available.</p>
              )}
              {!positionOver ? (
                <p className="mt-2 text-[11px] text-ink-muted">
                  Full-strength Stockfish for the position on the board. Scores are from the side to
                  move&apos;s point of view.
                </p>
              ) : null}
            </div>

            <div className="card" aria-live="polite">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold">Coach</h2>
                {explanation.data?.used_fallback ? (
                  <span className="chip border-warning/40 text-warning">fallback</span>
                ) : null}
              </div>
              {explanation.isPending ? (
                <p className="mt-2 text-sm text-ink-muted">Loading explanation…</p>
              ) : explanation.error ? (
                <p className="mt-2 text-sm text-danger">Could not load the explanation.</p>
              ) : explanation.data ? (
                <div className="mt-2 space-y-2 text-sm">
                  <h3 className="font-medium text-accent">{explanation.data.headline}</h3>
                  <p>{explanation.data.what_happened}</p>
                  <p className="text-ink-muted">{explanation.data.what_was_better}</p>
                  <p className="italic text-ink-muted">{explanation.data.lesson}</p>
                  <Link
                    to={`/u/${username}/drills${focus ? `?focus=${encodeURIComponent(focus)}` : ""}`}
                    className="btn-secondary mt-1 text-xs"
                  >
                    Drill this motif
                  </Link>
                </div>
              ) : (
                <p className="mt-2 text-sm text-ink-muted">
                  Select one of your mistakes or blunders to see why it was costly.
                </p>
              )}

              {current.is_user_move && mistake && current.best_uci ? (
                <div className="mt-4 border-t border-white/10 pt-3">
                  {retry ? (
                    <div className="space-y-2">
                      <h3 className="text-sm font-semibold">Replay this decision</h3>
                      <p className="text-xs text-ink-muted">
                        Find a better move from this exact position. The board now starts before{" "}
                        {current.san}.
                      </p>
                      <form className="flex gap-2" onSubmit={submitRetry}>
                        <label htmlFor="retry-input" className="sr-only">
                          Try a move in UCI notation
                        </label>
                        <input
                          id="retry-input"
                          value={retryInput}
                          onChange={(event) => setRetryInput(event.target.value)}
                          placeholder="e2e4"
                          className="w-full rounded-lg border border-white/15 bg-surface px-3 py-1.5 text-sm"
                          disabled={Boolean(retryFeedback)}
                        />
                        <button
                          type="submit"
                          className="btn-primary text-xs"
                          disabled={Boolean(retryFeedback)}
                        >
                          Try move
                        </button>
                      </form>
                      {retryFeedback ? (
                        <p
                          role="status"
                          className={`rounded-lg border p-2 text-sm ${
                            retryFeedback.correct
                              ? "border-success/40 bg-success/10 text-success"
                              : "border-danger/40 bg-danger/10 text-danger"
                          }`}
                        >
                          {retryFeedback.text}
                        </p>
                      ) : null}
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          className="btn-secondary text-xs"
                          onClick={startRetry}
                        >
                          Try again
                        </button>
                        <button
                          type="button"
                          className="btn-secondary text-xs"
                          onClick={() => setRetry(false)}
                        >
                          Exit practice
                        </button>
                      </div>
                    </div>
                  ) : (
                    <button type="button" className="btn-primary text-xs" onClick={startRetry}>
                      Try this position again
                    </button>
                  )}
                </div>
              ) : null}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
