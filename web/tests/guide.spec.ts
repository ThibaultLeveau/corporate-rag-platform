import { test, expect } from "@playwright/test";
import { fr, en } from "../src/tasks";
import operations from "../src/reference.json" with { type: "json" };
test("bilingual guides, links, screenshots and operator isolation", async ({
  page,
}, info) => {
  const french = info.project.name.startsWith("fr"),
    lang = french ? "fr" : "en";
  const tasks = french ? fr : en;
  await page.goto("/aide");
  for (const item of tasks) {
    await page.locator("aside a[href='#" + item.id + "']").click();
    const article = page.locator("article#" + item.id);
    await expect(article.locator("h1")).toContainText(item.title);
    const image = article.getByAltText(item.caption);
    await expect(image).toBeVisible();
    await expect
      .poll(() =>
        image.evaluate(
          (el) =>
            el instanceof HTMLImageElement &&
            el.complete &&
            el.naturalWidth > 0,
        ),
      )
      .toBe(true);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    const screenshot = "/guide/" + item.id + "-" + info.project.name + ".png";
    await expect(article.locator("figcaption a")).toHaveAttribute(
      "href",
      screenshot,
    );
    await expect(article.locator("figure > a")).toHaveAttribute(
      "href",
      screenshot,
    );
    expect(
      await image.evaluate(
        (img) => img instanceof HTMLImageElement && img.currentSrc,
      ),
    ).toContain(screenshot);
    if (item.id === "source" && process.env.CAPTURE_GUIDES) {
      await page.evaluate(() => document.fonts.ready);
      await article.evaluate((element) =>
        element.scrollIntoView({ block: "start" }),
      );
      await page.screenshot({
        path: "../docs/validation/guide-" + info.project.name + ".png",
        animations: "disabled",
      });
    }
  }
  await page.getByRole("searchbox").fill(tasks[0]?.title ?? "");
  await expect(page.locator("aside nav a")).toHaveCount(1);
  await page.locator("aside nav a").click();
  await page.locator("footer a").first().click();
  await expect(page.locator("article")).toHaveAttribute("id", "login");
  await page.locator("footer a").first().click();
  await expect(page.locator("article")).toHaveAttribute("id", "accept");
  await page.locator("header a[lang]").click();
  await expect(page.locator("article h1")).toContainText(
    (french ? en : fr)[0]?.title ?? "",
  );
  await page.goto("/docs/api");
  await expect(page.locator('a[href="/api/v1/openapi.json"]')).toBeVisible();
  for (const op of operations) {
    await page.locator("aside nav a[href='#" + op.id + "']").click();
    await expect(page.locator("article h1")).toContainText(op[lang]);
    await expect(page.locator("article pre")).toHaveText(op.curl);
  }
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  const response = await page.request.get("/docs/technique?lang=" + lang);
  expect(response.status()).toBe(404);
  expect(response.headers()["cache-control"]).toContain("no-store");
  const scripts = await page
    .locator("script[src]")
    .evaluateAll((list) => list.map((el) => el.getAttribute("src")));
  for (const script of scripts)
    if (script)
      expect(await (await page.request.get(script)).text()).not.toContain(
        "/docs/technique",
      );
});
test("recoverable error and keyboard navigation", async ({ page }, info) => {
  await page.goto("/");
  const login = page.locator("input[name=email]");
  await login.fill("demo@example.com");
  await page.keyboard.press("Tab");
  await expect(page.locator("input[name=password]")).toBeFocused();
  await page.route("**/api/v1/session", (route) =>
    route.fulfill({ status: 503, json: { code: "unavailable" } }),
  );
  await page.locator("input[name=password]").fill("fictitious");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert")).toContainText(
    info.project.name.startsWith("fr") ? "indisponible" : "unavailable",
  );
  await expect(login).toHaveValue("demo@example.com");
});
