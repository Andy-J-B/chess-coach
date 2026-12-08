import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { DrillsPage } from "@/pages/DrillsPage";
import { renderRoute } from "@/test/utils";

describe("Drill player", () => {
  it("rejects a wrong move, accepts a multi-step solution and completes", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });

    expect(await screen.findByText(/Scenario 1 of 8/)).toBeInTheDocument();

    const input = screen.getByLabelText("Move in UCI notation");
    await user.type(input, "a2a3");
    await user.click(screen.getByRole("button", { name: "Play" }));

    expect(await screen.findByText(/Not best/)).toBeInTheDocument();

    await user.type(input, "e2e4");
    await user.click(screen.getByRole("button", { name: "Play" }));

    expect(
      await screen.findByText(/Correct: that is one of the engine's top moves/),
    ).toBeInTheDocument();

    await waitFor(() =>
      expect(screen.getByRole("img", { name: "Drill board" })).toBeInTheDocument(),
    );

    await user.type(input, "g1f3");
    await user.click(screen.getByRole("button", { name: "Play" }));

    expect(await screen.findByText(/Solved: that is the engine's main line/)).toBeInTheDocument();
    expect(screen.getByText("Solution")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next scenario" })).toBeInTheDocument();
  });

  it("reveals the solution after three wrong attempts", async () => {
    const user = userEvent.setup();
    renderRoute(<DrillsPage />, { route: "/u/demo/drills", path: "/u/:username/drills" });

    const input = await screen.findByLabelText("Move in UCI notation");
    for (const move of ["a2a3", "b2b3", "c2c3"]) {
      await user.type(input, move);
      await user.click(screen.getByRole("button", { name: "Play" }));
      await screen.findByText(/Not best/);
    }

    await user.click(await screen.findByRole("button", { name: "Reveal solution" }));
    expect(await screen.findByText("Solution")).toBeInTheDocument();
    expect(screen.getByText(/Solution revealed/)).toBeInTheDocument();
  });
});
