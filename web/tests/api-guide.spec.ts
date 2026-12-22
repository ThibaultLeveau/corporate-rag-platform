import { showContents } from "./book-menu";
import operations from "../src/reference.json" with { type: "json" };
import { test, expect } from "@playwright/test";

test("Find API inputs and denials, navigate with the keyboard and preserve the section", async ({
  page,
}, info) => {
  const french = info.project.name.startsWith("fr");
  const lang = french ? "fr" : "en";
  await page.goto("/docs/api?lang=" + lang);
  const search = page.getByRole("searchbox");
  const nav = page.locator("aside nav");
  const article = page.getByRole("article");
  const title = page.getByRole("heading", { level: 1 });
  await expect(article.locator("h2").first()).toBeVisible();
  await search.fill("X-CSRF-Token");
  await expect(nav.locator('a[href="#setup"]')).toBeVisible();
  await search.fill("401");
  await expect(nav.locator('a[href="#guide-errors"]')).toBeVisible();
  await expect(nav.locator('a[href="#guide-index"]')).toBeVisible();
  await search.fill("401 unauthorized");
  await expect(nav.getByRole("link")).toHaveCount(1);
  await nav.locator('a[href="#guide-errors"]').click();
  await expect(article).toContainText("401 unauthorized");
  await expect(title).toBeFocused();
  await showContents(page);
  await search.fill("no_parameter_with_this_name");
  await expect(nav.getByRole("link")).toHaveCount(0);
  await page
    .getByRole("button", {
      name: french ? "Effacer la recherche" : "Clear search",
    })
    .click();
  await expect(search).toBeFocused();
  await expect(page.locator("aside input")).toHaveValue("");
  await search.fill("document_ids /answers");
  await expect(nav.getByRole("link")).toHaveCount(1);
  await search.press("Tab");
  await expect(nav.locator('a[href="#ask"]')).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(title).toBeFocused();
  await expect(title).toBeInViewport();
  await expect(article).toHaveAttribute("id", "ask");
  await expect(page.locator("aside input")).toHaveValue("");
  const input = (name: string) =>
    article.locator('[data-field="' + name + '"]');
  await expect(input("question")).toContainText(
    french ? "Obligatoire" : "Required",
  );
  await expect(input("org_id")).toContainText(french ? "Chemin" : "Path");
  await expect(input("document_ids")).toContainText("uuid[] | null");
  await expect(input("document_ids")).toContainText(
    french ? "Corps JSON" : "JSON body",
  );
  await expect(input("team_id")).toContainText(
    french ? "Facultatif" : "Optional",
  );
  await showContents(page);
  const current = nav.locator("[aria-current=page]");
  await expect(current).toHaveAttribute("href", "#ask");
  expect(
    await current.evaluate((link) => {
      const list = link.closest("nav")?.getBoundingClientRect();
      const bounds = link.getBoundingClientRect();
      return (
        list && bounds.top >= list.top - 1 && bounds.bottom <= list.bottom + 1
      );
    }),
  ).toBe(true);
  await expect(article.locator("pre")).toContainText("curl ");
  if (process.env.CAPTURE_GUIDES) {
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: "../docs/validation/api-" + info.project.name + ".png",
      animations: "disabled",
    });
  }
  await page.locator("header a[lang]").click();
  await expect(article).toHaveAttribute("id", "ask");
  await expect(input("question")).toContainText(
    french ? "Required" : "Obligatoire",
  );
  await showContents(page);
  await search.fill("include_subfolders GET");
  await nav.locator('a[href="#list_documents"]').click();
  await expect(input("include_subfolders")).toContainText(
    french ? "Query" : "Requête",
  );
  await page.goto("/docs/api?lang=" + lang + "#schedule_maintenance");
  await expect(input("expires_at")).toContainText("date-time | null");
  await expect(input("expires_at")).toContainText(
    french ? "Obligatoire" : "Required",
  );
  await article.locator('a[href="#guide-errors"]').click();
  await expect(article).toContainText("403 forbidden");
  await page.goto("/docs/api?lang=" + lang + "#guide-ocr");
  await expect(article).toHaveAttribute("id", "guide-ocr");
  await expect(article).toContainText("SOURCE_FORMAT=pdf");
  await expect(title).toBeInViewport();
  await article.locator('a[href="#read_review"]').click();
  await expect(article).toHaveAttribute("id", "read_review");
  await page.goBack();
  await expect(article).toHaveAttribute("id", "guide-ocr");
  await expect(title).toBeFocused();
  await expect(title).toBeInViewport();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await showContents(page);
  await search.fill("examples.transfer");
  const walkthrough = nav.locator('a[href="#guide-transfer-python"]');
  await expect(walkthrough).toBeVisible();
  await search.press("Tab");
  await expect(walkthrough).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(article).toHaveAttribute("id", "guide-transfer-python");
  await expect(title).toBeFocused();
  await expect(title).toBeInViewport();
  await expect(article.locator("pre")).toHaveText("make example-transfer");
  await expect(article).toContainText("missing=[2]");
  await expect(article).toContainText("149 € HT");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  if (process.env.CAPTURE_GUIDES) {
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: "../docs/validation/transfer-python-" + info.project.name + ".png",
      animations: "disabled",
    });
  }
  await article.locator('a[href="#read_upload"]').press("Enter");
  await expect(article).toHaveAttribute("id", "read_upload");
  await expect(input("upload_id")).toBeVisible();
  await showContents(page);
  await search.fill("examples.article");
  await search.press("Tab");
  await expect(nav.locator('a[href="#guide-article-python"]')).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(article).toHaveAttribute("id", "guide-article-python");
  await expect(title).toBeFocused();
  await expect(title).toBeInViewport();
  await expect(article.locator("pre")).toHaveText("make example-article");
  await expect(article).toContainText("409 draft_conflict");
  await expect(article).toContainText("Astreinte");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  if (process.env.CAPTURE_GUIDES) {
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: "../docs/validation/article-python-" + info.project.name + ".png",
      animations: "disabled",
    });
  }
  await article.locator('a[href="#compare_versions"]').press("Enter");
  await expect(article).toHaveAttribute("id", "compare_versions");
  await expect(input("against")).toBeVisible();
});
test("Map interface actions to the contract and recover filters after opening an operation", async ({
  page,
}, info) => {
  const french = info.project.name.startsWith("fr");
  const lang = french ? "fr" : "en";
  await page.goto("/docs/api?lang=" + lang + "#guide-interface");
  const article = page.getByRole("article");
  const title = article.getByRole("heading", { level: 1 });
  const filter = article.getByRole("searchbox");
  const mode = article.getByRole("combobox");
  const count = article.getByRole("status");
  const rows = article.locator("tbody tr");
  await expect(title).toBeFocused();
  await expect(count).toContainText(String(operations.length));
  await expect(rows).toHaveCount(10);
  await article
    .getByRole("button", { name: french ? "Suivant" : "Next", exact: true })
    .press("Enter");
  await expect(count).toContainText("11–20");
  await mode.selectOption("api");
  const apiOnly = [
    "dispatch_servicenow",
    "import_zip",
    "list_tags",
    "attachment_status",
    "search",
    "get_search_check",
  ];
  await expect(rows).toHaveCount(apiOnly.length);
  for (const id of apiOnly)
    await expect(article.locator("tbody a[href='#" + id + "']")).toBeVisible();
  await filter.fill("no_route_like_this");
  await expect(rows).toHaveCount(0);
  await article
    .getByRole("button", {
      name: french ? "Effacer les filtres" : "Clear filters",
    })
    .press("Enter");
  await expect(filter).toBeFocused();
  await expect(mode).toHaveValue("all");
  await mode.selectOption("automatic");
  await filter.fill("health");
  await expect(article.locator("tbody a[href='#health']")).toBeVisible();
  await mode.selectOption("action");
  await filter.fill("Idempotency-Key");
  await expect(rows).toHaveCount(10);
  await expect(article.locator("tbody a[href='#health']")).toHaveCount(0);
  await expect(article.locator("tbody a[href='#submit_item']")).toHaveText(
    french ? "Réessayer" : "Retry",
  );
  await expect(title).toBeInViewport();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  if (process.env.CAPTURE_GUIDES) {
    await page.evaluate(() => document.fonts.ready);
    await article.evaluate((element) =>
      element.scrollIntoView({ block: "start" }),
    );
    await page.screenshot({
      path: "../docs/validation/interface-map-" + info.project.name + ".png",
      animations: "disabled",
    });
  }
  const action = french ? "Envoyer la question" : "Send question";
  await filter.fill(action);
  await expect(rows).toHaveCount(1);
  await filter.press("Enter");
  await expect(article).toHaveAttribute("id", "ask");
  await expect(title).toBeFocused();
  const id = "ask_api_v1_organizations__org_id__answers_post";
  await expect(article).toContainText(id);
  await expect(article).toContainText(action);
  await expect(article).toContainText(
    french ? "Fournissez un UUID" : "Supply a UUID",
  );
  await page.goBack();
  await expect(filter).toHaveValue(action);
  await expect(mode).toHaveValue("action");
  await filter.fill(id);
  await expect(rows).toHaveCount(1);
  await article.locator("tbody a[href='#ask']").press("Enter");
  await article.locator("a[href='#guide-interface']").press("Enter");
  await expect(filter).toHaveValue(id);
  await page.locator("header a[lang]").click();
  await expect(title).toHaveText(
    french ? "Interface and API" : "Interface et API",
  );
  await expect(count).toContainText(String(operations.length));
  await showContents(page);
  await page.locator("aside").getByRole("searchbox").fill(id);
  await expect(page.locator("aside nav a")).toHaveCount(1);
});
