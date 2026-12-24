import { expect, test } from "@playwright/test";

test("demo sync, dashboard, review and drills", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Find the patterns/ })).toBeVisible();

  await page.getByRole("button", { name: "Try the demo account" }).click();

  // Mock job advances one stage per poll (~1.5s each).
  await expect(page.getByRole("heading", { name: "demo" })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByRole("heading", { name: "Skill profile" })).toBeVisible();
  await expect(page.getByText(/Missed knight forks/)).toBeVisible();

  await page.getByRole("link", { name: "RookRaider" }).click();
  await expect(page.getByRole("heading", { name: /White vs RookRaider/ })).toBeVisible();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByText(/Ply 2 \/ 20/)).toBeVisible();
  await page.keyboard.press("End");
  await expect(page.getByText(/Ply 20 \/ 20/)).toBeVisible();

  await page.goto("/u/demo/drills");
  await expect(page.getByRole("heading", { name: "Drills" })).toBeVisible();
  await page.getByLabel("Move in UCI or SAN notation").fill("a2a3");
  await page.getByRole("button", { name: "Play" }).click();
  await expect(page.getByText(/Not best/)).toBeVisible();

  await page.getByLabel("Move in UCI or SAN notation").fill("e2e4");
  await page.getByRole("button", { name: "Play" }).click();
  await expect(page.getByText(/Correct: that is one of the engine's top moves/)).toBeVisible();

  await page.goto("/u/demo/openings");
  await expect(page.getByRole("heading", { name: "Openings", exact: true })).toBeVisible();
  await expect(page.getByRole("img", { name: "Opening trainer board" })).toBeVisible();
  await page.getByLabel("Move in UCI or SAN notation").fill("a3");
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect(page.getByText(/not in the Caro-Kann Defense book/)).toBeVisible();
  await page.getByLabel("Move in UCI or SAN notation").fill("e4");
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect(page.getByText(/e4 is in the Caro-Kann Defense book/)).toBeVisible();
  await page.getByRole("button", { name: "Reveal book moves" }).click();
  await expect(page.getByRole("note", { name: "Book moves" })).toBeVisible();
  await page.getByLabel("Move in UCI or SAN notation").fill("d4");
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect(page.getByText(/d4 is in the Caro-Kann Defense book/)).toBeVisible();
  await page.getByLabel("Move in UCI or SAN notation").fill("exd5");
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect(page.getByText(/exd5 is in the Caro-Kann Defense book/)).toBeVisible();
  await page.getByRole("button", { name: "Continue vs AI" }).click();
  await expect(page.getByRole("img", { name: "Opening continuation board" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Stockfish's top plays" })).toBeVisible();

  await page.goto("/u/demo/play");
  await expect(page.getByRole("heading", { name: "Play", exact: true })).toBeVisible();
  await expect(page.getByText("Approx. 1350")).toBeVisible();
  await page.getByRole("button", { name: "Start game" }).click();
  await expect(page.getByRole("img", { name: "Play vs AI board" })).toBeVisible();
  await expect(page.getByText("Opponent: Approx. 1350").first()).toBeVisible();
  await expect(page.getByText("Analysis: full-strength Stockfish")).toBeVisible();
});

test("analysis tab lists past games and shows game analysis with feature actions", async ({
  page,
}) => {
  await page.goto("/u/demo/analysis");
  await expect(page.getByRole("heading", { name: "Analysis", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: /White vs RookRaider/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Stockfish lines" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Study this opening" })).toHaveAttribute(
    "href",
    "/u/demo/openings?opening=italian-game&color=white",
  );

  await page.getByRole("button", { name: /Black vs PawnStorm9/ }).click();
  await expect(page.getByRole("heading", { name: /Black vs PawnStorm9/ })).toBeVisible();
  await page.getByRole("button", { name: "Next move" }).click();
  await expect(page.getByText(/Ply 2 \/ 20/)).toBeVisible();

  await page.getByRole("button", { name: "Continue vs Stockfish" }).click();
  await expect(page.getByRole("img", { name: "Continue vs Stockfish board" })).toBeVisible();
  await expect(page.getByText(/Continuing from move 2 of 20/)).toBeVisible();
});
