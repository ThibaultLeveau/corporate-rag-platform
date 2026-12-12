import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  workers: 1,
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
