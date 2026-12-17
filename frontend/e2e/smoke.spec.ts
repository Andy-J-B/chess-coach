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
});
