import { chooseSection, showContents } from "./book-menu";
import { test, expect } from "@playwright/test";
import { fr, en } from "../src/tasks";
import operations from "../src/reference.json" with { type: "json" };
// Give each group the same time budget as the reference grows.
const groupSize = 48;
for (let start = 0; start < fr.length; start += groupSize) {
  test(`Help topics and screenshots ${start + 1}–${Math.min(start + groupSize, fr.length)}`, async ({
    page,
  }, info) => {
    const tasks = info.project.name.startsWith("fr") ? fr : en;
    await page.goto("/aide");
    for (const item of tasks.slice(start, start + groupSize)) {
      await chooseSection(page, item.id);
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
          path:
            "../docs/validation/" + prefix + "-" + info.project.name + ".png",
          animations: "disabled",
        });
      }
    }
  });
}
test("bilingual guides, links, screenshots and operator isolation", async ({
  page,
}, info) => {
  const french = info.project.name.startsWith("fr"),
    lang = french ? "fr" : "en";
  const tasks = french ? fr : en;
  await page.goto("/aide");
  await chooseSection(page, "login");
  await showContents(page);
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
  await expect(
    page.locator('article a[href="/aide?lang=' + lang + '#library-ingestion"]'),
  ).toBeVisible();
  await chooseSection(page, "guide-errors");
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
for (let start = 0; start < operations.length; start += groupSize) {
  const group = operations.slice(start, start + groupSize);
  test(`API examples, fields and links ${start + 1}–${start + group.length}`, async ({
    page,
  }, info) => {
    const lang = info.project.name.startsWith("fr") ? "fr" : "en";
    await page.goto("/docs/api");
    for (const op of group) {
      await chooseSection(page, op.id);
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
      if (op.id === "upload_illustration" || op.id === "import_markdown") {
        const inputs = page.locator("article .guideInputs");
        await expect(inputs.locator("caption")).toContainText(
          "multipart/form-data",
        );
        await expect(inputs.locator('[data-field="content"]')).toHaveCount(2);
        await expect(
          inputs.locator('[data-field="content"]').first(),
        ).toContainText("binary");
        await expect(
          inputs.locator('[data-field="content"]').last(),
        ).toContainText("byte");
        if (process.env.CAPTURE_GUIDES && op.id === "upload_illustration") {
          await page.evaluate(() => document.fonts.ready);
          await page
            .locator("article #parameters")
            .evaluate((el) => el.scrollIntoView({ block: "start" }));
          await page.screenshot({
            path:
              "../docs/validation/editor-form-" + info.project.name + ".png",
            animations: "disabled",
          });
        }
      }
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
test("Browse the nine library chapters and resume a step without loading the API reference", async ({
  page,
}, info) => {
  const french = info.project.name.startsWith("fr");
  const lang = french ? "fr" : "en";
  const hub = "#library-ingestion";
  const app = "/aide?lang=" + lang;
  const guide = page.getByRole("article");
  const title = guide.getByRole("heading", { level: 1 });
  const search = page.getByRole("searchbox");
  const scripts = new Set<string>();
  page.on("response", (response) => {
    if (response.request().resourceType() === "script")
      scripts.add(response.url());
  });
  await page.goto(app);
  const home = page.locator('aside a[href="' + hub + '"]');
  await expect(home).toHaveText(
    french ? "Bibliothèque et ingestion" : "Library and ingestion",
  );
  await home.press("Enter");
  await expect(title).toBeFocused();
  await expect(title).toBeInViewport();
  const links = guide.locator("ol a");
  await expect(links).toHaveCount(9);
  const paths = await links.evaluateAll((items) =>
    items.map((item) => item.getAttribute("href")),
  );
  const checkWidth = async () => {
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    expect(await guide.evaluate((el) => el.clientWidth >= el.scrollWidth)).toBe(
      true,
    );
  };
  const capture = async (name: string) => {
    if (!process.env.CAPTURE_GUIDES) return;
    await page.evaluate(() => document.fonts.ready);
    await guide.evaluate((element) =>
      element.scrollIntoView({ block: "start" }),
    );
    await page.screenshot({
      path: "../docs/validation/" + name + "-" + info.project.name + ".png",
      animations: "disabled",
    });
  };
  await checkWidth();
  await capture("library-guide");
  for (const [index, href] of paths.entries()) {
    if (!href) throw Error("Missing chapter link");
    await guide.locator('ol a[href="' + href + '"]').press("Enter");
    await expect(title).toBeFocused();
    await expect(title).toContainText(index + 1 + ".");
    await checkWidth();
    await expect(guide.locator("ol a").first()).toBeVisible();
    await guide
      .locator('a[href="' + hub + '"]')
      .first()
      .press("Enter");
    await expect(guide).toHaveAttribute("id", hub.slice(1));
    await expect(links).toHaveCount(9);
  }
  await showContents(page);
  await search.fill(french ? "importer un repertoire" : "import a directory");
  await page.locator('aside nav a[href="#library-import"]').press("Enter");
  await expect(page.locator("aside input")).toHaveValue("");
  await expect(title).toHaveText(
    french ? "3. Importer un répertoire" : "3. Import a directory",
  );
  await capture("library-import");
  await guide
    .locator('a[href="#library-import/import-preview"]')
    .press("Enter");
  const image = guide.locator("figure img");
  await expect(image).toBeVisible();
  await expect(guide.locator("figure > a")).toHaveAttribute(
    "href",
    "/guide/import-preview-" + info.project.name + ".png",
  );
  await expect(guide).toContainText(
    french ? "nouvelle version" : "new version",
  );
  await checkWidth();
  await page.goBack();
  await expect(guide).toHaveAttribute("id", "library-import");
  await page.goForward();
  await expect(guide).toHaveAttribute("id", "library-import/import-preview");
  await page.reload();
  await expect(image).toBeVisible();
  await page.locator("header a[lang]").click();
  await expect(guide).toHaveAttribute("id", "library-import/import-preview");
  await expect(image).toHaveAttribute(
    "src",
    "/guide/import-preview-" + (french ? "en" : "fr") + "-desktop.png",
  );
  await expect(title).toBeFocused();
  await guide.locator("footer a").first().press("Enter");
  await expect(guide).toHaveAttribute("id", "library-import/import-conflicts");
  await expect(title).toBeFocused();
  await showContents(page);
  await search.fill("missing_task_in_library");
  await expect(page.locator("aside nav a")).toHaveCount(0);
  await page.locator("aside nav button").press("Enter");
  await expect(search).toBeFocused();
  await chooseSection(page, "folders");
  await expect(guide).toHaveAttribute("id", "folders");
  expect(scripts.size).toBeGreaterThan(1);
  for (const url of scripts) {
    const source = await (await page.request.get(url)).text();
    expect(source).not.toContain("/docs/technique");
    expect(source).not.toContain("curl -sS --fail-with-body");
    expect(source).not.toContain("examples.transfer");
    expect(source).not.toContain("/api/v1/organizations/{org_id}/answers");
  }
});
test("An interrupted workspace download leaves a keyboard retry and restores the session", async ({
  page,
}, info) => {
  const login = await page.request.post("/api/v1/session", {
    data: {
      email: "camille@" + info.project.name + ".guide.atlas.example.com",
      password: process.env.TEST_PASSWORD,
    },
  });
  expect(login.ok()).toBe(true);
  const { csrf } = await login.json();
  try {
    // A module preload can fail before the browser requests the module again.
    const asset = "**/assets/workspace-*.js";
    await page.route(asset, (r) => r.abort("failed"));
    await page.goto("/");
    const alert = page.getByRole("alert");
    await expect(alert).toContainText(
      info.project.name.startsWith("fr") ? "indisponible" : "unavailable",
    );
    await page.unroute(asset);
    await page
      .getByRole("button", {
        name: info.project.name.startsWith("fr") ? "Réessayer" : "Retry",
        exact: true,
      })
      .press("Enter");
    await expect(
      page.getByRole("heading", { name: "Assistant", exact: true }),
    ).toBeVisible();
  } finally {
    await page.request.delete("/api/v1/session", {
      headers: { "X-CSRF-Token": csrf },
    });
  }
});

test("Browse every topic and reopen the current section from a deep link", async ({
  page,
}, info) => {
  const mobile = info.project.name.endsWith("mobile");
  const french = info.project.name.startsWith("fr");
  for (const [route, id] of [
    ["aide", "pdf-field"],
    ["docs/api", "ask"],
  ] as const) {
    await page.goto("/" + route);
    const nav = page.getByRole("navigation", {
      name: french ? "Sommaire" : "Contents",
    });
    await expect(nav).toBeVisible();
    const groups = nav.locator("details");
    const counts = await groups.evaluateAll((nodes) =>
      nodes.map((node) => [
        Number(node.querySelector("summary span")?.textContent),
        node.querySelectorAll("a").length,
      ]),
    );
    expect(counts.length).toBeGreaterThan(10);
    for (const [total, actual] of counts) expect(total).toBe(actual);
    if (process.env.CAPTURE_GUIDES) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path:
          "../docs/validation/menu-" +
          (route === "aide" ? "help" : "api") +
          "-" +
          info.project.name +
          ".png",
      });
    }
    await chooseSection(page, id);
    await page.reload();
    await expect(page.locator("article h1")).toBeFocused();
    await page.keyboard.press("End");
    const toggle = page.locator(".bookToggle");
    if (mobile) {
      await expect(toggle).toBeInViewport();
      await expect(toggle).toHaveAttribute("aria-expanded", "false");
    }
    await showContents(page);
    const selected = nav.locator('details[open] [aria-current="page"]');
    await expect(selected).toHaveAttribute("href", "#" + id);
    await expect(selected).toBeInViewport();
    if (mobile) {
      await selected.press("Escape");
      await expect(toggle).toBeFocused();
      await expect(toggle).toHaveAttribute("aria-expanded", "false");
    }
  }
});
