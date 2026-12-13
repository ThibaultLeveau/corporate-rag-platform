import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fr, en } from "../src/i18n";

test("Flag a weak date inside a high-confidence invoice line", async ({
  page,
  request,
}, info) => {
  test.setTimeout(100000);
  page.setDefaultTimeout(7500);
  const mobile = info.project.name.endsWith("mobile");
  const t = info.project.name.startsWith("fr") ? fr : en;
  const domain = info.project.name + ".values.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const dialog = page.getByRole("dialog");
  const image = dialog.last().getByAltText(t.reviewVisual);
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
  await label(t.captureThreshold).fill("93");
  await button(t.captureSave).press("Enter");
  await expect(page.getByText(t.captureSaved)).toBeVisible();
  await nav(t.signOut);
  await login("lea");
  await nav(t.documents);
  const title = t === fr ? "Facture Atlas" : "Atlas invoice";
  await button(t.import).press("Enter");
  await label(t.audience).selectOption({ label: t.team + " · API" });
  await label(t.files).setInputFiles({
    name: title + ".png",
    mimeType: "image/png",
    buffer: readFileSync(process.env.FILES_DIR + "/invoice.png"),
  });
  await dialog.getByRole("button", { name: t.import, exact: true }).click();
  const open = button(t.reviewOpen + " · " + title);
  await expect(open).toBeVisible({ timeout: 20000 });
  const response = page.waitForResponse((r) =>
    new URL(r.url()).pathname.endsWith("/review"),
  );
  await open.press("Enter");
  const url = (await response).url();
  await expect(dialog.getByText(t.valueCompare)).toBeVisible();
  const date = "14/02/2026";
  const alert = page
    .getByRole("group", { name: t.valueAlerts, exact: true })
    .getByRole("button", { name: new RegExp(t.valueDate + " " + date) });
  await expect(alert).toBeVisible();
  if (mobile) await button(t.reviewOriginal).press("Enter");
  await visual();
  if (mobile) await button(t.reviewTranscript).press("Enter");
  await alert.press("Enter");
  const field = label(t.reviewText);
  await expect(field).toBeFocused();
  expect(
    await field.evaluate(
      (e) =>
        e instanceof HTMLTextAreaElement &&
        e.value.slice(e.selectionStart, e.selectionEnd),
    ),
  ).toBe(date);
  await screen("uncertain-value");
  const session = await request.post("/api/v1/session", {
    data: { email: "camille@" + domain, password: process.env.TEST_PASSWORD },
  });
  expect(session.ok()).toBeTruthy();
  expect((await request.get(url)).status()).toBe(404);
  await field.press("End");
  await field.press(".");
  await expect(alert).toHaveCount(0);
  if (mobile) await expect(button(t.reviewApprove)).toHaveCount(0);
  else await expect(button(t.reviewApprove)).toBeDisabled();
  await page
    .getByRole("combobox", { name: t.correctionReason, exact: true })
    .selectOption("wording");
  await button(t.reviewSave).press("Enter");
  await expect(dialog.getByText(t.reviewSaved)).toBeVisible();
  await expect(dialog.getByText(t.valueCompare)).toHaveCount(0);
  await button(t.reviewApprove).press("Enter");
  await expect(dialog).toContainText(t.reviewQuestion);
  await button(t.reviewApprove).press("Enter");
  await expect(page.locator(".docRow .green")).toBeVisible({ timeout: 20000 });

  await test.step("Compare a faint scan with the adjusted reading before and after publication", async () => {
    const paleTitle = t === fr ? "Délai de réponse" : "Response time";
    await button(t.import).press("Enter");
    await label(t.audience).selectOption({ label: t.team + " · API" });
    await label(t.files).setInputFiles({
      name: paleTitle + ".png",
      mimeType: "image/png",
      buffer: readFileSync(process.env.FILES_DIR + "/pale.png"),
    });
    await dialog.getByRole("button", { name: t.import, exact: true }).click();
    const examine = button(t.reviewOpen + " · " + paleTitle);
    await expect(examine).toBeVisible({ timeout: 20000 });
    await examine.press("Enter");
    await expect(field).toHaveValue("P1 sous 15 minutes");
    if (mobile) await button(t.reviewOriginal).press("Enter");
    const original = await visual();
    await expect(dialog).toContainText(t.scanBoth);
    const enhanced = dialog.getByAltText(t.scanAdjusted, { exact: true });
    const adjust = async () => {
      await button(t.scanShow).press("Enter");
      await expect(enhanced).toBeVisible();
      await expect
        .poll(() =>
          enhanced.evaluate(
            (img) => img instanceof HTMLImageElement && img.naturalWidth > 0,
          ),
        )
        .toBe(true);
      await expect(enhanced).toHaveAttribute(
        "src",
        original + "?enhanced=true",
      );
      await expect(button(t.scanBack)).toBeFocused();
    };
    await adjust();
    expect((await request.get(original ?? "")).status()).toBe(404);
    expect((await request.get(original + "?enhanced=true")).status()).toBe(404);
    await screen("scan-adjusted");
    await button(t.scanBack).press("Enter");
    expect(await visual()).toBe(original);
    await button(t.reviewApprove).press("Enter");
    await expect(dialog).toContainText(t.reviewQuestion);
    await button(t.reviewApprove).press("Enter");
    await expect(page.locator(".docRow .green")).toHaveCount(2, {
      timeout: 20000,
    });
    await label(t.pickFile + " · " + paleTitle).check();
    await button(t.askFrom).press("Enter");
    await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
    await label(t.question).fill(
      t === fr ? "Quel délai pour P1 ?" : "P1 response time?",
    );
    await expect(button(t.send)).toBeEnabled();
    await label(t.question).press("Enter");
    await expect(page.locator(".answer")).toContainText("15 minutes", {
      timeout: 20000,
    });
    await button(t.seeSource + " 1").press("Enter");
    await expect(dialog.locator("blockquote")).toHaveText("P1 sous 15 minutes");
    expect(await visual()).toBe(original);
    await adjust();
    expect((await request.get(original ?? "")).status()).toBe(404);
    expect((await request.get(original + "?enhanced=true")).status()).toBe(404);
    await screen("scan-adjusted-source");
    await page.keyboard.press("Escape");
    await expect(button(t.seeSource + " 1")).toBeFocused();
  });
});
