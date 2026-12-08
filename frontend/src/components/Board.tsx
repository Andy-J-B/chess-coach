import { Chessboard } from "react-chessboard";
import type { Arrow, Square } from "react-chessboard/dist/chessboard/types";

type BoardProps = {
  fen: string;
  orientation: "white" | "black";
  arrows?: Array<[string, string, string?]>;
  /** Squares of the last played move, highlighted with a translucent overlay. */
  highlight?: [string, string] | null;
  interactive?: boolean;
  onMove?: (from: string, to: string) => boolean;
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
  label = "Chess board",
}: BoardProps) {
  const customSquareStyles = highlight
    ? { [highlight[0]]: HIGHLIGHT, [highlight[1]]: HIGHLIGHT }
    : undefined;

  return (
    <div role="img" aria-label={label} className="mx-auto w-full max-w-[520px]">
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
        customBoardStyle={{ borderRadius: "12px", boxShadow: "0 12px 30px rgb(0 0 0 / 0.25)" }}
        customDarkSquareStyle={{ backgroundColor: "#4a5568" }}
        customLightSquareStyle={{ backgroundColor: "#d8dee9" }}
      />
    </div>
  );
}
