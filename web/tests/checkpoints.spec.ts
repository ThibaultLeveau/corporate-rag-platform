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
  const heading = project.startsWith("fr") ? "Délai cible" : "Response time";
  const documents = "/api/v1/organizations/" + me.selected + "/documents";
  const created = await page.request.post(documents, {
    headers: { "X-CSRF-Token": me.csrf },
    data: {
      title: "Support Atlas",
      format: "csv",
      content: Buffer.from(
        "ID," +
          heading +
          "\n" +
          Array.from(
            { length: 8 },
            (_, i) => "P" + (i + 1) + "," + 15 * (i + 1) + " minutes",
          ).join("\n") +
          "\nP9,Checkpoint " +
          project,
      ).toString("base64"),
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
    embedding: {
      planned: 20,
      completed: 16,
      resumed: 0,
      saved: 16,
      tokens: null,
    },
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
  const usage = modal.locator(".embeddingUsage");
  await usage.locator("summary").press("Enter");
  await expect(usage).toContainText("16 / 20");
  await expect(usage.locator("dd")).toHaveText(["16", "0", "16", /^[0-9]/]);
  await expect(usage.getByText(t.embeddingTokens)).toHaveCount(0);
  await expect(button(t.retry)).toBeInViewport({ ratio: 1 });
  await expect(
    modal.getByRole("heading", { name: t.diagnostic }),
  ).toBeInViewport({ ratio: 1 });
  expect(await usage.evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(
    true,
  );
  if (process.env.CAPTURE)
    await page.screenshot({
      path: "public/guide/diagnostic-windows-" + project + ".png",
      animations: "disabled",
    });
  await modal.locator(".sourceCounts summary").press("Enter");
  await expect(modal.locator(".sourceCounts")).toContainText(t.diagPassages);
  await button(t.retry).press("Enter");
  await expect(modal).toHaveCount(0);
  await expect.poll(report, { timeout: 14000 }).toMatchObject({
    state: "ready",
    runs: 2,
    embedding: {
      planned: 20,
      completed: 4,
      resumed: 16,
      saved: 0,
      tokens: null,
    },
    extraction_saved: false,
    extraction_reused: true,
  });
  await row.press("Enter");
  await expect(modal).toContainText(t.extractionReused);
  await usage.locator("summary").press("Enter");
  await expect(usage).toContainText("20 / 20");
  await expect(usage.locator("dd")).toHaveText(["4", "16", "0", /^[0-9]/]);
  await expect(button(t.retry)).toHaveCount(0);
  await button(t.inspectBlocks).press("Enter");
  const inspector = page.getByRole("dialog", { name: t.sourceBlocks });
  await expect(inspector.locator("mark")).toHaveText("ID");
  for (let i = 0; i < 3; i++) await button(t.blockNext).press("Enter");
  await expect(inspector.locator("mark")).toHaveText("15 minutes");
  await expect(inspector).toContainText("P1 · " + heading);
  await expect(inspector).toContainText(t.cell + " B2");
  await expect(inspector).toContainText(t.nativeText);
  await expect(inspector).toContainText("4 / 20");
  for (const node of await inspector
    .locator(".blockPager,.sourceBlocks,.blockText,.normalizedText")
    .all())
    expect(await node.evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(
      true,
    );
  if (process.env.CAPTURE)
    await page.screenshot({
      path: "public/guide/source-blocks-" + project + ".png",
      animations: "disabled",
    });
  for (let i = 0; i < 7; i++) await button(t.blockNext).press("Enter");
  await expect(inspector).toContainText("11 / 20");
  await expect(button(t.blockNext)).toBeFocused();
  await button(t.blockPrevious).press("Enter");
  await expect(inspector).toContainText("10 / 20");
  await expect(button(t.blockPrevious)).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(button(t.inspectBlocks)).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(row).toBeFocused();
});
