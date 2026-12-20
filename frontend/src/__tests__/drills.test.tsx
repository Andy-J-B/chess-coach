import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { DrillsPage } from "@/pages/DrillsPage";
import { renderRoute } from "@/test/utils";

describe("Drill player", () => {
  it("rejects a wrong move, accepts a multi-step solution and completes", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });

    expect(await screen.findByText(/Scenario 1 of 8/)).toBeInTheDocument();

    const input = screen.getByLabelText("Move in UCI or SAN notation");
    await user.type(input, "a2a3");
    await user.click(screen.getByRole("button", { name: "Play" }));

    expect(await screen.findByText(/Not best/)).toBeInTheDocument();
    expect(screen.getByText(/attempts 1/)).toBeInTheDocument();

    await user.type(input, "e2e4");
    await user.click(screen.getByRole("button", { name: "Play" }));

    expect(
      await screen.findByText(/Correct: that is one of the engine's top moves/),
    ).toBeInTheDocument();

    await waitFor(() =>
      expect(screen.getByRole("img", { name: "Drill board" })).toBeInTheDocument(),
    );
    await waitFor(() => expect(input).toBeEnabled(), { timeout: 2500 });

    await user.type(input, "g1f3");
    await user.click(screen.getByRole("button", { name: "Play" }));

    expect(await screen.findByText(/Solved: that is the engine's main line/)).toBeInTheDocument();
    expect(screen.getByText("Solution")).toBeInTheDocument();
    expect(screen.getByText("1. e4 e5 2. Nf3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next scenario" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View the original mistake" })).toHaveAttribute(
      "href",
      "/games/1?ply=11",
    );
    expect(screen.getByRole("link", { name: "Review this pattern" })).toHaveAttribute(
      "href",
      "/u/demo/review?focus=tag%3Afork",
    );
  });

  it("focuses the move input and submits with Enter", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });

    const input = await screen.findByLabelText("Move in UCI or SAN notation");
    await waitFor(() => expect(input).toHaveFocus());
    await user.type(input, "e2e4{Enter}");

    expect(
      await screen.findByText(/Correct: that is one of the engine's top moves/),
    ).toBeInTheDocument();
  });

  it("accepts standard algebraic notation from the keyboard", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });

    const input = await screen.findByLabelText("Move in UCI or SAN notation");
    await user.type(input, "e4{Enter}");

    expect(
      await screen.findByText(/Correct: that is one of the engine's top moves/),
    ).toBeInTheDocument();
  });

  it("reports illegal keyboard input without submitting it", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });

    const input = await screen.findByLabelText("Move in UCI or SAN notation");
    await user.type(input, "e5{Enter}");

    expect(await screen.findByText("That move is not legal in this position.")).toBeInTheDocument();
    expect(screen.queryByText(/Not best/)).not.toBeInTheDocument();
  });

  it("delays the opponent reply and blocks input until it is played", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });

    const input = await screen.findByLabelText("Move in UCI or SAN notation");
    await user.type(input, "e2e4{Enter}");

    expect(
      await screen.findByText(/Correct: that is one of the engine's top moves/),
    ).toBeInTheDocument();
    expect(input).toBeDisabled();
    expect(screen.getByText("Opponent is moving…")).toBeInTheDocument();
    expect(screen.getByText("Move 1/1")).toBeInTheDocument();

    await waitFor(() => expect(input).toBeEnabled(), { timeout: 2500 });
    expect(screen.queryByText("Opponent is moving…")).not.toBeInTheDocument();
    expect(screen.getByText("Move 2/2")).toBeInTheDocument();
    expect(input).toHaveFocus();
  });

  it("steps back and forth through played moves with buttons and arrow keys", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });

    const input = await screen.findByLabelText("Move in UCI or SAN notation");
    await user.type(input, "e2e4{Enter}");
    await waitFor(() => expect(input).toBeEnabled(), { timeout: 2500 });
    expect(screen.getByText("Move 2/2")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Previous move" }));
    expect(screen.getByText("Move 1/2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Live position" })).toBeInTheDocument();
    expect(input).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Next move" }));
    expect(screen.getByText("Move 2/2")).toBeInTheDocument();
    expect(input).toBeEnabled();

    fireEvent.keyDown(window, { key: "ArrowLeft" });
    expect(screen.getByText("Move 1/2")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(screen.getByText("Move 2/2")).toBeInTheDocument();
  });

  it("opens a requested scenario directly from a review link", async () => {
    renderRoute(<DrillsPage />, {
      route: "/u/demo/drills?scenario=4",
      path: "/u/:username/drills",
    });

    expect(await screen.findByText(/Scenario 4 of 8/)).toBeInTheDocument();
    expect(screen.getByText("Find the theory move")).toBeInTheDocument();
    expect(screen.getByText("B12")).toBeInTheDocument();
  });

  it("shows the source game's opening moves leading up to the drill position", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, {
      route: "/u/demo/drills?scenario=4",
      path: "/u/:username/drills",
    });

    expect(await screen.findByRole("heading", { name: "Move history" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "1. e4" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "1... e5" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "2. Nf3" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "2... Nc6" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Drill position" })).toHaveAttribute(
      "aria-current",
      "true",
    );
    expect(screen.getByText("Move 4/4")).toBeInTheDocument();
    expect(screen.getByText(/vs RookRaider · Italian Game/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "1. e4" }));
    expect(screen.getByText("Move 1/4")).toBeInTheDocument();
    expect(screen.getByLabelText("Move in UCI or SAN notation")).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Drill position" }));
    expect(screen.getByText("Move 4/4")).toBeInTheDocument();
    expect(screen.getByLabelText("Move in UCI or SAN notation")).toBeEnabled();
  });

  it("filters the queue to an opening weakness", async () => {
    renderRoute(<DrillsPage />, {
      route: "/u/demo/drills?focus=opening%3AB12%3Ablack",
      path: "/u/:username/drills",
    });

    expect(await screen.findByText(/Scenario 1 of 1/)).toBeInTheDocument();
    expect(screen.getByText(/focused on opening B12 as black/)).toBeInTheDocument();
    expect(screen.getByText("Find the theory move")).toBeInTheDocument();
    expect(screen.getByText("B12")).toBeInTheDocument();
  });

  it("keeps tactic filters working", async () => {
    renderRoute(<DrillsPage />, {
      route: "/u/demo/drills?focus=tag%3Amissed_fork",
      path: "/u/:username/drills",
    });

    expect(await screen.findByText(/Scenario 1 of 1/)).toBeInTheDocument();
    expect(screen.getByText(/focused on fork/)).toBeInTheDocument();
  });

  it("does not silently fall back to unrelated drills", async () => {
    renderRoute(<DrillsPage />, {
      route: "/u/demo/drills?focus=opening%3AC99%3Awhite",
      path: "/u/:username/drills",
    });

    expect(await screen.findByText(/No opening C99 as white drills yet/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Show all drills" })).toBeInTheDocument();
  });

  it("keeps playing from the exact final drill position against Stockfish", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });

    const input = await screen.findByLabelText("Move in UCI or SAN notation");
    await user.type(input, "e2e4{Enter}");
    await waitFor(() => expect(input).toBeEnabled(), { timeout: 2500 });
    await user.type(input, "g1f3{Enter}");

    await screen.findByText(/Solved: that is the engine's main line/);
    await user.click(screen.getByRole("button", { name: "Keep playing" }));

    expect(await screen.findByRole("img", { name: "Drill play board" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "1. e4" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "1... e5" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "2. Nf3" })).toBeInTheDocument();
    expect(await screen.findByText(/last: Stockfish/)).toBeInTheDocument();
    const playInput = screen.getByLabelText("Move in UCI or SAN notation");
    await waitFor(() => expect(playInput).toBeEnabled());
    expect(playInput).toHaveValue("");
    expect(screen.getByText(/^2\.\.\./)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Back to drill" }));
    expect(await screen.findByText("Solution")).toBeInTheDocument();
  });

  it("reveals the solution after three wrong attempts", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });

    const input = await screen.findByLabelText("Move in UCI or SAN notation");
    for (const move of ["a2a3", "b2b3", "c2c3"]) {
      await user.type(input, move);
      await user.click(screen.getByRole("button", { name: "Play" }));
      await screen.findByText(/Not best/);
    }

    await user.click(await screen.findByRole("button", { name: "Reveal solution" }));
    expect(await screen.findByText("Solution")).toBeInTheDocument();
    expect(screen.getByText(/Solution revealed/)).toBeInTheDocument();
    expect(screen.getByText("Move 0/3")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Next move" }));
    expect(screen.getByText("Move 1/3")).toBeInTheDocument();
  });
});
