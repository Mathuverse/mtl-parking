import { expect, test } from "@playwright/test";

// A Plateau block on Rue Berri, near Rachel.
const POINT = { lon: -73.5794, lat: 45.5236 };

test("a click on a curb is answered, with its signs, quickly", async ({ page }) => {
  const firstLayer = page.waitForResponse((r) => r.url().includes("/api/stretches") && r.ok());
  await page.goto("/");
  await firstLayer; // the curbs of the first view are drawn
  await page.getByRole("button", { name: "Pas maintenant" }).click(); // the location question
  const box = (await page.locator(".map").boundingBox())!;
  const timings: number[] = [];
  for (const [dx, dy] of [[0, 0], [40, -30], [-60, 20], [80, 60], [-30, -70]]) {
    const close = page.getByRole("button", { name: "Fermer" });
    if (await close.isVisible()) await close.click();
    await expect(page.locator(".panel")).toHaveCount(0);
    const started = Date.now();
    await page.mouse.click(box.x + box.width / 2 + dx, box.y + box.height / 2 + dy);
    await expect(page.locator(".panel .verdict, .panel > p").first()).toBeVisible();
    timings.push(Date.now() - started);
  }
  console.log(`click -> answer visible (ms): ${timings.join(", ")}`);
  await expect(page.locator(".panel .signs li").first()).toBeAttached();
  expect(Math.max(...timings)).toBeLessThan(1000);
});

test("the spot answer names the street and both sides", async ({ request }) => {
  const r = await request.get(`/api/spot?lon=${POINT.lon}&lat=${POINT.lat}&at=2026-12-08T10:00`);
  expect(r.ok()).toBeTruthy();
  const body = await r.json();
  expect(body.sides.length).toBe(2);
  expect(body.sides[0].street).toContain("Berri");
});

test("English on request, French by default", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 }).or(page.getByText("Stationner ici? MTL").first())).toBeVisible();
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByText("Where can I park?")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
});
