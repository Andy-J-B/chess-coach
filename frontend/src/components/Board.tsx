import { useEffect, useMemo, useState } from "react";
import { Chessboard } from "react-chessboard";
import type { Arrow, Square } from "react-chessboard/dist/chessboard/types";
import type { Orientation } from "@/lib/board";

type BoardProps = {
  fen: string;
  orientation: Orientation;
  arrows?: Array<[string, string, string?]>;
  /** Squares of the last played move, highlighted with a translucent overlay. */
  highlight?: [string, string] | null;
  interactive?: boolean;
  /** Time in milliseconds for pieces to slide when the position changes. */
  animationDuration?: number;
  onMove?: (from: string, to: string) => boolean;
  /** When provided, render a control that lets the player flip the board. */
  onFlip?: () => void;
  label?: string;
};

const NO_ARROWS: Array<[string, string, string?]> = [];
const HIGHLIGHT = { backgroundColor: "rgb(52 211 153 / 0.35)" };
const MARK = { backgroundColor: "rgb(239 68 68 / 0.45)" };

export function Board({
  fen,
  orientation,
  arrows = NO_ARROWS,
  highlight = null,
  interactive = false,
  animationDuration = 300,
  onMove,
  onFlip,
  label = "Chess board",
}: BoardProps) {
  const [markedSquares, setMarkedSquares] = useState<Set<string>>(() => new Set());

  // Annotations belong to the position they were drawn on.
  useEffect(() => {
    setMarkedSquares(new Set());
  }, [fen]);

  // react-chessboard clears user-drawn arrows whenever `customArrows` changes,
  // so keep the reference stable until the engine arrows or position change.
  const arrowSignature = arrows.map(([from, to, color]) => `${from}${to}${color ?? ""}`).join("|");
  const customArrows = useMemo(
    () => arrows.map(([from, to, color]) => [from, to, color] as Arrow),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- signature tracks arrow content
    [arrowSignature, fen],
  );

  const customSquareStyles = useMemo(() => {
    const styles: Record<string, Record<string, string>> = {};
    if (highlight) {
      styles[highlight[0]] = HIGHLIGHT;
      styles[highlight[1]] = HIGHLIGHT;
    }
    for (const square of markedSquares) {
      styles[square] = MARK;
    }
    return Object.keys(styles).length ? styles : undefined;
  }, [highlight, markedSquares]);

  const toggleMark = (square: string) => {
    setMarkedSquares((current) => {
      const next = new Set(current);
      if (next.has(square)) {
        next.delete(square);
      } else {
        next.add(square);
      }
      return next;
    });
  };

  return (
    <div className="mx-auto w-full max-w-[520px] space-y-2">
      <div role="img" aria-label={label}>
        <Chessboard
          position={fen}
          boardOrientation={orientation}
          animationDuration={animationDuration}
          arePiecesDraggable={interactive}
          areArrowsAllowed
          customArrows={customArrows}
          customSquareStyles={customSquareStyles}
          onSquareClick={() => setMarkedSquares(new Set())}
          onSquareRightClick={(square: Square) => toggleMark(String(square))}
          onPieceDrop={(from: Square, to: Square) =>
            onMove ? onMove(String(from), String(to)) : false
          }
          customBoardStyle={{
            borderRadius: "12px",
            boxShadow: "0 12px 30px rgb(0 0 0 / 0.25)",
          }}
          customDarkSquareStyle={{ backgroundColor: "#4a5568" }}
          customLightSquareStyle={{ backgroundColor: "#d8dee9" }}
        />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-[11px] text-ink-muted">
          Right-drag to draw arrows, right-click a square to highlight.
        </p>
        {onFlip ? (
          <button
            type="button"
            className="btn-secondary px-2 py-1 text-xs"
            onClick={onFlip}
            aria-label="Flip board"
          >
            ⇄ Flip board
          </button>
        ) : null}
      </div>
    </div>
  );
}
