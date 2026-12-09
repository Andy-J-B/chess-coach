import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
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
});
