import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { OpeningsPage } from "@/pages/OpeningsPage";
import { renderRoute } from "@/test/utils";

function renderOpenings() {
  return renderRoute(<OpeningsPage />, {
    route: "/u/demo/openings",
    path: "/u/:username/openings",
  });
}

async function moveInput() {
  const input = await screen.findByLabelText("Move in UCI or SAN notation");
  await waitFor(() => expect(input).toBeEnabled());
  return input;
}

describe("Openings trainer", () => {
  it("lists the curated book and rejects non-book moves without changing the position", async () => {
    const user = userEvent.setup();
    renderOpenings();

    expect(await screen.findByRole("heading", { name: "Openings", level: 1 })).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: "Opening trainer board" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Curated openings" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Caro-Kann Defense/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByRole("button", { name: /Sicilian Defense/ })).toBeInTheDocument();
    expect(screen.getByText(/Only curated book moves are accepted/)).toBeInTheDocument();
    expect(screen.getByText("Your move")).toBeInTheDocument();

    const input = await moveInput();
    await user.type(input, "a3{Enter}");
    expect(
      await screen.findByText("a3 is not in the Caro-Kann Defense book. Try again."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "1. a3" })).not.toBeInTheDocument();
    expect(screen.getByText("Your move")).toBeInTheDocument();

    await user.clear(input);
    await user.type(input, "e4{Enter}");
    expect(await screen.findByText("e4 is in the Caro-Kann Defense book.")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "1. e4" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "1... c6" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Play" })).toBeEnabled();
  });

  it("reveals the allowed book moves and can play one", async () => {
    const user = userEvent.setup();
    renderOpenings();

    await screen.findByRole("img", { name: "Opening trainer board" });
    await user.click(screen.getByRole("button", { name: "Reveal book moves" }));

    const panel = await screen.findByRole("note", { name: "Book moves" });
    expect(panel).toHaveTextContent("Book moves");
    const e4 = screen.getByRole("button", { name: "e4" });
    await user.click(e4);

    expect(await screen.findByText("e4 is in the Caro-Kann Defense book.")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "1... c6" })).toBeInTheDocument();
    expect(screen.queryByRole("note", { name: "Book moves" })).not.toBeInTheDocument();
  });

  it("reports illegal keyboard input before submitting", async () => {
    const user = userEvent.setup();
    renderOpenings();

    const input = await moveInput();
    await user.type(input, "e5{Enter}");
    expect(await screen.findByText("That move is not legal in this position.")).toBeInTheDocument();
  });

  it("completes and labels a book variation", async () => {
    const user = userEvent.setup();
    renderOpenings();

    const input = await moveInput();
    for (const move of ["e4", "d4", "exd5"]) {
      await user.clear(input);
      await user.type(input, `${move}{Enter}`);
      await screen.findByText(`${move} is in the Caro-Kann Defense book.`);
      if (move !== "exd5") {
        await waitFor(() => expect(input).toBeEnabled());
      }
    }

    expect(await screen.findByText("Line complete")).toBeInTheDocument();
    expect(
      screen.getByText("Caro-Kann Defense: Exchange Variation", { selector: "p.mt-1" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Line complete: Caro-Kann Defense: Exchange Variation/),
    ).toBeInTheDocument();
    expect(input).toBeDisabled();
    expect(screen.getByRole("button", { name: "Play" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "3. exd5" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "3... cxd5" })).toBeInTheDocument();
  });

  it("starts as Black by auto-playing the coach's leading move", async () => {
    const user = userEvent.setup();
    renderOpenings();

    await screen.findByRole("img", { name: "Opening trainer board" });
    await user.click(screen.getByRole("tab", { name: "black" }));

    expect(await screen.findByRole("button", { name: "1. e4" })).toBeInTheDocument();
    expect(screen.getByText("as black")).toBeInTheDocument();
    const input = await moveInput();
    await user.type(input, "c6{Enter}");
    expect(await screen.findByText("c6 is in the Caro-Kann Defense book.")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "2. d4" })).toBeInTheDocument();
  });

  it("restarts and asks the coach to vary its reply when another branch exists", async () => {
    const user = userEvent.setup();
    renderOpenings();

    await screen.findByRole("img", { name: "Opening trainer board" });
    await user.click(screen.getByRole("button", { name: /London System/ }));
    expect(await screen.findByText("London System", { selector: "h2" })).toBeInTheDocument();

    let input = await moveInput();
    await user.type(input, "d4{Enter}");
    expect(await screen.findByRole("button", { name: "1... c5" })).toBeInTheDocument();
    await waitFor(() => expect(input).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "Restart" }));
    input = await moveInput();
    await user.type(input, "d4{Enter}");

    expect(await screen.findByRole("button", { name: "1... d5" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "1... c5" })).not.toBeInTheDocument();
  });

  it("preselects the opening and side from an analysis link", async () => {
    renderRoute(<OpeningsPage />, {
      route: "/u/demo/openings?opening=italian-game&color=black",
      path: "/u/:username/openings",
    });

    expect(await screen.findByText("Italian Game", { selector: "h2" })).toBeInTheDocument();
    expect(screen.getByText("as black")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Italian Game/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("continues a completed opening line against Stockfish and can return to the line", async () => {
    const user = userEvent.setup();
    renderOpenings();

    const input = await moveInput();
    for (const move of ["e4", "d4", "exd5"]) {
      await user.clear(input);
      await user.type(input, `${move}{Enter}`);
      await screen.findByText(`${move} is in the Caro-Kann Defense book.`);
      if (move !== "exd5") {
        await waitFor(() => expect(input).toBeEnabled());
      }
    }

    await screen.findByText("Line complete");
    await user.click(screen.getByRole("button", { name: "Continue vs AI" }));

    expect(
      await screen.findByRole("img", { name: "Opening continuation board" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "3. exd5" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "3... cxd5" })).toBeInTheDocument();
    expect(screen.getByText(/The book line ended here/)).toBeInTheDocument();
    expect(await screen.findByText("Stockfish's top plays")).toBeInTheDocument();

    const continuationInput = screen.getByLabelText("Move in UCI or SAN notation");
    await waitFor(() => expect(continuationInput).toBeEnabled());
    await user.type(continuationInput, "Nf3{Enter}");
    expect(await screen.findByText(/last: AI/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "4. Nf3" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Back to opening" }));
    expect(await screen.findByText("Line complete")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Continue vs AI" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Opening trainer board" })).toBeInTheDocument();
  });

  it("lets Stockfish move first when continuing from a completed line on its turn", async () => {
    const user = userEvent.setup();
    renderOpenings();

    await screen.findByRole("img", { name: "Opening trainer board" });
    await user.click(screen.getByRole("button", { name: /French Defense/ }));
    await user.click(screen.getByRole("tab", { name: "black" }));

    const input = await moveInput();
    for (const move of ["e6", "d5", "Bb4"]) {
      await user.clear(input);
      await user.type(input, `${move}{Enter}`);
      await screen.findByText(`${move} is in the French Defense book.`);
      if (move !== "Bb4") {
        await waitFor(() => expect(input).toBeEnabled());
      }
    }

    await screen.findByText("Line complete");
    await user.click(screen.getByRole("button", { name: "Continue vs AI" }));

    expect(
      await screen.findByRole("img", { name: "Opening continuation board" }),
    ).toBeInTheDocument();
    expect(await screen.findByText(/last: AI/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "3... Bb4" })).toBeInTheDocument();
    const continuationInput = screen.getByLabelText("Move in UCI or SAN notation");
    await waitFor(() => expect(continuationInput).toBeEnabled());
  });
});
