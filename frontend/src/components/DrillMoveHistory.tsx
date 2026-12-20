import { useMemo } from "react";

type MoveRow = {
  number: number;
  white?: { index: number; san: string };
  black?: { index: number; san: string };
};

function moveRows(startFen: string, sans: string[]): MoveRow[] {
  const [, turn = "w", , , , fullmove = "1"] = startFen.split(" ");
  let whiteToMove = turn !== "b";
  let number = Number(fullmove) || 1;
  const rows: MoveRow[] = [];
  sans.forEach((san, index) => {
    let row = rows[rows.length - 1];
    if (!row || row.number !== number) {
      row = { number };
      rows.push(row);
    }
    if (whiteToMove) {
      row.white = { index, san };
    } else {
      row.black = { index, san };
    }
    if (!whiteToMove) {
      number += 1;
    }
    whiteToMove = !whiteToMove;
  });
  return rows;
}

export function DrillMoveHistory({
  startFen,
  sans,
  currentIndex,
  pastMoves,
  onSelect,
  sourceLabel,
  description,
}: {
  startFen: string;
  sans: string[];
  currentIndex: number;
  pastMoves: number;
  onSelect: (index: number) => void;
  sourceLabel?: string | null;
  description?: string;
}) {
  const rows = useMemo(() => moveRows(startFen, sans), [startFen, sans]);
  if (!sans.length && pastMoves === 0) {
    return null;
  }

  const moveButton = (cell: { index: number; san: string }, prefix: string) => (
    <button
      type="button"
      onClick={() => onSelect(cell.index + 1)}
      aria-current={currentIndex === cell.index + 1 ? "true" : undefined}
      className={`rounded px-2 py-1 text-left hover:bg-white/5 ${
        currentIndex === cell.index + 1 ? "bg-accent/15 text-accent" : ""
      }`}
    >
      {prefix} {cell.san}
    </button>
  );

  return (
    <div className="card">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">Move history</h2>
        {sourceLabel ? <span className="text-xs text-ink-muted">{sourceLabel}</span> : null}
      </div>
      <p className="mt-1 text-xs text-ink-muted">
        {description ??
          (pastMoves > 0
            ? "Moves from your game lead up to the drill position. Click any move or step back to see how you got here."
            : "Step back through your moves from this drill.")}
      </p>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-sm">
          <caption className="sr-only">Move history</caption>
          <thead className="text-left text-xs uppercase tracking-wide text-ink-muted">
            <tr>
              <th scope="col" className="w-10 py-1">
                #
              </th>
              <th scope="col" className="py-1">
                White
              </th>
              <th scope="col" className="py-1">
                Black
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.number} className="border-t border-white/5">
                <th scope="row" className="py-1 text-left font-normal text-ink-muted">
                  {row.number}.
                </th>
                <td className="py-1">
                  {row.white ? moveButton(row.white, `${row.number}.`) : null}
                </td>
                <td className="py-1">
                  {row.black ? moveButton(row.black, `${row.number}...`) : null}
                </td>
              </tr>
            ))}
            {pastMoves > 0 ? (
              <tr className="border-t border-white/5">
                <th scope="row" className="py-1 text-left font-normal text-ink-muted">
                  ·
                </th>
                <td colSpan={2} className="py-1">
                  <button
                    type="button"
                    onClick={() => onSelect(pastMoves)}
                    aria-current={currentIndex === pastMoves ? "true" : undefined}
                    className={`rounded px-2 py-1 text-xs font-medium hover:bg-white/5 ${
                      currentIndex === pastMoves ? "bg-accent/15 text-accent" : ""
                    }`}
                  >
                    Drill position
                  </button>
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}
