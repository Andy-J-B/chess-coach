import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { mockJob } from "@/mocks/data";
import { server } from "@/mocks/server";
import { HomePage } from "@/pages/HomePage";
import { renderRoute } from "@/test/utils";

describe("Home", () => {
  it("explains that a queued sync is waiting for the worker", async () => {
    server.use(
      http.post("*/api/users/:username/sync", () =>
        HttpResponse.json({ job_id: 42 }, { status: 202 }),
      ),
      http.get("*/api/jobs/:jobId", () => HttpResponse.json({ ...mockJob, id: 42 })),
    );

    const user = userEvent.setup();
    renderRoute(<HomePage />, { route: "/", path: "/" });

    await user.type(screen.getByLabelText(/Chess.com username/i), "someone");
    await user.click(screen.getByRole("button", { name: "Sync games" }));

    expect(
      await screen.findByText(/waiting for the background worker to pick it up/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/make worker/i)).toBeInTheDocument();
  });

  it("invalidates cached user data when a sync completes", async () => {
    server.use(
      http.post("*/api/users/:username/sync", () =>
        HttpResponse.json({ job_id: 42 }, { status: 202 }),
      ),
      http.get("*/api/jobs/:jobId", () =>
        HttpResponse.json({
          ...mockJob,
          id: 42,
          status: "done",
          stage: "done",
          progress: 1,
          finished_at: "2026-12-24T18:00:00Z",
        }),
      ),
    );
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: 60_000 } },
    });
    const gamesKey = ["games", "someone", "all", 50];
    queryClient.setQueryData(gamesKey, { items: [], next_cursor: null });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/"]}>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/u/:username" element={<div>dashboard route</div>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Chess.com username/i), "someone");
    await user.click(screen.getByRole("button", { name: "Sync games" }));

    expect(await screen.findByText("dashboard route")).toBeInTheDocument();
    expect(queryClient.getQueryState(gamesKey)?.isInvalidated).toBe(true);
  });
});
