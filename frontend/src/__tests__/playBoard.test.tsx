import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";
import { PlayVsStockfish } from "@/components/PlayVsStockfish";

describe("PlayVsStockfish", () => {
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
