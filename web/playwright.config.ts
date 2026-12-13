import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  // Each test family has its own organization for every browser project.
  // Generate guide images sequentially to stabilize measured processing times.
  workers: process.env.CAPTURE || process.env.CAPTURE_GUIDES ? 1 : 2,
  use: { baseURL: process.env.BASE_URL, timezoneId: "Europe/Paris" },
  projects: ["fr", "en"].flatMap((locale) =>
    [true, false].map((mobile) => ({
      name: locale + (mobile ? "-mobile" : "-desktop"),
      use: {
        locale,
        viewport: mobile
          ? { width: 390, height: 844 }
          : { width: 1440, height: 900 },
      },
    })),
  ),
});
