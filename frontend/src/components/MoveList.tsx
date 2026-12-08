import type { MoveOut } from "@/api/client";
import { ClassificationBadge } from "./ClassificationBadge";

function formatClock(ms: number | null | undefined): string | null {
  if (ms === null || ms === undefined) {
    return null;
  }
  const total = Math.max(0, Math.round(ms / 1000));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function MoveCell({
  move,
  selectedPly,
  onSelect,
}: {
  move: MoveOut;
  selectedPly: number | null;
  onSelect: (ply: number) => void;
}) {
  const clock = formatClock(move.clock_ms_after);
  return (
    <button
      type="button"
      onClick={() => onSelect(move.ply)}
      aria-current={selectedPly === move.ply ? "true" : undefined}
      className={`inline-flex items-center gap-2 rounded px-2 py-1 hover:bg-white/5 ${
        selectedPly === move.ply ? "bg-accent/15 text-accent" : ""
      }`}
    >
      <span>{move.san}</span>
      <ClassificationBadge classification={move.classification} />
      {clock ? (
        <span className="text-[10px] text-ink-muted" title="Clock after the move">
          {clock}
        </span>
      ) : null}
    </button>
  );
}

export function MoveList({
  moves,
  selectedPly,
  onSelect,
  onlyMistakes = false,
}: {
  moves: MoveOut[];
  selectedPly: number | null;
  onSelect: (ply: number) => void;
  onlyMistakes?: boolean;
}) {
  const visible = onlyMistakes
    ? moves.filter((move) =>
        ["inaccuracy", "mistake", "blunder"].includes(move.classification ?? ""),
      )
    : moves;
  const rows: Array<{ number: number; white?: MoveOut; black?: MoveOut }> = [];
  for (const move of visible) {
    const number = Math.ceil(move.ply / 2);
    let row = rows.find((item) => item.number === number);
    if (!row) {
      row = { number };
      rows.push(row);
    }
    if (move.color === "white") {
      row.white = move;
    } else {
      row.black = move;
    }
  }

  if (visible.length === 0) {
    return <p className="text-sm text-ink-muted">No moves match this filter.</p>;
  }

  return (
    <table className="w-full text-sm">
      <caption className="sr-only">Move list</caption>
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
            {[row.white, row.black].map((move, index) =>
              move ? (
                <td key={move.id} className="py-1">
                  <MoveCell move={move} selectedPly={selectedPly} onSelect={onSelect} />
                </td>
              ) : (
                <td key={`${row.number}-${index}`} className="py-1" />
              ),
            )}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
