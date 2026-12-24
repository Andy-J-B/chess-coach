import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { Layout } from "@/components/Layout";

function renderLayout(route: string, path: string) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <Routes>
        <Route element={<Layout />}>
          <Route path={path} element={<div>page</div>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe("Layout navigation", () => {
  it("keeps the current username in every nav link", () => {
    renderLayout("/u/bbb-toad/analysis", "u/:username/analysis");

    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute("href", "/u/bbb-toad");
    expect(screen.getByRole("link", { name: "Analysis" })).toHaveAttribute(
      "href",
      "/u/bbb-toad/analysis",
    );
    expect(screen.getByRole("link", { name: "Review" })).toHaveAttribute(
      "href",
      "/u/bbb-toad/review",
    );
    expect(screen.getByRole("link", { name: "Play" })).toHaveAttribute("href", "/u/bbb-toad/play");
  });

  it("falls back to the last synced username outside a user route", () => {
    localStorage.setItem("chess-helper-username", "bbb-toad");
    renderLayout("/games/562", "games/:id");

    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute("href", "/u/bbb-toad");
    expect(screen.getByRole("link", { name: "Analysis" })).toHaveAttribute(
      "href",
      "/u/bbb-toad/analysis",
    );
  });
});
