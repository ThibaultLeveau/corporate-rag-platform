import { test, expect } from "@playwright/test";
import { en, fr } from "../src/i18n";

test("Recover a saved extraction after an embedding outage", async ({
  page,
  request,
}, info) => {
  const project = info.project.name;
  const t = project.startsWith("fr") ? fr : en;
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  await page.goto("/");
  await page
    .getByLabel(t.email, { exact: true })
    .fill("camille@" + project + ".resume.atlas.example.com");
  await page
    .getByLabel(t.password, { exact: true })
    .fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await expect(
    page.getByRole("heading", { name: t.assistant, exact: true }),
  ).toBeVisible();
  const me = await (await page.request.get("/api/v1/session")).json();
  const documents = "/api/v1/organizations/" + me.selected + "/documents";
  const created = await page.request.post(documents, {
    headers: { "X-CSRF-Token": me.csrf },
    data: {
      title: "Support Atlas",
      format: "txt",
      content: Buffer.from("Checkpoint " + project).toString("base64"),
    },
  });
  expect(created.status()).toBe(202);
  const source =
    documents + "/" + (await created.json()).id + "/versions/1/diagnostic";
  const report = async () => (await page.request.get(source)).json();
  await expect.poll(report, { timeout: 14000 }).toMatchObject({
    state: "failed",
    error: "embedding_missing",
    extraction_saved: true,
    extraction_reused: false,
    retryable: true,
  });
  expect((await request.get(source)).status()).toBe(401);
  if (project.endsWith("mobile")) await button(t.menu).click();
  await button(t.documents).click();
  await button(t.importCenter).press("Enter");
  await button(t.monitor).press("Enter");
  const row = page
    .locator("button.monitorLine")
    .filter({ hasText: "Support Atlas" });
  await row.press("Enter");
  const modal = page.getByRole("dialog", { name: t.diagnostic });
  await expect(modal).toContainText(t.extractionSaved);
  await expect(modal).toContainText(t.extractionSavedHint);
  await button(t.retry).focus();
  await page.evaluate(() => document.fonts.ready);
  expect(
    await modal.evaluate(
      (e) =>
        e.scrollWidth <= e.clientWidth &&
        e.getBoundingClientRect().right <= innerWidth,
    ),
  ).toBe(true);
  if (process.env.CAPTURE)
    await page.screenshot({
      path: "public/guide/diagnostic-resume-" + project + ".png",
      animations: "disabled",
    });
  await page.keyboard.press("Enter");
  await expect(modal).toHaveCount(0);
  await expect.poll(report, { timeout: 14000 }).toMatchObject({
    state: "ready",
    runs: 2,
    extraction_saved: false,
    extraction_reused: true,
  });
  await row.press("Enter");
  await expect(modal).toContainText(t.extractionReused);
  await expect(button(t.retry)).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(row).toBeFocused();
});
