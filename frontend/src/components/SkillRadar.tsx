import {
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
} from "recharts";
import type { SkillDimensionScore } from "@/api/client";

const LABELS: Record<string, string> = {
  tactics: "Tactics",
  opening: "Opening",
  endgame: "Endgame",
  time_management: "Time",
  overall_accuracy: "Accuracy",
};

export function SkillRadar({ dimensions }: { dimensions: SkillDimensionScore[] }) {
  const data = dimensions
    .filter((dimension) => dimension.key !== "overall_accuracy")
    .map((dimension) => ({
      dimension: LABELS[dimension.key] ?? dimension.key,
      score: dimension.score,
      baseline: dimension.baseline_score ?? 0,
    }));

  if (data.length === 0) {
    return <p className="text-sm text-ink-muted">No skill data yet.</p>;
  }

  return (
    <div className="h-72 w-full" aria-label="Skill radar compared with baseline">
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart data={data} outerRadius="72%">
          <PolarGrid stroke="currentColor" opacity={0.2} />
          <PolarAngleAxis dataKey="dimension" tick={{ fontSize: 12 }} />
          <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
          <Radar
            name="Baseline"
            dataKey="baseline"
            stroke="#a1a1aa"
            fill="#a1a1aa"
            fillOpacity={0.12}
          />
          <Radar name="You" dataKey="score" stroke="#34d399" fill="#34d399" fillOpacity={0.35} />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  );
}
