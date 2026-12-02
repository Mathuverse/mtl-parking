import { defineConfig } from "@playwright/test";

// End-to-end checks against a running server with the full city data loaded
// (`make web` locally, or BASE_URL=https://parking.mathuverse.dev). Uses the installed Chrome,
// so no browser download is needed.
export default defineConfig({
  testDir: "e2e",
  timeout: 30_000,
  reporter: [["list"]],
  use: {
    baseURL: process.env.BASE_URL ?? "http://localhost:8000",
    channel: process.env.PW_CHANNEL ?? "chrome",
    headless: true,
    viewport: { width: 1280, height: 800 },
    locale: "fr-CA",
    timezoneId: "America/Toronto",
  },
});
