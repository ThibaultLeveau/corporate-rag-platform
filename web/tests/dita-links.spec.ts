import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { en, fr } from "../src/i18n";

test("Follow a map pointer to the authorized DITA topic and lose it on withdrawal", async ({
  page,
}, info) => {
  test.setTimeout(65000);
  const project = info.project.name;
  const mobile = project.endsWith("mobile");
  const t = project.startsWith("fr") ? fr : en;
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const nav = async (name: string) => {
    if (mobile) await button(t.menu).click();
    await button(name).click();
  };
  await page.goto("/");
  await label(t.email).fill(
    "camille@" + project + ".ditalinks.atlas.example.com",
  );
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await expect(
    page.getByRole("heading", { name: t.assistant, exact: true }),
  ).toBeVisible();
  const me = await (await page.request.get("/api/v1/session")).json();
  const org = "/api/v1/organizations/" + me.selected;
  await nav(t.documents);
  await button(t.importCenter).press("Enter");
  await button(t.batchNew).click();
  await label(t.pickArchive).setInputFiles({
    name: "Atlas.zip",
    mimeType: "application/zip",
    buffer: readFileSync(process.env.FILES_DIR + "/dita.zip"),
  });
  await label(t.audience).selectOption({ label: t.common });
  await page.getByRole("checkbox", { name: t.batchPreviewOnly }).check();
  await button(t.prepareBatch).press("Enter");
  await button(t.transferArchive).press("Enter");
  await button(t.previewBatch + " (2)").press("Enter");
  await button(t.sendBatch).press("Enter");
  await expect(page.locator(".entryStatus.ready")).toHaveCount(2, {
    timeout: 16000,
  });
  await nav(t.assistant);
  await label(t.question).fill(
    t === fr
      ? "Quel délai pour le support P1 France ?"
      : "France P1 support delay?",
  );
  await label(t.question).press("Enter");
  await expect(page.locator(".answer")).toContainText("15 minutes");
  await expect(page.locator(".cite")).toHaveCount(1);
  const source = button(t.seeSource + " 1");
  const reply = page.waitForResponse(
    (r) =>
      r.url().includes("/references?offset=") &&
      r.request().method() === "POST",
  );
  await source.press("Enter");
  const first = await reply;
  const data = await first.json();
  expect(data.total).toBe(1);
  const target = data.items[0];
  expect(target.preview_only).toBe(true);
  const modal = page.getByRole("dialog").last();
  await expect(modal).toContainText(t.ditaMap + " · #fr");
  const links = modal.getByRole("region", { name: t.ditaLinks });
  const title = links.getByRole("button", {
    name: "support " + t.version + " 1 · " + t.previewOnly,
    exact: true,
  });
  await title.focus();
  await expect(title).toBeFocused();
  await title.press("Enter");
  await expect(links).toContainText(t.ditaTopic + " support · #fr");
  await expect(links).toContainText(t.line + " 14");
  await expect(links).toContainText("15 min.");
  await expect(modal.getByRole("link")).toHaveCount(0);
  await expect(modal).not.toContainText(
    /45 minutes|MASKED|support\.dita|example\.invalid/,
  );
  const inspect = links.getByRole("button", { name: t.viewSection });
  await inspect.press("Enter");
  const mark = links.locator("mark");
  await expect(mark).toBeFocused();
  await expect(mark).toBeInViewport({ ratio: 1 });
  await expect(links).toContainText("INC-0427");
  await page.evaluate(() => document.fonts.ready);
  for (const node of await page
    .locator("html,dialog[open],.ditaLinks,.sectionEvidence,.passage")
    .all())
    expect(await node.evaluate((el) => el.clientWidth >= el.scrollWidth)).toBe(
      true,
    );
  if (process.env.CAPTURE)
    await page.screenshot({
      path: "public/guide/dita-links-" + project + ".png",
      animations: "disabled",
    });
  await page.keyboard.press("Escape");
  await expect(source).toBeFocused();
  await source.press("Enter");
  await title.press("Enter");
  await expect(links).toContainText("15 min.");
  const removed = await page.request.delete(
    org + "/documents/" + target.document_id,
    { headers: { "X-CSRF-Token": me.csrf } },
  );
  expect(removed.ok()).toBe(true);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(links).toHaveCount(0);
  // Both passages were in the authorized model context, even though
  // only the map was cited. Revocation must hide the whole turn.
  await expect(modal).toHaveCount(0);
  await expect(page.locator(".answer")).toHaveCount(0);
  await expect(page.locator("body")).not.toContainText(/INC-0427|15 min/);
  const lookup = await page.request.post(first.url(), {
    headers: { "X-CSRF-Token": me.csrf },
    data: first.request().postDataJSON(),
  });
  expect(lookup.status()).toBe(200);
  expect(await lookup.json()).toEqual({ items: [], total: 0 });
});
