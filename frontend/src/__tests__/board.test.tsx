import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Chess } from "chess.js";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { Board } from "@/components/Board";
import { PlayVsStockfish } from "@/components/PlayVsStockfish";
import { server } from "@/mocks/server";
import { DrillsPage } from "@/pages/DrillsPage";
import { renderRoute } from "@/test/utils";

type ChessboardProps = {
  animationDuration?: number;
  boardOrientation?: string;
  areArrowsAllowed?: boolean;
  customArrows?: unknown[];
  customSquareStyles?: Record<string, Record<string, string>>;
  onSquareClick?: () => void;
  onSquareRightClick?: (square: string) => void;
};

const chessboardProps = vi.hoisted(() => ({ current: null as ChessboardProps | null }));

vi.mock("react-chessboard", () => ({
  Chessboard: (props: ChessboardProps) => {
    chessboardProps.current = props;
    return <div data-testid="chessboard" data-orientation={props.boardOrientation} />;
  },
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
    expect(chessboardProps.current?.animationDuration).toBe(300);
  });

  it("forwards a custom animation duration to react-chessboard", () => {
    render(<Board fen="start" orientation="white" animationDuration={700} />);
    expect(chessboardProps.current?.animationDuration).toBe(700);
  });

  it("orients a drill to the player's colour from the source game", async () => {
    server.use(
      http.get("*/api/users/:username/scenarios/queue", () => HttpResponse.json([scenario()])),
    );
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });
    expect(await screen.findByTestId("chessboard")).toHaveAttribute("data-orientation", "black");
  });

  it("highlights the source game's last move leading into the drill position", async () => {
    server.use(
      http.get("*/api/users/:username/scenarios/queue", () => HttpResponse.json([scenario()])),
    );
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });
    expect(await screen.findByTestId("chessboard")).toHaveAttribute("data-orientation", "black");
    await waitFor(() =>
      expect(chessboardProps.current?.customSquareStyles?.e4).toEqual({
        backgroundColor: "rgb(52 211 153 / 0.35)",
      }),
    );
    expect(chessboardProps.current?.customSquareStyles?.e2).toEqual({
      backgroundColor: "rgb(52 211 153 / 0.35)",
    });
  });

  it("highlights the last played move on the drill board", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });

    const input = await screen.findByLabelText("Move in UCI or SAN notation");
    expect(chessboardProps.current?.customSquareStyles).toBeUndefined();

    await user.type(input, "e2e4{Enter}");
    await waitFor(() =>
      expect(chessboardProps.current?.customSquareStyles?.e4).toEqual({
        backgroundColor: "rgb(52 211 153 / 0.35)",
      }),
    );
    expect(chessboardProps.current?.customSquareStyles?.e2).toEqual({
      backgroundColor: "rgb(52 211 153 / 0.35)",
    });

    await user.click(screen.getByRole("button", { name: "Previous move" }));
    expect(chessboardProps.current?.customSquareStyles).toBeUndefined();

    await user.click(screen.getByRole("button", { name: "Next move" }));
    expect(chessboardProps.current?.customSquareStyles?.e4).toEqual({
      backgroundColor: "rgb(52 211 153 / 0.35)",
    });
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

describe("Board annotations", () => {
  it("enables right-click arrows and toggles square highlights", () => {
    const { rerender } = render(<Board fen="start" orientation="white" />);
    expect(chessboardProps.current?.areArrowsAllowed).toBe(true);

    act(() => {
      chessboardProps.current?.onSquareRightClick?.("e4");
    });
    expect(chessboardProps.current?.customSquareStyles?.e4).toEqual({
      backgroundColor: "rgb(239 68 68 / 0.45)",
    });

    act(() => {
      chessboardProps.current?.onSquareRightClick?.("e4");
    });
    expect(chessboardProps.current?.customSquareStyles).toBeUndefined();

    act(() => {
      chessboardProps.current?.onSquareRightClick?.("d5");
    });
    act(() => {
      chessboardProps.current?.onSquareClick?.();
    });
    expect(chessboardProps.current?.customSquareStyles).toBeUndefined();

    act(() => {
      chessboardProps.current?.onSquareRightClick?.("d5");
    });
    rerender(<Board fen="start" orientation="white" label="Updated" />);
    expect(chessboardProps.current?.customSquareStyles?.d5).toEqual({
      backgroundColor: "rgb(239 68 68 / 0.45)",
    });
    rerender(
      <Board
        fen="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
        orientation="white"
      />,
    );
    expect(chessboardProps.current?.customSquareStyles).toBeUndefined();
  });

  it("keeps the best-move arrow hidden until Show best move is clicked", async () => {
    const user = userEvent.setup();
    render(<PlayVsStockfish initialFen={new Chess().fen()} playerColor="white" />);

    expect(await screen.findByText("a3")).toBeInTheDocument();
    await waitFor(() => expect(chessboardProps.current?.customArrows).toEqual([]));

    await user.click(screen.getByRole("button", { name: "Show best move" }));
    await waitFor(() =>
      expect(chessboardProps.current?.customArrows).toEqual([["a2", "a3", "#34d399"]]),
    );

    await user.click(screen.getByRole("button", { name: "Hide best move" }));
    await waitFor(() => expect(chessboardProps.current?.customArrows).toEqual([]));
  });

  it("keeps the customArrows reference stable across re-renders", () => {
    const { rerender } = render(
      <Board fen="start" orientation="white" arrows={[["e2", "e4", "#34d399"]]} />,
    );
    const first = chessboardProps.current?.customArrows;
    rerender(
      <Board fen="start" orientation="white" arrows={[["e2", "e4", "#34d399"]]} label="Again" />,
    );
    expect(chessboardProps.current?.customArrows).toBe(first);
    rerender(
      <Board
        fen="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
        orientation="white"
        arrows={[["e2", "e4", "#34d399"]]}
      />,
    );
    expect(chessboardProps.current?.customArrows).not.toBe(first);
  });
});
