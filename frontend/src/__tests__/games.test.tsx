import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { GamesPage } from "@/pages/GamesPage";
import { renderRoute } from "@/test/utils";

describe("Game analysis list", () => {
  it("shows the last 50 games with their Stockfish analysis stats", async () => {
    renderRoute(<GamesPage />, { route: "/u/demo/games", path: "/u/:username/games" });

    expect(await screen.findByRole("heading", { name: "Game analysis" })).toBeInTheDocument();
    expect(await screen.findByText(/White vs RookRaider/)).toBeInTheDocument();
    expect(screen.getByText("10 games")).toBeInTheDocument();
    expect(screen.getByText("10 analysed")).toBeInTheDocument();
    expect(screen.getByText("68.4%")).toBeInTheDocument();
    expect(screen.getByText("46.8")).toBeInTheDocument();
    expect(screen.getByText("2 / 1 / 3")).toBeInTheDocument();
    const reviewLinks = screen.getAllByRole("link", { name: "Open move-by-move review" });
    expect(reviewLinks).toHaveLength(10);
    expect(reviewLinks[0].closest("article")).toHaveTextContent("White vs RookRaider");
    expect(reviewLinks[0].getAttribute("href")).toBe("/games/1");
  });

  it("filters games by time class", async () => {
    const user = userEvent.setup();
    renderRoute(<GamesPage />, { route: "/u/demo/games", path: "/u/:username/games" });

    expect(await screen.findByText(/White vs RookRaider/)).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "rapid" }));

    expect(await screen.findByText(/White vs QuietQueen/)).toBeInTheDocument();
    expect(screen.queryByText(/White vs RookRaider/)).not.toBeInTheDocument();
  });
});
