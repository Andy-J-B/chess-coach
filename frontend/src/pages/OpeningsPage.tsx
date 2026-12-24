import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import type { OpeningColor } from "@/api/client";
import { useOpenings } from "@/api/queries";
import { ErrorBanner } from "@/components/ErrorBanner";
import { Loading } from "@/components/Loading";
import { OpeningTrainer } from "@/components/OpeningTrainer";

const COLORS: OpeningColor[] = ["white", "black"];

export function OpeningsPage() {
  const { username = "demo" } = useParams();
  const [searchParams] = useSearchParams();
  const openings = useOpenings();
  const openingParam = searchParams.get("opening");
  const colorParam = searchParams.get("color");
  const [selectedId, setSelectedId] = useState<string | null>(openingParam);
  const [playerColor, setPlayerColor] = useState<OpeningColor>(
    colorParam === "black" ? "black" : "white",
  );
  const items = openings.data?.items ?? [];
  const selected = items.find((item) => item.id === selectedId) ?? items[0] ?? null;

  useEffect(() => {
    if (openingParam) {
      setSelectedId(openingParam);
    }
  }, [openingParam]);

  useEffect(() => {
    if (colorParam) {
      setPlayerColor(colorParam === "black" ? "black" : "white");
    }
  }, [colorParam]);

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <Link to={`/u/${username}`} className="text-xs text-accent hover:underline">
            ← Dashboard
          </Link>
          <p className="text-xs uppercase tracking-[0.2em] text-accent">Theory trainer</p>
          <h1 className="text-2xl font-bold">Openings</h1>
          <p className="text-sm text-ink-muted">
            Choose a curated opening, play only book moves against the coach, and restart for a
            different branch when one is available.
          </p>
        </div>
        <div className="flex flex-wrap gap-1" role="tablist" aria-label="Play as">
          {COLORS.map((color) => (
            <button
              key={color}
              type="button"
              role="tab"
              aria-selected={playerColor === color}
              onClick={() => setPlayerColor(color)}
              className={`rounded-lg px-3 py-1.5 text-sm capitalize ${
                playerColor === color
                  ? "bg-accent text-black"
                  : "border border-white/15 text-ink-muted"
              }`}
            >
              {color}
            </button>
          ))}
        </div>
      </header>

      {openings.isPending ? (
        <Loading label="Loading openings" />
      ) : openings.error ? (
        <ErrorBanner
          message="Could not load the opening book."
          onRetry={() => openings.refetch()}
        />
      ) : items.length === 0 ? (
        <div className="card text-center">
          <h2 className="text-lg font-semibold">No openings available</h2>
          <p className="mt-2 text-sm text-ink-muted">
            The curated opening book is empty. Add lines to start practising.
          </p>
        </div>
      ) : (
        <>
          <section aria-labelledby="openings-catalog-heading">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="openings-catalog-heading" className="text-sm font-semibold">
                Curated openings
              </h2>
              <span className="text-xs text-ink-muted">{items.length} openings</span>
            </div>
            <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {items.map((opening) => {
                const active = selected?.id === opening.id;
                return (
                  <button
                    key={opening.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSelectedId(opening.id)}
                    className={`rounded-2xl border p-4 text-left transition ${
                      active
                        ? "border-accent/60 bg-accent/10"
                        : "border-white/10 bg-surface-muted/40 hover:border-white/25 hover:bg-white/5"
                    }`}
                  >
                    <span className="flex items-center justify-between gap-2">
                      <span className="chip">{opening.eco}</span>
                      <span className="text-[11px] text-ink-muted">
                        {opening.line_count} line{opening.line_count === 1 ? "" : "s"}
                      </span>
                    </span>
                    <span className="mt-2 block font-semibold">{opening.name}</span>
                    <span className="mt-1 block text-xs text-ink-muted">{opening.summary}</span>
                    <span className="mt-2 block text-[11px] text-ink-muted">
                      {opening.variations.slice(0, 3).join(" · ")}
                      {opening.variations.length > 3 ? " · …" : ""}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>

          {selected ? (
            <OpeningTrainer
              key={`${selected.id}:${playerColor}`}
              opening={selected}
              playerColor={playerColor}
              username={username}
            />
          ) : null}
        </>
      )}
    </div>
  );
}
