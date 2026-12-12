import { test, expect } from "@playwright/test";
test("availability", async ({ page }, info) => {
  const fr = info.project.name.startsWith("fr");
  await page.goto("/status");
  await expect(page.getByRole("status")).toHaveText(
    fr ? "Service disponible" : "Service available",
  );
  await page.evaluate(() => document.fonts.ready);
  if (process.env.CAPTURE)
    await page.screenshot({
      path: "public/guide/status-" + info.project.name + ".png",
    });
  await page.route("**/api/v1/health", (route) =>
    route.fulfill({ status: 503 }),
  );
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toHaveText(
    fr ? "Service indisponible" : "Service unavailable",
  );
  await page.goto("/docs/api");
  await expect(page.getByText("OpenAPI")).toBeVisible();
});
