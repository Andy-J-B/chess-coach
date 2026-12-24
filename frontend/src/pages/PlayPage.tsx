import { useEffect, useState } from "react";
import { Chess } from "chess.js";
import { Link, useParams } from "react-router-dom";
import { usePlayRatings } from "@/api/queries";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Loading } from "@/components/Loading";
import { PlayVsStockfish } from "@/components/PlayVsStockfish";
import {
  clampTarget,
  labelForTimeClass,
  loadOpponentPreference,
  MAX_TARGET_ELO,
  MIN_TARGET_ELO,
  newGameSeed,
  resolveOpponent,
  saveOpponentPreference,
  TIME_CLASSES,
  type OpponentPreference,
  type OpponentSource,
  type PlayerColorPreference,
} from "@/lib/opponent";

const START_FEN = new Chess().fen();
const OFFSETS = [-200, -100, 0, 100, 200, 300, 400];

type ActiveGame = {
  key: string;
  seed: string;
  targetElo: number;
  basisLabel: string;
  color: PlayerColorPreference;
};

function parseSource(value: string): OpponentSource {
  if (value === "latest" || value === "custom") {
    return value;
  }
  const match = TIME_CLASSES.find((timeClass) => timeClass === value);
  return match ?? "latest";
}

export function PlayPage() {
  const { username = "demo" } = useParams();
  const ratings = usePlayRatings(username);
  const [preference, setPreference] = useState<OpponentPreference>(() =>
    loadOpponentPreference(username),
  );
  const [customText, setCustomText] = useState(() => String(preference.customTarget));
  const [activeGame, setActiveGame] = useState<ActiveGame | null>(null);

  useEffect(() => {
    const loaded = loadOpponentPreference(username);
    setPreference(loaded);
    setCustomText(String(loaded.customTarget));
    setActiveGame(null);
  }, [username]);

  const updatePreference = (next: OpponentPreference) => {
    setPreference(next);
    saveOpponentPreference(username, next);
  };

  const resolved =
    preference.source === "custom" || ratings.data
      ? resolveOpponent(preference, ratings.data ?? { latest_rated: null, by_time_class: [] })
      : null;
  const target = resolved?.targetElo ?? null;
  const loadingRatings = preference.source !== "custom" && ratings.isPending;

  const changeSource = (source: OpponentSource) => {
    updatePreference({ ...preference, source });
  };

  const changeCustomTarget = (text: string) => {
    setCustomText(text);
    if (text.trim() === "") {
      return;
    }
    const value = Number(text);
    if (Number.isFinite(value)) {
      updatePreference({ ...preference, customTarget: clampTarget(value) });
    }
  };

  const normalizeCustomText = () => {
    setCustomText(String(preference.customTarget));
  };

  const startGame = () => {
    if (target === null) {
      return;
    }
    const seed = newGameSeed();
    setActiveGame({
      key: seed,
      seed,
      targetElo: target,
      basisLabel: resolved?.basisLabel ?? "Custom target",
      color: preference.color,
    });
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <Link to={`/u/${username}`} className="text-xs text-accent hover:underline">
            ← Dashboard
          </Link>
          <p className="text-xs uppercase tracking-[0.2em] text-accent">Approximate strength</p>
          <h1 className="text-2xl font-bold">Play</h1>
          <p className="text-sm text-ink-muted">
            Play full games against an opponent set near your synced rating. Analysis stays at
            full-strength Stockfish.
          </p>
        </div>
        {activeGame ? (
          <button type="button" className="btn-secondary" onClick={() => setActiveGame(null)}>
            New game setup
          </button>
        ) : null}
      </header>

      {activeGame ? (
        <section className="space-y-4" aria-label="Active game">
          <div className="card flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-semibold">Opponent: Approx. {activeGame.targetElo}</p>
              <p className="text-xs text-ink-muted">
                {activeGame.basisLabel} · You play {activeGame.color}
              </p>
            </div>
            <p className="text-xs text-ink-muted">
              Opponent strength changes only the AI&apos;s moves. Top plays and move ratings use
              full-strength Stockfish.
            </p>
          </div>
          <PlayVsStockfish
            key={activeGame.key}
            initialFen={START_FEN}
            playerColor={activeGame.color}
            opponent={{ targetElo: activeGame.targetElo, seed: activeGame.seed }}
            label="Play vs AI board"
            onExit={() => setActiveGame(null)}
            exitLabel="New game setup"
          />
        </section>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
          <section className="card space-y-5" aria-labelledby="new-game-heading">
            <div>
              <h2 id="new-game-heading" className="text-lg font-semibold">
                New game
              </h2>
              <p className="mt-1 text-xs text-ink-muted">
                Start from the standard position. Games are not saved; refreshing or leaving the
                page ends the current game.
              </p>
            </div>

            <fieldset>
              <legend className="text-sm font-medium">Play as</legend>
              <div className="mt-2 flex gap-2">
                {(["white", "black"] as const).map((color) => (
                  <button
                    key={color}
                    type="button"
                    aria-pressed={preference.color === color}
                    onClick={() => updatePreference({ ...preference, color })}
                    className={`rounded-lg px-4 py-2 text-sm capitalize ${
                      preference.color === color
                        ? "bg-accent text-black"
                        : "border border-white/15 text-ink-muted"
                    }`}
                  >
                    {color}
                  </button>
                ))}
              </div>
            </fieldset>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block text-sm">
                <span className="font-medium">Opponent strength</span>
                <select
                  aria-label="Opponent strength source"
                  className="mt-2 w-full rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm"
                  value={preference.source}
                  onChange={(event) => changeSource(parseSource(event.target.value))}
                >
                  <option value="latest">Latest rated game (default)</option>
                  {TIME_CLASSES.map((timeClass) => (
                    <option key={timeClass} value={timeClass}>
                      Latest {labelForTimeClass(timeClass)} rating
                    </option>
                  ))}
                  <option value="custom">Custom target</option>
                </select>
              </label>

              {preference.source === "custom" ? (
                <label className="block text-sm">
                  <span className="font-medium">Approximate rating</span>
                  <input
                    aria-label="Approximate opponent rating"
                    type="number"
                    min={MIN_TARGET_ELO}
                    max={MAX_TARGET_ELO}
                    step={50}
                    value={customText}
                    onChange={(event) => changeCustomTarget(event.target.value)}
                    onBlur={normalizeCustomText}
                    className="mt-2 w-full rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm"
                  />
                </label>
              ) : (
                <label className="block text-sm">
                  <span className="font-medium">Adjustment</span>
                  <select
                    aria-label="Rating adjustment"
                    className="mt-2 w-full rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm"
                    value={preference.offset}
                    onChange={(event) =>
                      updatePreference({ ...preference, offset: Number(event.target.value) })
                    }
                  >
                    {OFFSETS.map((offset) => (
                      <option key={offset} value={offset}>
                        {offset > 0 ? `+${offset}` : offset}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>

            <div
              className="rounded-xl border border-white/10 bg-surface-muted/40 p-4"
              aria-live="polite"
            >
              {loadingRatings ? (
                <p className="text-sm text-ink-muted">Look up your synced rating…</p>
              ) : ratings.error && preference.source !== "custom" ? (
                <p className="text-sm text-danger">
                  Could not load synced ratings. Choose a custom target to start.
                </p>
              ) : target !== null ? (
                <>
                  <p className="text-2xl font-bold">Approx. {target}</p>
                  <p className="mt-1 text-xs text-ink-muted">{resolved?.basisLabel}</p>
                  {resolved?.clamped ? (
                    <p className="mt-1 text-xs text-ink-muted">
                      Limited to {MIN_TARGET_ELO}–{MAX_TARGET_ELO}.
                    </p>
                  ) : null}
                </>
              ) : (
                <div>
                  <p className="text-sm font-medium">No synced rating for this choice</p>
                  <p className="mt-1 text-xs text-ink-muted">
                    Sync a rated game or choose a custom target.
                  </p>
                </div>
              )}
              <p className="mt-3 text-xs text-ink-muted">
                Approximate playing strength. The opponent does not reproduce a person&apos;s style
                or timed-game mistakes. Best moves and ratings below always use full-strength
                Stockfish.
              </p>
            </div>

            <button
              type="button"
              className="btn-primary"
              onClick={startGame}
              disabled={target === null || loadingRatings}
            >
              Start game
            </button>
          </section>

          <aside className="space-y-4">
            <div className="card">
              <h2 className="text-sm font-semibold">Your synced ratings</h2>
              {ratings.isPending ? (
                <Loading label="Loading ratings" />
              ) : ratings.error ? (
                <ErrorBanner
                  message="Could not load synced ratings."
                  onRetry={() => ratings.refetch()}
                />
              ) : ratings.data?.by_time_class.length ? (
                <ul className="mt-3 space-y-2 text-sm">
                  {ratings.data.by_time_class.map((item) => (
                    <li key={item.time_class} className="flex items-center justify-between gap-2">
                      <span className="capitalize text-ink-muted">{item.time_class}</span>
                      <span className="font-semibold">{item.rating}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-xs text-ink-muted">
                  No rated games are synced yet. Use a custom target, or sync games to unlock
                  automatic strength choices.
                </p>
              )}
            </div>
            <div className="card text-xs text-ink-muted">
              <h2 className="text-sm font-semibold text-ink">How this works</h2>
              <p className="mt-2">
                The engine evaluates legal candidate moves. Your chosen strength controls how often
                it accepts a weaker candidate. The final move is checked for legality by
                deterministic chess code.
              </p>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
