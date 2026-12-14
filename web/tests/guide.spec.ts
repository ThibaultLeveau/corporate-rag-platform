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
    const recovery = article.locator("p").last();
    await expect(recovery).toHaveText(item.fix);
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
    if (process.env.CAPTURE_GUIDES && ["source", "login"].includes(item.id)) {
      await page.evaluate(() => document.fonts.ready);
      const login = item.id === "login";
      const target = login ? recovery : article;
      await target.evaluate((element) =>
        element.scrollIntoView({ block: "start" }),
      );
      const prefix = login ? "session" : "guide";
      await page.screenshot({
        path: "../docs/validation/" + prefix + "-" + info.project.name + ".png",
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
  await expect(page.locator("article")).toContainText("X-CSRF-Token");
  await page.locator('aside nav a[href="#guide-errors"]').click();
  for (const text of [
    "401 unauthorized",
    "403 csrf",
    "403 forbidden",
    "404 not_found",
  ])
    await expect(page.locator("article")).toContainText(text);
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
// Give each group the same time budget as the reference grows.
const groupSize = 48;
for (let start = 0; start < operations.length; start += groupSize) {
  const group = operations.slice(start, start + groupSize);
  test(`API examples, fields and links ${start + 1}–${start + group.length}`, async ({
    page,
  }, info) => {
    const lang = info.project.name.startsWith("fr") ? "fr" : "en";
    await page.goto("/docs/api");
    for (const op of group) {
      await page.locator("aside nav a[href='#" + op.id + "']").click();
      await expect(page.locator("article h1")).toContainText(op[lang]);
      await expect(page.locator("article pre")).toHaveText(op.curl);
      const tracking = page.locator("section[aria-labelledby=job-tracking]");
      if (op.status === "202") {
        await expect(tracking).toContainText("Location");
        await expect(tracking).toContainText("Retry-After");
        await expect(tracking).toContainText(
          lang === "fr" ? "Suivre le traitement" : "Track progress",
        );
        if (op.id === "create_search_check") {
          await expect(tracking).toContainText("changed");
          if (process.env.CAPTURE) {
            await page.evaluate(() => document.fonts.ready);
            await tracking.evaluate((el) =>
              el.scrollIntoView({ block: "center" }),
            );
            await page.screenshot({
              path: "public/guide/job-tracking-" + info.project.name + ".png",
              animations: "disabled",
            });
          }
        }
      } else await expect(tracking).toHaveCount(0);
      await expect(page.locator("article [data-field]")).toHaveCount(
        op.inputs.length,
      );
      await expect(page.locator("article .guideLinks a").first()).toBeVisible();
      await expect(
        page.locator('article a[href="#guide-errors"]'),
      ).toBeVisible();
      expect(
        await page
          .locator("article")
          .evaluate((el) => el.scrollWidth <= el.clientWidth),
        op.id,
      ).toBe(true);
    }
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  });
}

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
