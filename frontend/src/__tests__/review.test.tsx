import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ReviewPage } from "@/pages/ReviewPage";
import { renderRoute } from "@/test/utils";

describe("Mistake review", () => {
  it("lists real positions with links back to the game and to drills", async () => {
    renderRoute(<ReviewPage />, { route: "/u/demo/review", path: "/u/:username/review" });

    expect(await screen.findByRole("heading", { name: "Mistake review" })).toBeInTheDocument();
    const first = (await screen.findAllByRole("article"))[0];
    expect(within(first).getByText("Re1")).toBeInTheDocument();
    expect(within(first).getByRole("link", { name: "Open this position" })).toHaveAttribute(
      "href",
      "/games/1?ply=11",
    );
    expect(within(first).getByRole("link", { name: "Practise this drill" })).toHaveAttribute(
      "href",
      "/u/demo/drills?scenario=2",
    );
  });

  it("filters by weakness and can switch to the most recent mistakes", async () => {
    const user = userEvent.setup();
    renderRoute(<ReviewPage />, {
      route: "/u/demo/review?focus=tag:missed_fork",
      path: "/u/:username/review",
    });

    expect(await screen.findByText(/focused on fork/)).toBeInTheDocument();
    expect(await screen.findByText("Bb3")).toBeInTheDocument();
    expect(screen.queryByText("Re1")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Most recent" }));
    expect(screen.getByRole("button", { name: "Most recent" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByText("Bb3")).toBeInTheDocument();
  });
});
