import { render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import userEvent from "@testing-library/user-event";
import { Chess } from "chess.js";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { PlayVsStockfish } from "@/components/PlayVsStockfish";
import { server } from "@/mocks/server";

describe("PlayVsStockfish", () => {
  it("resolves the saved approximate-strength opponent for continuation boards", async () => {
    localStorage.setItem(
      "chess-helper:opponent:v1:demo",
      JSON.stringify({ source: "rapid", offset: 100, customTarget: 1200, color: "white" }),
    );
    const board = new Chess();
    board.move("e4");
    render(<PlayVsStockfish initialFen={board.fen()} playerColor="white" username="demo" />);

    expect(await screen.findByText("Opponent: Approx. 1410")).toBeInTheDocument();
    expect(await screen.findByText(/last: AI/)).toBeInTheDocument();
    expect(screen.getByText("Analysis: full-strength Stockfish")).toBeInTheDocument();
  });

  it("accepts a human move and asks Stockfish to reply", async () => {
    const user = userEvent.setup();
    render(<PlayVsStockfish initialFen={new Chess().fen()} playerColor="white" />);

    const input = screen.getByLabelText("Move in UCI or SAN notation");
    await user.type(input, "e4{Enter}");

    expect(await screen.findByText(/last: Stockfish/)).toBeInTheDocument();
    await waitFor(() => expect(input).toBeEnabled());
    expect(screen.getByText(/1\. e4/)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Your move");
  });

  it("finishes Stockfish's reply under StrictMode's effect replay", async () => {
    const board = new Chess();
    board.move("e4");
    render(
      <StrictMode>
        <PlayVsStockfish initialFen={board.fen()} playerColor="white" />
      </StrictMode>,
    );

    expect(await screen.findByText(/last: Stockfish/)).toBeInTheDocument();
    const input = screen.getByLabelText("Move in UCI or SAN notation");
    await waitFor(() => expect(input).toBeEnabled());
    expect(screen.getByRole("status")).toHaveTextContent("Your move");
  });

  it("shows Stockfish's top plays and confirms when the human plays the best move", async () => {
    const user = userEvent.setup();
    render(<PlayVsStockfish initialFen={new Chess().fen()} playerColor="white" />);

    expect(await screen.findByText("Stockfish's top plays")).toBeInTheDocument();
    expect(await screen.findByText("a3")).toBeInTheDocument();
    expect(screen.getByText("a4")).toBeInTheDocument();
    expect(screen.getByText("b3")).toBeInTheDocument();
    expect(screen.getByText("+0.20")).toBeInTheDocument();

    const input = screen.getByLabelText("Move in UCI or SAN notation");
    await user.type(input, "a3{Enter}");

    expect(
      await screen.findByText(
        /Best move — Stockfish rates this as the top choice in the position\./,
      ),
    ).toBeInTheDocument();
    expect(await screen.findByText(/last: Stockfish/)).toBeInTheDocument();
  });

  it("rates a move that is not Stockfish's top choice", async () => {
    const user = userEvent.setup();
    render(<PlayVsStockfish initialFen={new Chess().fen()} playerColor="white" />);

    const input = screen.getByLabelText("Move in UCI or SAN notation");
    await user.type(input, "e4{Enter}");

    expect(
      await screen.findByText(/Inaccuracy — Stockfish preferred a3 \(0\.25 pawns better\)\./),
    ).toBeInTheDocument();
  });

  it("moves automatically when it is Stockfish's turn in the starting position", async () => {
    const user = userEvent.setup();
    const board = new Chess();
    board.move("e4");
    render(<PlayVsStockfish initialFen={board.fen()} playerColor="white" />);

    expect(await screen.findByText(/last: Stockfish/)).toBeInTheDocument();
    const input = screen.getByLabelText("Move in UCI or SAN notation");
    await waitFor(() => expect(input).toBeEnabled());
    expect(screen.getByRole("status")).toHaveTextContent("Your move");

    await user.type(input, "Nf3{Enter}");
    expect(await screen.findByText(/2\. Nf3/)).toBeInTheDocument();
    expect(await screen.findByText(/last: Stockfish/)).toBeInTheDocument();
  });

  it("shows earlier moves and refreshes Stockfish's top plays for a past position", async () => {
    const user = userEvent.setup();
    const rootBoard = new Chess();
    const root = rootBoard.fen();
    const afterE4Board = new Chess();
    afterE4Board.move("e4");
    const afterE4 = afterE4Board.fen();
    const afterE5Board = new Chess(afterE4);
    afterE5Board.move("e5");
    const afterE5 = afterE5Board.fen();

    server.use(
      http.post("*/api/engine/evaluate", async ({ request }) => {
        const body = (await request.json()) as { fen: string };
        const lines =
          body.fen === root
            ? [{ rank: 1, uci: "a2a3", san: "a3", score: { cp: 20, mate: null } }]
            : body.fen === afterE4
              ? [{ rank: 1, uci: "a7a6", san: "a6", score: { cp: 40, mate: null } }]
              : [{ rank: 1, uci: "g1f3", san: "Nf3", score: { cp: 30, mate: null } }];
        return HttpResponse.json({
          fen: body.fen,
          side_to_move: body.fen === afterE4 ? "black" : "white",
          depth: 16,
          lines,
          played: null,
        });
      }),
    );

    render(
      <PlayVsStockfish
        initialFen={afterE5}
        startFen={root}
        playerColor="white"
        initialMoves={[
          { uci: "e2e4", san: "e4", player: "history" },
          { uci: "e7e5", san: "e5", player: "history" },
        ]}
      />,
    );

    expect(await screen.findByRole("button", { name: "1. e4" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "1... e5" })).toBeInTheDocument();
    expect(await screen.findByText("Nf3")).toBeInTheDocument();
    expect(screen.getByText("Move 2/2")).toBeInTheDocument();
    const topPlays = screen.getByText("Stockfish's top plays");
    const moveHistory = screen.getByRole("heading", { name: "Move history" });
    expect(
      topPlays.compareDocumentPosition(moveHistory) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    const input = screen.getByLabelText("Move in UCI or SAN notation");
    expect(input).toBeEnabled();

    await user.click(screen.getByRole("button", { name: "1. e4" }));
    expect(await screen.findByText("a6")).toBeInTheDocument();
    expect(screen.getByText("Move 1/2")).toBeInTheDocument();
    expect(input).toBeDisabled();
    expect(screen.getByRole("button", { name: "Live position" })).toBeInTheDocument();
    // Scores are side-to-move POV: after 1.e4 it's Black to move.
    expect(screen.getByText("-0.40")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "1... e5" }));
    expect(await screen.findByText("Nf3")).toBeInTheDocument();
    expect(input).toBeEnabled();
    expect(screen.getByText("Move 2/2")).toBeInTheDocument();
  });

  it("lets the player play a new move after stepping back", async () => {
    const user = userEvent.setup();
    const root = new Chess().fen();
    const board = new Chess();
    for (const move of ["e4", "e5", "Nf3", "Nc6"]) {
      board.move(move);
    }
    render(
      <PlayVsStockfish
        initialFen={board.fen()}
        startFen={root}
        playerColor="white"
        initialMoves={[
          { uci: "e2e4", san: "e4", player: "history" },
          { uci: "e7e5", san: "e5", player: "history" },
          { uci: "g1f3", san: "Nf3", player: "history" },
          { uci: "b8c6", san: "Nc6", player: "history" },
        ]}
      />,
    );

    const input = screen.getByLabelText("Move in UCI or SAN notation");
    await waitFor(() => expect(input).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "1... e5" }));
    expect(screen.getByText("Play a new move from this position")).toBeInTheDocument();
    expect(input).toBeEnabled();

    await user.type(input, "d4{Enter}");
    expect(await screen.findByRole("button", { name: "2. d4" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "2. Nf3" })).not.toBeInTheDocument();

    await waitFor(() => expect(input).toBeEnabled(), { timeout: 2500 });
    expect(screen.getByRole("status")).toHaveTextContent("Your move");
    expect(screen.getByText(/last: Stockfish/)).toBeInTheDocument();
  });

  it("rejects illegal input and can restart the position", async () => {
    const user = userEvent.setup();
    render(<PlayVsStockfish initialFen={new Chess().fen()} playerColor="white" />);

    const input = screen.getByLabelText("Move in UCI or SAN notation");
    await user.type(input, "e5{Enter}");
    expect(screen.getByText("That move is not legal in this position.")).toBeInTheDocument();
    expect(screen.queryByText(/last:/)).not.toBeInTheDocument();

    await user.clear(input);
    await user.type(input, "e4{Enter}");
    expect(await screen.findByText(/last: Stockfish/)).toBeInTheDocument();
    await waitFor(() => expect(input).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "Restart position" }));
    expect(screen.queryByText(/last:/)).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Your move");
  });
});
