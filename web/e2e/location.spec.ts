import { expect, test } from "@playwright/test";

// Rue Berri at Roy (Plateau-Mont-Royal); Toronto is outside the map.
const BERRI = { latitude: 45.5205, longitude: -73.5742 };
const TORONTO = { latitude: 43.6532, longitude: -79.3832 };

test("a new visitor is asked, and their answer leads to the nearest street", async ({ browser }) => {
  const ctx = await browser.newContext({ geolocation: BERRI });
  const page = await ctx.newPage();
  await page.goto("/");
  const ask = page.getByRole("complementary", { name: "Utiliser votre position?" });
  await expect(ask).toBeVisible();
  await ctx.grantPermissions(["geolocation"]); // what the browser's prompt does on "Allow"
  const spot = page.waitForResponse((r) => r.url().includes("/api/spot"));
  await ask.getByRole("button", { name: "Utiliser ma position" }).click();
  expect((await spot).status()).toBe(200);
  await expect(page.locator(".panel .verdict").first()).toBeVisible();
  await ctx.close();
});

test("a visitor who already allowed it goes straight to their position", async ({ browser }) => {
  const ctx = await browser.newContext({ geolocation: BERRI, permissions: ["geolocation"] });
  const page = await ctx.newPage();
  const spot = page.waitForResponse((r) => r.url().includes("/api/spot"));
  await page.goto("/");
  expect((await spot).status()).toBe(200);
  await expect(page.getByRole("complementary", { name: "Utiliser votre position?" })).toHaveCount(0);
  await ctx.close();
});

test("'Not now' is remembered", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Pas maintenant" }).click();
  await page.reload();
  await page.waitForTimeout(500);
  await expect(page.getByRole("complementary", { name: "Utiliser votre position?" })).toHaveCount(0);
});

test("outside Montréal says so instead of answering", async ({ browser }) => {
  const ctx = await browser.newContext({ geolocation: TORONTO, permissions: ["geolocation"] });
  const page = await ctx.newPage();
  await page.goto("/");
  await page.getByRole("button", { name: "Ma position" }).click();
  await expect(page.getByRole("status")).toContainText("hors de la région de Montréal");
  await ctx.close();
});
