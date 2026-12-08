import { useMemo } from "react";
import {
  Line,
  LineChart,
  ReferenceArea,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MoveOut } from "@/api/client";

type ChartState = { activeLabel?: string | number };

const PHASE_FILL: Record<string, string> = {
  opening: "#34d399",
  middlegame: "#60a5fa",
  endgame: "#f59e0b",
};

export function EvalGraph({
  moves,
  selectedPly,
  onSelect,
}: {
  moves: MoveOut[];
  selectedPly: number | null;
  onSelect: (ply: number) => void;
}) {
  const data = moves.map((move) => ({
    ply: move.ply,
    win: Math.round(move.win_before ?? 50),
    classification: move.classification,
  }));

  const bands = useMemo(() => {
    const result: Array<{ phase: string; from: number; to: number }> = [];
    for (const move of moves) {
      const phase = move.phase ?? "middlegame";
      const last = result[result.length - 1];
      if (last && last.phase === phase) {
        last.to = move.ply;
      } else {
        result.push({ phase, from: move.ply, to: move.ply });
      }
    }
    return result;
  }, [moves]);

  return (
    <div className="h-48 w-full" aria-label="Winning chances over the game">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart
          data={data}
          margin={{ top: 8, right: 8, bottom: 0, left: -20 }}
          onClick={(state) => {
            const label = (state as ChartState | undefined)?.activeLabel;
            const ply = Number(label);
            if (Number.isFinite(ply) && ply > 0) {
              onSelect(ply);
            }
          }}
        >
          {bands.map((band) => (
            <ReferenceArea
              key={`${band.phase}-${band.from}`}
              x1={band.from}
              x2={band.to}
              fill={PHASE_FILL[band.phase] ?? "#a1a1aa"}
              fillOpacity={0.06}
              stroke="none"
            />
          ))}
          <XAxis dataKey="ply" tick={{ fontSize: 11 }} stroke="currentColor" opacity={0.5} />
          <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} stroke="currentColor" opacity={0.5} />
          <Tooltip
            formatter={(value) => [`${value}%`, "Win chances"]}
            labelFormatter={(label) => `Ply ${label}`}
          />
          <ReferenceLine y={50} stroke="currentColor" strokeDasharray="4 4" opacity={0.3} />
          <Line type="monotone" dataKey="win" stroke="#34d399" strokeWidth={2} dot={false} />
          {data
            .filter(
              (point) => point.classification === "blunder" || point.classification === "mistake",
            )
            .map((point) => (
              <ReferenceDot
                key={point.ply}
                x={point.ply}
                y={point.win}
                r={5}
                fill={point.classification === "blunder" ? "#f87171" : "#fbbf24"}
                stroke="none"
              />
            ))}
          {selectedPly ? <ReferenceLine x={selectedPly} stroke="#34d399" strokeWidth={2} /> : null}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
