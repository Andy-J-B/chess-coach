import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { mockGames } from "@/mocks/data";
import { server } from "@/mocks/server";
import { AnalysisPage } from "@/pages/AnalysisPage";
import { renderRoute } from "@/test/utils";

function renderAnalysis(route = "/u/demo/analysis") {
  return renderRoute(<AnalysisPage />, {
    route,
    path: "/u/:username/analysis",
  });
}

describe("Analysis tab", () => {
  it("requests only the 10 most recent games", async () => {
    let requestedLimit: string | null = null;
    server.use(
      http.get("*/api/users/:username/games", ({ request }) => {
        requestedLimit = new URL(request.url).searchParams.get("limit");
        return HttpResponse.json({ items: mockGames, next_cursor: null });
      }),
    );
    renderAnalysis();

    await screen.findByText("10 games");
    await waitFor(() => expect(requestedLimit).toBe("10"));
  });

  it("lists past games and embeds the selected game's analysis", async () => {
    renderAnalysis();

    expect(await screen.findByRole("heading", { name: "Analysis" })).toBeInTheDocument();
    expect(await screen.findByText("10 games")).toBeInTheDocument();
    expect(screen.getByText("10 analysed")).toBeInTheDocument();

    const list = screen.getByRole("complementary", { name: "Past games" });
    const gameButtons = within(list).getAllByRole("button");
    expect(gameButtons).toHaveLength(10);
    expect(gameButtons[0]).toHaveAttribute("aria-pressed", "true");
    expect(within(gameButtons[0]).getByText("White vs RookRaider")).toBeInTheDocument();

    expect(await screen.findByRole("heading", { name: /White vs RookRaider/ })).toBeInTheDocument();
    const analysis = screen.getByRole("region", { name: "Selected game analysis" });
    expect(within(analysis).getByText("Your accuracy")).toBeInTheDocument();
    expect(within(analysis).getByText("68.4%")).toBeInTheDocument();
    expect(within(analysis).getByText("2 / 1 / 3")).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: "Position after move 1" })).toBeInTheDocument();
    expect(await screen.findByText("depth 16")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open full page" })).toHaveAttribute(
      "href",
      "/games/1?ply=1",
    );
  });

  it("shows the chosen game when a past game is clicked", async () => {
    const user = userEvent.setup();
    renderAnalysis();

    await screen.findByText("10 games");
    const list = screen.getByRole("complementary", { name: "Past games" });
    const second = within(list).getByRole("button", { name: /Black vs PawnStorm9/ });
    await user.click(second);

    expect(second).toHaveAttribute("aria-pressed", "true");
    expect(await screen.findByRole("heading", { name: /Black vs PawnStorm9/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open full page" })).toHaveAttribute(
      "href",
      "/games/2?ply=1",
    );
  });

  it("links to the matching opening trainer and side from the game analysis", async () => {
    const user = userEvent.setup();
    renderAnalysis();

    expect(await screen.findByRole("link", { name: "Study this opening" })).toHaveAttribute(
      "href",
      "/u/demo/openings?opening=italian-game&color=white",
    );

    const list = screen.getByRole("complementary", { name: "Past games" });
    await user.click(within(list).getByRole("button", { name: /Black vs KnightForker/ }));

    expect(await screen.findByRole("link", { name: "Study this opening" })).toHaveAttribute(
      "href",
      "/u/demo/openings?opening=caro-kann&color=black",
    );
  });

  it("continues playing against Stockfish from the viewed position", async () => {
    const user = userEvent.setup();
    renderAnalysis();

    await screen.findByText("10 games");
    await screen.findByRole("img", { name: "Position after move 1" });
    await user.click(screen.getByRole("button", { name: "Next move" }));
    expect(await screen.findByText(/Ply 2 \/ 20/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Continue vs Stockfish" }));
    expect(
      await screen.findByRole("img", { name: "Continue vs Stockfish board" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Continuing from move 2 of 20/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "1. e4" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "1... e5" })).toBeInTheDocument();
    expect(await screen.findByText("last: e5")).toBeInTheDocument();
    expect(screen.getByText("Your move")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Back to analysis" }));
    expect(await screen.findByRole("img", { name: "Position after move 2" })).toBeInTheDocument();
  });

  it("filters games by time class", async () => {
    const user = userEvent.setup();
    renderAnalysis();

    await screen.findByText("10 games");
    await user.click(screen.getByRole("tab", { name: "rapid" }));

    expect(await screen.findByRole("heading", { name: /White vs QuietQueen/ })).toBeInTheDocument();
    const list = screen.getByRole("complementary", { name: "Past games" });
    expect(within(list).getByText("White vs QuietQueen")).toBeInTheDocument();
    expect(within(list).queryByText("White vs RookRaider")).not.toBeInTheDocument();
  });

  it("opens the game and ply from the URL", async () => {
    renderAnalysis("/u/demo/analysis?game=2&ply=11");

    expect(await screen.findByRole("heading", { name: /Black vs PawnStorm9/ })).toBeInTheDocument();
    expect(await screen.findByText(/Ply 11 \/ 20/)).toBeInTheDocument();
  });
});
