import { expect, test } from "@playwright/test";
import data from "./corners.json" with { type: "json" };

// The answer for the curb each corner's pole stands on, at five moments (docs/street-corners.md).
interface Side { status: string }

for (const c of data.corners) {
  test(`corner ${c.id}: ${c.street} (${c.borough})`, async ({ request }) => {
    const got: string[] = [];
    for (const at of data.times) {
      const r = await request.get(`/api/spot?lon=${c.lon}&lat=${c.lat}&at=${at}`);
      expect(r.ok()).toBeTruthy();
      const sides = (await r.json()).sides as Side[];
      // nearest side first: the pole stands on that curb
      got.push(sides[0]?.status ?? "none");
    }
    const want = "miss" in c && c.miss ? c.miss.app : c.expect;
    expect(got, "miss" in c && c.miss ? `known miss: ${c.miss.why}` : "matches the posted signs").toEqual(want);
  });
}
