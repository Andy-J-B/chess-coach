import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { PlayPage } from "@/pages/PlayPage";
import { server } from "@/mocks/server";
import { renderRoute } from "@/test/utils";

function renderPlay() {
  return renderRoute(<PlayPage />, {
    route: "/u/demo/play",
    path: "/u/:username/play",
  });
}

describe("Play page", () => {
  it("defaults to the latest rated game and resolves time-class and offset choices", async () => {
    const user = userEvent.setup();
    renderPlay();

    expect(await screen.findByText("Approx. 1350")).toBeInTheDocument();
    expect(screen.getByText("Latest rated game · 1350")).toBeInTheDocument();
    expect(screen.getByText("Latest rated game (default)")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Opponent strength source"), "rapid");
    expect(await screen.findByText("Approx. 1310")).toBeInTheDocument();
    expect(screen.getByText("Latest Rapid rated game · 1310")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Rating adjustment"), "100");
    expect(await screen.findByText("Approx. 1410")).toBeInTheDocument();
    expect(screen.getByText("Latest Rapid rated game · 1310 · +100")).toBeInTheDocument();
  });

  it("supports a custom target, remembers it, and starts a game with full-strength analysis", async () => {
    const user = userEvent.setup();
    renderPlay();

    await screen.findByText("Approx. 1350");
    await user.selectOptions(screen.getByLabelText("Opponent strength source"), "custom");
    const targetInput = screen.getByLabelText("Approximate opponent rating");
    await user.clear(targetInput);
    await user.type(targetInput, "1000");
    expect(await screen.findByText("Approx. 1000")).toBeInTheDocument();
    expect(screen.getAllByText("Custom target").length).toBeGreaterThan(0);

    await user.click(screen.getByRole("button", { name: "black" }));
    expect(JSON.parse(localStorage.getItem("chess-helper:opponent:v1:demo") ?? "{}")).toMatchObject(
      {
        source: "custom",
        customTarget: 1000,
        color: "black",
      },
    );

    await user.click(screen.getByRole("button", { name: "Start game" }));
    expect(await screen.findByRole("img", { name: "Play vs AI board" })).toBeInTheDocument();
    expect(screen.getAllByText("Opponent: Approx. 1000").length).toBeGreaterThan(0);
    expect(screen.getByText("Analysis: full-strength Stockfish")).toBeInTheDocument();
    expect(await screen.findByText("Stockfish's top plays")).toBeInTheDocument();
    expect(await screen.findByText(/last: AI/)).toBeInTheDocument();
    expect(screen.getByText(/Opponent strength changes only the AI's moves/)).toBeInTheDocument();
  });

  it("asks for a custom target when no rated games are synced", async () => {
    server.use(
      http.get("*/api/users/:username/play-ratings", () =>
        HttpResponse.json({ latest_rated: null, by_time_class: [] }),
      ),
    );
    const user = userEvent.setup();
    renderPlay();

    expect(await screen.findByText("No synced rating for this choice")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start game" })).toBeDisabled();

    await user.selectOptions(screen.getByLabelText("Opponent strength source"), "custom");
    expect(await screen.findByText("Approx. 1200")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start game" })).toBeEnabled();
  });
});
