import { useParams, useSearchParams } from "react-router-dom";
import { GameAnalysisView } from "@/components/GameAnalysisView";

export function GameReviewPage() {
  const { id = "" } = useParams();
  const gameId = Number(id);
  const [searchParams] = useSearchParams();
  const requestedPly = Number(searchParams.get("ply") ?? "");
  const username = localStorage.getItem("chess-helper-username") ?? "demo";
  return (
    <GameAnalysisView
      key={gameId}
      gameId={gameId}
      username={username}
      initialPly={Number.isFinite(requestedPly) && requestedPly >= 1 ? requestedPly : undefined}
      headingLevel="h1"
      showDashboardLink
    />
  );
}
