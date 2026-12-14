import { defineConfig } from "@playwright/test";
const group = process.env.RAG_BROWSER_GROUP ?? "all";
if (!["all", "core", "formats", "examples", "browsers"].includes(group)) {
  throw new Error("Unknown browser group");
}
const projects = ["fr", "en"].flatMap((locale) =>
  [true, false].map((mobile) => ({
    name: locale + (mobile ? "-mobile" : "-desktop"),
    use: {
      locale,
      viewport: mobile
        ? { width: 390, height: 844 }
        : { width: 1440, height: 900 },
    },
  })),
);

export default defineConfig({
  testDir: "tests",
  // Each test family has its own organization for every browser project.
  // Generate guide images sequentially to stabilize measured processing times.
  workers: process.env.CAPTURE || process.env.CAPTURE_GUIDES ? 1 : 2,
  use: { baseURL: process.env.BASE_URL, timezoneId: "Europe/Paris" },
  projects: projects.filter(({ name }) => {
    if (group === "all") return true;
    if (group === "examples") return name === "fr-mobile";
    if (group === "core") return name === "en-mobile";
    if (group === "formats") return name === "en-desktop";
    return name === "fr-desktop";
  }),
});
