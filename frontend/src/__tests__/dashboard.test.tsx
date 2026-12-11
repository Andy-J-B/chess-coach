import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { DashboardPage } from "@/pages/DashboardPage";
import { renderRoute } from "@/test/utils";

describe("Dashboard", () => {
  it("shows skills, weaknesses and scope tabs", async () => {
    const user = userEvent.setup();
    renderRoute(<DashboardPage />, { route: "/u/demo", path: "/u/:username" });

    expect(await screen.findByRole("heading", { name: "demo" })).toBeInTheDocument();
    expect(await screen.findByText("Tactics")).toBeInTheDocument();
    expect(await screen.findByText(/Missed knight forks/)).toBeInTheDocument();
    expect(screen.getByText(/template fallback/)).toBeInTheDocument();

    const rapid = screen.getByRole("tab", { name: "rapid" });
    await user.click(rapid);
    expect(rapid).toHaveAttribute("aria-selected", "true");

    expect(screen.getAllByRole("link", { name: "Practice this" }).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Review 6 mistakes" })).toHaveAttribute(
      "href",
      "/u/demo/review?focus=tag%3Amissed_fork",
    );
    expect(screen.queryByText("See examples")).not.toBeInTheDocument();
  });
});
