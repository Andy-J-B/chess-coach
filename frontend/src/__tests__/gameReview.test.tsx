import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { GameReviewPage } from "@/pages/GameReviewPage";
import { renderRoute } from "@/test/utils";

describe("Game review", () => {
  it("navigates with the keyboard and loads a coach explanation for a blunder", async () => {
    const user = userEvent.setup();
    renderRoute(<GameReviewPage />, { route: "/games/1", path: "/games/:id" });

    expect(await screen.findByText(/White vs RookRaider/)).toBeInTheDocument();
    expect(screen.getByText(/Ply 1 \/ 20/)).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(screen.getByText(/Ply 2 \/ 20/)).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "End" });
    expect(screen.getByText(/Ply 20 \/ 20/)).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Home" });
    expect(screen.getByText(/Ply 1 \/ 20/)).toBeInTheDocument();

    const blunderButton = screen.getByRole("button", { name: /Re1/ });
    await user.click(blunderButton);

    expect(await screen.findByText(/Re1 was a blunder move/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Position after move 11" })).toBeInTheDocument();
  });

  it("opens the exact position from a review link", async () => {
    renderRoute(<GameReviewPage />, { route: "/games/1?ply=11", path: "/games/:id" });

    expect(await screen.findByText(/Ply 11 \/ 20/)).toBeInTheDocument();
    expect(await screen.findByText(/Re1 was a blunder move/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Position after move 11" })).toBeInTheDocument();
  });
});
