import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { RevisitPage } from "@/pages/RevisitPage";
import { renderRoute } from "@/test/utils";

describe("Revisit", () => {
  it("opens the latest mistake position and continues against Stockfish", async () => {
    const user = userEvent.setup();
    renderRoute(<RevisitPage />, { route: "/u/demo/revisit", path: "/u/:username/revisit" });

    expect(await screen.findByRole("heading", { name: "Revisit" })).toBeInTheDocument();
    expect(await screen.findByText(/You played Re1/)).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: "Revisit board" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open in game review" })).toHaveAttribute(
      "href",
      "/games/1?ply=11",
    );

    const input = screen.getByLabelText("Move in UCI or SAN notation");
    await user.type(input, "a2a3{Enter}");
    expect(await screen.findByText(/6\. a3/)).toBeInTheDocument();
    expect(await screen.findByText(/last: Stockfish/)).toBeInTheDocument();
    expect(
      screen.getByText(/You are playing from the position before your move/),
    ).toBeInTheDocument();
  });

  it("lets the user switch to another past position", async () => {
    const user = userEvent.setup();
    renderRoute(<RevisitPage />, { route: "/u/demo/revisit", path: "/u/:username/revisit" });

    expect(await screen.findByText(/You played Re1/)).toBeInTheDocument();
    const picker = screen.getByRole("heading", { name: "Pick a past position" }).parentElement!;
    const bb3 = within(picker).getByRole("button", { name: /Bb3/ });
    await user.click(bb3);

    expect(await screen.findByText(/You played Bb3/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open in game review" })).toHaveAttribute(
      "href",
      "/games/1?ply=15",
    );
  });

  it("shows an empty state when the selected time class has no mistakes", async () => {
    const user = userEvent.setup();
    renderRoute(<RevisitPage />, { route: "/u/demo/revisit", path: "/u/:username/revisit" });

    expect(await screen.findByText(/You played Re1/)).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "rapid" }));
    expect(await screen.findByText("No positions to revisit")).toBeInTheDocument();
  });
});
