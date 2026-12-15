import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fr, en } from "../src/i18n";

test("Recover one private Markdown import after a lost response and export the edited file with its image", async ({
  page,
  request,
}, info) => {
  test.setTimeout(60000);
  const project = info.project.name;
  const mobile = project.endsWith("mobile");
  const french = project.startsWith("fr");
  const t = french ? fr : en;
  const domain = project + ".markdown.atlas.example.com";
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const dialog = page.getByRole("dialog").last();
  const title = french ? "Permanence Atlas" : "Atlas on-call";
  const heading = french ? "Prise en charge" : "Response time";
  const image = readFileSync(process.env.FILES_DIR + "/notice.png").toString(
    "base64",
  );
  const text =
    "## " +
    heading +
    "\n\nIncident P1 · 15 minutes.\n\n![Atlas](data:image/png;base64," +
    image +
    ")";
  const file = dialog.getByLabel(t.markdownFile);
  const upload = async (content: string) =>
    file.setInputFiles({
      name: title + ".md",
      mimeType: "text/markdown",
      buffer: Buffer.from(content),
    });
  const capture = async (name: string) => {
    await page.evaluate(() => document.fonts.ready);
    for (const node of await page
      .locator("html,dialog[open],.articlePick,.articleCode,.draftEditor")
      .all())
      expect(
        await node.evaluate((el) => el.clientWidth >= el.scrollWidth),
      ).toBe(true);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + project + ".png",
        animations: "disabled",
      });
  };
  const owner = await (
    await request.post("/api/v1/session", {
      data: { email: "camille@" + domain, password: process.env.TEST_PASSWORD },
    })
  ).json();
  const drafts = "/api/v1/organizations/" + owner.selected + "/article-drafts";
  const limits = "/api/v1/organizations/" + owner.selected + "/import-limits";
  const setLimit = async (mib: number) => {
    expect(
      (
        await request.put(limits, {
          data: { file_mib: mib },
          headers: { "X-CSRF-Token": owner.csrf },
        })
      ).ok(),
    ).toBe(true);
  };
  await setLimit(1);
  await page.goto("/");
  await label(t.email).fill("lea@" + domain);
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  if (mobile) await button(t.menu).click();
  await button(t.documents).click();
  if (mobile) await button(t.browseFolders).click();
  await button(t.catalogueNew).click();
  await expect(button(t.markdownImport)).toBeDisabled();
  await label(t.audience).selectOption({ label: t.team + " · API" });
  await button(t.markdownImport).press("Enter");
  await expect(file).toBeFocused();
  await expect(page.locator("#markdown-help")).toContainText("1 " + t.mib);
  let submissions = 0;
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/article-drafts/markdown"))
      submissions++;
  });
  await upload("a".repeat(1024 ** 2 + 1));
  await expect(dialog.getByRole("alert")).toHaveText(t.file_limit);
  await expect(button(t.markdownStart)).toBeDisabled();
  expect(submissions).toBe(0);
  await setLimit(8);
  await page.keyboard.press("Escape");
  await expect(button(t.markdownImport)).toBeFocused();
  await button(t.markdownImport).press("Enter");
  await expect(page.locator("#markdown-help")).toContainText("8 " + t.mib);
  await upload("![Image](https://invalid.example/photo.png)");
  await button(t.markdownStart).press("Enter");
  await expect(dialog.getByRole("alert")).toHaveText(t.unsafe_article);
  await expect(dialog.getByLabel(t.draftTitle)).toHaveValue(title);
  expect((await (await page.request.get(drafts)).json()).total).toBe(0);
  await upload(text);
  await button(t.markdownStart).focus();
  await expect(button(t.markdownStart)).toBeInViewport({ ratio: 1 });
  await capture("article-import");
  let previous = "";
  await page.route(drafts + "/markdown", async (route) => {
    const request = route.request();
    expect(request.headers()["content-type"]).toMatch(
      /^multipart\/form-data; boundary=/,
    );
    expect(request.url()).not.toContain("?");
    const binary = request.postDataBuffer();
    expect(binary?.includes('name="content"; filename="blob"')).toBe(true);
    expect(binary?.includes(title + ".md")).toBe(false);
    expect(binary?.includes(text)).toBe(true);
    const key = request.headers()["idempotency-key"];
    if (!key) throw new Error("Missing operation key");
    if (!previous) {
      previous = key;
      expect((await route.fetch()).status()).toBe(201);
      return route.abort("failed");
    }
    expect(key).toBe(previous);
    return route.continue();
  });
  await button(t.markdownStart).press("Enter");
  await expect(dialog.getByRole("alert")).toHaveText(t.unavailable);
  await expect(dialog.getByLabel(t.draftTitle)).toHaveValue(title);
  await button(t.markdownStart).press("Enter");
  await expect(button(t.markdownStart)).toHaveCount(0);
  await expect(label(t.draftTitle)).toHaveValue(title);
  await expect(button(t.markdownImport)).toHaveCount(0);
  await expect(page.getByText(t.draftSaved)).toBeVisible();
  const summary = await (await page.request.get(drafts)).json();
  expect(summary.total).toBe(1);
  const url = drafts + "/" + summary.items[0].id;
  const saved = await (await page.request.get(url)).json();
  expect(saved.markdown).toContain("![Atlas](media/");
  await button(t.articlePreview).click();
  await expect(dialog.getByAltText("Atlas")).toBeVisible();
  await expect
    .poll(() =>
      dialog
        .getByAltText("Atlas")
        .evaluate(
          (el) => el instanceof HTMLImageElement && el.naturalWidth > 0,
        ),
    )
    .toBe(true);
  await button(t.articleMarkdown).click();
  const code = page.getByRole("textbox", {
    name: t.articleMarkdown,
    exact: true,
  });
  await code.fill(saved.markdown.replace("15 minutes", "20 minutes"));
  await expect(button(t.markdownExport)).toBeDisabled();
  await expect(button(t.markdownExport)).toBeEnabled();
  await expect(button(t.markdownExport)).toBeInViewport({ ratio: 1 });
  await button(t.markdownExport).focus();
  await capture("article-export");
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    button(t.markdownExport).press("Enter"),
  ]);
  expect(download.suggestedFilename()).toBe(title + ".md");
  const contents = readFileSync(await download.path(), "utf-8");
  expect(contents).toContain("20 minutes");
  expect(contents).toContain("![Atlas](data:image/png;base64,");
  expect(contents).not.toContain("media/");
  expect((await request.get(url + "/markdown?revision=2")).status()).toBe(404);
  expect((await page.request.get(url + "/markdown?revision=1")).status()).toBe(
    409,
  );
  await page.keyboard.press("Escape");
  await expect(page.locator(".draftResume")).toHaveCount(1);
});
