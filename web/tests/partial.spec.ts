import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fr, en } from "../src/i18n";

test("Confirm omitted pages and retain the warning in a citation and its history", async ({
  page,
  request,
}, info) => {
  test.setTimeout(100000);
  page.setDefaultTimeout(7500);
  const mobile = info.project.name.endsWith("mobile");
  const t = info.project.name.startsWith("fr") ? fr : en;
  const domain = info.project.name + ".partial.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const dialog = page.getByRole("dialog");
  const image = page.getByAltText(t.reviewVisual);
  async function nav(name: string) {
    if (mobile) await button(t.menu).click();
    await button(name).click();
  }
  async function login(name: string) {
    await label(t.email).fill(name + "@" + domain);
    await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
    await button(t.connect).click();
    await expect(
      page.getByRole("heading", { name: t.assistant, exact: true }),
    ).toBeVisible();
  }
  async function visual() {
    await expect(image).toBeVisible();
    await expect
      .poll(() =>
        image.evaluate(
          (el) => el instanceof HTMLImageElement && el.naturalWidth > 0,
        ),
      )
      .toBe(true);
    return image.getAttribute("src");
  }
  async function screen(name: string) {
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    if (await dialog.count())
      expect(
        await dialog.last().evaluate((el) => el.scrollWidth <= el.clientWidth),
      ).toBe(true);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + info.project.name + ".png",
        animations: "disabled",
      });
  }
  await page.goto("/");
  await login("camille");
  await nav(t.settings);
  await label(t.captureEnable).uncheck();
  await button(t.captureSave).press("Enter");
  await expect(page.getByText(t.captureSaved)).toBeVisible();
  await nav(t.signOut);
  await login("lea");
  await nav(t.documents);
  const title = t === fr ? "Permanence API" : "API on-call";
  await button(t.import).press("Enter");
  await label(t.audience).selectOption({ label: t.team + " · API" });
  const raw = readFileSync(process.env.FILES_DIR + "/partial.pdf");
  await label(t.files).setInputFiles({
    name: title + ".pdf",
    mimeType: "application/pdf",
    buffer: raw,
  });
  await dialog.getByRole("button", { name: t.import, exact: true }).click();
  const open = button(t.reviewOpen + " · " + title);
  await expect(open).toBeVisible({ timeout: 20000 });
  await open.press("Enter");
  const omitted = t.excludedPage + " 3";
  await expect(dialog.locator(".coverageNotice")).toContainText(omitted);
  await expect(dialog.locator(".reviewExcerpt")).toHaveText(
    "Incident P1 - 15 minutes",
  );
  await expect(dialog).not.toContainText("Annexe A");
  await button(t.reviewApprove).press("Enter");
  const accept = label(t.partialConsent);
  await expect(accept).not.toBeChecked();
  await expect(button(t.partialSubmit)).toBeDisabled();
  await expect(dialog).toContainText(t.partialApproval);
  await expect(dialog).toContainText(omitted);
  await accept.press("Space");
  await expect(button(t.partialSubmit)).toBeEnabled();
  await page.keyboard.press("Escape");
  await expect(dialog).toContainText(omitted);
  await button(t.reviewApprove).press("Enter");
  await expect(accept).not.toBeChecked();
  await accept.press("Space");
  await screen("partial-review");
  await button(t.partialSubmit).press("Enter");
  const row = page.locator(".docRow").filter({ hasText: title });
  await expect(row.locator(".green")).toBeVisible({ timeout: 16000 });
  await expect(row).toContainText(omitted);
  await label(t.pickFile + " · " + title).check();
  await button(t.askFrom).press("Enter");
  await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
  const question = t === fr ? "Quel délai pour P1 ?" : "P1 response time?";
  await label(t.question).fill(question);
  await expect(button(t.send)).toBeEnabled();
  await label(t.question).press("Enter");
  await expect(page.locator(".answer")).toContainText("15 minutes", {
    timeout: 15000,
  });
  await expect(page.locator(".reply .coverageNotice")).toContainText(omitted);
  await button(t.seeSource + " 1").press("Enter");
  await expect(dialog).toContainText(title);
  await expect(dialog.locator(".coverageNotice")).toContainText(omitted);
  await expect(dialog.locator("blockquote")).toHaveText(
    "Incident P1 - 15 minutes",
  );
  const original = await visual();
  expect((await request.get(original ?? "")).status()).toBe(401);
  const external = await request.post("/api/v1/session", {
    data: { email: "camille@" + domain, password: process.env.TEST_PASSWORD },
  });
  expect(external.ok()).toBeTruthy();
  expect((await request.get(original ?? "")).status()).toBe(404);
  await screen("partial-source");
  const download = page.waitForEvent("download");
  await dialog.getByRole("link").click();
  expect(readFileSync(await (await download).path()).equals(raw)).toBe(true);
  await page.keyboard.press("Escape");
  await expect(button(t.seeSource + " 1")).toBeFocused();
  await button(t.past).click();
  await dialog.getByText(question, { exact: false }).first().click();
  await expect(page.locator(".reply .coverageNotice")).toContainText(omitted);
});
