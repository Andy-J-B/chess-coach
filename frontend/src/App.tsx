import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "@/components/Layout";

const AnalysisPage = lazy(() =>
  import("@/pages/AnalysisPage").then((module) => ({ default: module.AnalysisPage })),
);
const DashboardPage = lazy(() =>
  import("@/pages/DashboardPage").then((module) => ({ default: module.DashboardPage })),
);
const DrillsPage = lazy(() =>
  import("@/pages/DrillsPage").then((module) => ({ default: module.DrillsPage })),
);
const GameReviewPage = lazy(() =>
  import("@/pages/GameReviewPage").then((module) => ({ default: module.GameReviewPage })),
);
const HomePage = lazy(() =>
  import("@/pages/HomePage").then((module) => ({ default: module.HomePage })),
);
const NotFoundPage = lazy(() =>
  import("@/pages/NotFoundPage").then((module) => ({ default: module.NotFoundPage })),
);
const OpeningsPage = lazy(() =>
  import("@/pages/OpeningsPage").then((module) => ({ default: module.OpeningsPage })),
);
const PlayPage = lazy(() =>
  import("@/pages/PlayPage").then((module) => ({ default: module.PlayPage })),
);
const ReviewPage = lazy(() =>
  import("@/pages/ReviewPage").then((module) => ({ default: module.ReviewPage })),
);
const RevisitPage = lazy(() =>
  import("@/pages/RevisitPage").then((module) => ({ default: module.RevisitPage })),
);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function RouteFallback() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center text-sm text-slate-500">
      Loading…
    </div>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Suspense fallback={<RouteFallback />}>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<HomePage />} />
              <Route path="u/:username" element={<DashboardPage />} />
              <Route path="u/:username/analysis" element={<AnalysisPage />} />
              <Route path="u/:username/games" element={<AnalysisPage />} />
              <Route path="u/:username/review" element={<ReviewPage />} />
              <Route path="u/:username/revisit" element={<RevisitPage />} />
              <Route path="u/:username/drills" element={<DrillsPage />} />
              <Route path="u/:username/openings" element={<OpeningsPage />} />
              <Route path="u/:username/play" element={<PlayPage />} />
              <Route path="games/:id" element={<GameReviewPage />} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Routes>
        </Suspense>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
