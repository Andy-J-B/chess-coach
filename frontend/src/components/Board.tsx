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
  onMove?: (from: string, to: string) => boolean;
  /** When provided, render a control that lets the player flip the board. */
  onFlip?: () => void;
  label?: string;
};

const HIGHLIGHT = { backgroundColor: "rgb(52 211 153 / 0.35)" };

export function Board({
  fen,
  orientation,
  arrows = [],
  highlight = null,
  interactive = false,
  onMove,
  onFlip,
  label = "Chess board",
}: BoardProps) {
  const customSquareStyles = highlight
    ? { [highlight[0]]: HIGHLIGHT, [highlight[1]]: HIGHLIGHT }
    : undefined;

  return (
    <div className="mx-auto w-full max-w-[520px] space-y-2">
      <div role="img" aria-label={label}>
        <Chessboard
          position={fen}
          boardOrientation={orientation}
          arePiecesDraggable={interactive}
          areArrowsAllowed={false}
          customArrows={arrows as Arrow[]}
          customSquareStyles={customSquareStyles}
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
      {onFlip ? (
        <div className="flex items-center justify-end">
          <button
            type="button"
            className="btn-secondary px-2 py-1 text-xs"
            onClick={onFlip}
            aria-label="Flip board"
          >
            ⇄ Flip board
          </button>
        </div>
      ) : null}
    </div>
  );
}
