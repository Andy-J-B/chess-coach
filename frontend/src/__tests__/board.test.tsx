import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { Board } from "@/components/Board";
import { server } from "@/mocks/server";
import { DrillsPage } from "@/pages/DrillsPage";
import { renderRoute } from "@/test/utils";

vi.mock("react-chessboard", () => ({
  Chessboard: (props: { boardOrientation?: string }) => (
    <div data-testid="chessboard" data-orientation={props.boardOrientation} />
  ),
}));

function scenario(overrides: Record<string, unknown> = {}) {
  return {
    id: 99,
    fen: "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
    side_to_move: "black",
    user_color: "black",
    scenario_type: "blunder_fix",
    goal: "find_best_move",
    theme_tags: ["hanging_piece"],
    difficulty: 2,
    hint_levels: 2,
    source_game_id: 1,
    source_ply: 2,
    ...overrides,
  };
}

describe("Board orientation", () => {
  it("passes the requested orientation to react-chessboard", () => {
    render(<Board fen="start" orientation="black" />);
    expect(screen.getByTestId("chessboard")).toHaveAttribute("data-orientation", "black");
  });

  it("orients a drill to the player's colour from the source game", async () => {
    server.use(
      http.get("*/api/users/:username/scenarios/queue", () => HttpResponse.json([scenario()])),
    );
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });
    expect(await screen.findByTestId("chessboard")).toHaveAttribute("data-orientation", "black");
  });

  it("keeps the player's colour even when the side to move differs", async () => {
    server.use(
      http.get("*/api/users/:username/scenarios/queue", () =>
        HttpResponse.json([scenario({ side_to_move: "white", user_color: "black" })]),
      ),
    );
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });
    expect(await screen.findByTestId("chessboard")).toHaveAttribute("data-orientation", "black");
  });

  it("lets the player flip the drill board and flip it back", async () => {
    const user = userEvent.setup();
    server.use(
      http.get("*/api/users/:username/scenarios/queue", () =>
        HttpResponse.json([scenario({ side_to_move: "white", user_color: "white" })]),
      ),
    );
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });
    expect(await screen.findByTestId("chessboard")).toHaveAttribute("data-orientation", "white");

    await user.click(screen.getByRole("button", { name: "Flip board" }));
    expect(screen.getByTestId("chessboard")).toHaveAttribute("data-orientation", "black");

    await user.click(screen.getByRole("button", { name: "Flip board" }));
    expect(screen.getByTestId("chessboard")).toHaveAttribute("data-orientation", "white");
  });
});
