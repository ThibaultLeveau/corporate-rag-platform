import { test, expect } from "@playwright/test";
import { mkdirSync, writeFileSync, readFileSync } from "node:fs";
import { en, fr } from "../src/i18n";

test("Resume a folder after a lost response and resolve ZIP conflicts in the import center", async ({
  page,
  request,
}, info) => {
  test.setTimeout(80000);
  page.setDefaultTimeout(7500);
  const mobile = info.project.name.endsWith("mobile");
  const t = info.project.name.startsWith("fr") ? fr : en;
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const domain = info.project.name + ".imports.atlas.example.com";
  const nav = async (name: string) => {
    if (mobile) await button(t.menu).click();
    await button(name).click();
  };
  async function capture(name: string) {
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    for (const node of await page
      .locator(
        ".batchRows,.batchSummary,.batchToolbar,.batchDrop,.storagePolicy",
      )
      .all())
      expect(await node.evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(
        true,
      );
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + info.project.name + ".png",
        animations: "disabled",
      });
  }
  const dir = info.outputPath("Support");
  mkdirSync(dir + "/Équipe", { recursive: true });
  writeFileSync(dir + "/Agents.txt", "Service Atlas");
  writeFileSync(dir + "/Équipe/Relais.md", "# Contact\nPoste 150");
  writeFileSync(dir + "/Mémo.txt", "Procédure P1");
  await page.goto("/");
  await label(t.email).fill("camille@" + domain);
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await expect(
    page.getByRole("heading", { name: t.assistant, exact: true }),
  ).toBeVisible();
  const me = await (await page.request.get("/api/v1/session")).json();
  const org = "/api/v1/organizations/" + me.selected;
  await nav(t.settings);
  await label(t.limitCount).fill("180");
  await button(t.saveLimits).press("Enter");
  await expect(page.locator(".storagePolicy")).toContainText(t.saved);
  await page
    .locator(".storagePolicy")
    .evaluate((e) => e.scrollIntoView({ block: "center" }));
  await capture("import-limits");
  await nav(t.documents);
  await button(t.importCenter).press("Enter");
  await expect(page.getByText(t.batchEmpty, { exact: true })).toBeVisible();
  await button(t.batchNew).click();
  await label(t.pickDirectory).setInputFiles(dir);
  await expect(page.locator(".batchSelection")).toContainText(
    "Support/Équipe/Relais.md",
  );
  await button(t.prepareBatch).focus();
  await capture("import-start");
  await page.keyboard.press("Enter");
  await expect(page.locator(".importEntry")).toHaveCount(3);
  // Commit the first item, lose its response, then open a fresh page.
  await page.route(
    "**/imports/*/items/1",
    async (route) => {
      const result = await route.fetch();
      expect(result.ok()).toBe(true);
      await route.abort("failed");
    },
    { times: 1 },
  );
  await button(t.sendBatch + " (3)").click();
  await expect(page.getByRole("alert")).toHaveText(t.unavailable);
  const first = (await (await page.request.get(org + "/imports")).json())
    .items[0];
  expect(first.remaining).toBe(2);
  const url = org + "/imports/" + first.id;
  await request.post("/api/v1/session", {
    data: { email: "lea@" + domain, password: process.env.TEST_PASSWORD },
  });
  expect((await request.get(url)).status()).toBe(404);
  await page.reload();
  await nav(t.documents);
  await button(t.importCenter).press("Enter");
  await page.locator(".batchLine").first().click();
  await expect(page.locator(".entryStatus.ready")).toHaveCount(1, {
    timeout: 13000,
  });
  await button(t.batchRefresh).focus();
  await capture("import-resume");
  await label(t.browse).setInputFiles({
    name: "Agents.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("changed"),
  });
  await expect(page.getByRole("alert")).toHaveText(t.resume_mismatch);
  await label(t.pickDirectory).setInputFiles(dir);
  await button(t.sendBatch + " (2)").press("Enter");
  await expect(page.locator(".entryStatus.ready")).toHaveCount(3, {
    timeout: 15000,
  });
  expect(
    (await (await page.request.get(org + "/documents")).json()).total,
  ).toBe(3);
  await button(t.importCenter).click();
  await button(t.batchNew).click();
  const zipped = {
    name: "Support.zip",
    mimeType: "application/zip",
    buffer: readFileSync(process.env.FILES_DIR + "/bundle.zip"),
  };
  await label(t.pickZip).setInputFiles(zipped);
  await button(t.prepareBatch).focus();
  await capture("import-zip");
  await page.keyboard.press("Enter");
  const replace = label(t.batchAction + " · Support/Agents.txt");
  const duplicate = label(t.batchAction + " · Support/Copie.txt");
  await expect(replace).toHaveValue("skip");
  await expect(duplicate).toHaveValue("skip");
  await replace.selectOption("replace");
  await button(t.sendBatch + " (2)").focus();
  await capture("import-conflicts");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toContainText("Agents.txt (v1)");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button(t.sendBatch + " (2)").click();
  await button(t.batchReplace).click();
  await expect(page.locator(".entryStatus.ready")).toHaveCount(1, {
    timeout: 14000,
  });
  await expect(page.locator(".entryStatus.failed")).toHaveCount(1, {
    timeout: 14000,
  });
  await label(t.batchFilter).selectOption("batchAttention");
  await expect(page.locator(".importEntry")).toHaveCount(1);
  await button(t.retry).focus();
  await capture("import-monitor");
  // Hold the summary read after retry. The PUT receipt already supersedes
  // the failed status, even on a connection with a slow next request.
  let resume = () => {};
  const wait = new Promise<void>((resolve) => {
    resume = resolve;
  });
  await page.route(
    "**/imports/*/items/*",
    async (route) => {
      const response = await route.fetch();
      expect((await response.json()).state).toBe("pending");
      await page.route(
        "**/imports/*",
        async (read) => {
          await wait;
          await read.continue();
        },
        { times: 1 },
      );
      await route.fulfill({ response });
    },
    { times: 1 },
  );
  await page.keyboard.press("Enter");
  await expect(page.getByText(t.batchRetried, { exact: true })).toBeVisible();
  try {
    await expect(page.locator(".entryStatus.failed")).toHaveCount(0);
    await expect(page.locator(".batchSummary .batchBadge")).toHaveClass(
      /processing/,
    );
  } finally {
    resume();
  }
  await expect(page.locator(".entryStatus.failed")).toHaveCount(1, {
    timeout: 15000,
  });
  const docs = await (await page.request.get(org + "/documents")).json();
  expect(docs.total).toBe(4);
  expect(
    docs.items.find((d: { title: string }) => d.title === "Agents")?.published,
  ).toBe(2);
  await button(t.importCenter).click();
  await label(t.batchFilter).selectOption("attention");
  await expect(page.locator(".batchLine")).toHaveCount(1);
  await page.locator(".batchLine").click();
  await button(t.forgetBatch).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: t.forgetBatch, exact: true })
    .click();
  await expect(page.locator(".batchLine")).toHaveCount(0);
  expect(
    (await (await page.request.get(org + "/documents")).json()).total,
  ).toBe(4);
});
