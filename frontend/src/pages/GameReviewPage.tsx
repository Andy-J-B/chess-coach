import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Chess } from "chess.js";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useGame, useMoveExplanation } from "@/api/queries";
import { Board } from "@/components/Board";
import { ClassificationBadge } from "@/components/ClassificationBadge";
import { ErrorBanner } from "@/components/ErrorBanner";
import { EvalBar } from "@/components/EvalBar";
import { EvalGraph } from "@/components/EvalGraph";
import { Loading } from "@/components/Loading";
import { MoveList } from "@/components/MoveList";
import { TagChip } from "@/components/TagChip";
import { orientationFor, oppositeOrientation } from "@/lib/board";

function uciArrow(uci: string | null | undefined, color: string): [string, string, string] | null {
  if (!uci || uci.length < 4) {
    return null;
  }
  return [uci.slice(0, 2), uci.slice(2, 4), color];
}

export function GameReviewPage() {
  const { id = "" } = useParams();
  const gameId = Number(id);
  const [searchParams] = useSearchParams();
  const requestedPly = Number(searchParams.get("ply") ?? "");
  const game = useGame(gameId);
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

  const moves = game.data?.moves ?? [];

  useEffect(() => {
    setFlipped(false);
    if (!moves.length) {
      return;
    }
    setSelectedPly(
      Number.isFinite(requestedPly) && requestedPly >= 1 ? Math.min(moves.length, requestedPly) : 1,
    );
  }, [gameId, moves.length, requestedPly]);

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
  }, [moves.length]);

  const fen = current?.fen_after ?? moves[0]?.fen_before ?? "start";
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
  const username = localStorage.getItem("chess-helper-username") ?? "demo";
  const focus = current?.tags?.[0]?.tag;
  const boardFen = retry ? (retryFen ?? current?.fen_before ?? fen) : fen;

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

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link to={`/u/${username}`} className="text-xs text-accent hover:underline">
            ← Dashboard
          </Link>
          <h1 className="text-2xl font-bold">
            {game.data.user_color === "white" ? "White" : "Black"} vs{" "}
            {game.data.opponent ?? "Opponent"}
          </h1>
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

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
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
                  <span className="chip">clock {(current.clock_ms_after / 1000).toFixed(0)}s</span>
                ) : null}
                {current.time_spent_ms ? (
                  <span className="chip">{(current.time_spent_ms / 1000).toFixed(1)}s spent</span>
                ) : null}
              </div>
            </div>
          ) : null}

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
                      <button type="button" className="btn-secondary text-xs" onClick={startRetry}>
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
    </div>
  );
}
