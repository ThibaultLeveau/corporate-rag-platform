import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fr, en } from "../src/i18n";

test("Compare a selected page with its original and apply it before a separate approval", async ({
  page,
  request,
}, info) => {
  test.setTimeout(100000);
  page.setDefaultTimeout(7500);
  const mobile = info.project.name.endsWith("mobile");
  const t = info.project.name.startsWith("fr") ? fr : en;
  const domain = info.project.name + ".reread.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const combo = (name: string) =>
    page.getByRole("combobox", { name, exact: true });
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
  await button(t.readAgain).press("Enter");
  await expect(button(t.readStart)).toBeDisabled();
  const checkbox = page.getByRole("checkbox", {
    name: new RegExp(t.page + " 3"),
  });
  await expect(checkbox).toBeFocused();
  await checkbox.press("Space");
  await combo(t.readRule).selectOption("disabled");
  await expect(combo(t.captureLanguage)).toBeDisabled();
  await combo(t.readRule).selectOption("force");
  await combo(t.captureLanguage).selectOption("fr");
  await expect(button(t.readStart)).toBeEnabled();
  await screen("reread-mode");
  const started = page.waitForResponse(
    (r) => r.url().endsWith("/recognitions") && r.request().method() === "POST",
  );
  await button(t.readStart).press("Enter");
  const response = await started;
  expect(response.status()).toBe(202);
  expect((await response.json()).pages).toEqual([3]);
  await expect(page.getByText(t.readWait)).toBeVisible();
  await expect(open).toBeVisible({ timeout: 20000 });
  await page.reload();
  await expect(
    page.getByRole("heading", { name: t.assistant, exact: true }),
  ).toBeVisible();
  await nav(t.documents);
  await open.press("Enter");
  await expect(button(t.reviewApprove)).toHaveCount(0);
  await button(t.readCompare).press("Enter");
  await expect(dialog.last()).toContainText(t.readNone);
  const newLine = dialog.last().locator(".rereadFragment").last().locator("p");
  await expect(newLine).toHaveText(/^Annexe [AÀ]$/);
  const detected = await newLine.innerText();
  const original = await visual();
  expect((await request.get(original ?? "")).status()).toBe(401);
  const external = await request.post("/api/v1/session", {
    data: { email: "camille@" + domain, password: process.env.TEST_PASSWORD },
  });
  expect(external.ok()).toBeTruthy();
  expect((await request.get(original ?? "")).status()).toBe(404);
  await screen("reread-compare");
  await button(t.readDiscard).press("Enter");
  await expect(dialog.last()).toContainText(t.readRemove);
  await page.keyboard.press("Escape");
  await expect(button(t.readDiscard)).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(button(t.readCompare)).toBeFocused();
  await button(t.readCompare).press("Enter");
  await button(t.readApply).press("Enter");
  await expect(dialog.last()).toContainText(t.readReplace);
  await button(t.readConfirm).press("Enter");
  await expect(dialog).toHaveCount(1);
  await expect(dialog).toContainText(t.readApplied);
  await expect(dialog.locator(".coverageNotice")).toHaveCount(0);
  await expect(button(t.reviewApprove)).toBeVisible();
  await combo(t.reviewJump).selectOption("2");
  await expect(label(t.reviewText)).toHaveValue(detected);
  if (detected !== "Annexe A") {
    await label(t.reviewText).fill("Annexe A");
    await combo(t.correctionReason).selectOption("reference");
    await button(t.reviewSave).press("Enter");
    await expect(dialog.getByText(t.reviewSaved)).toBeVisible();
  }
  await expect(label(t.reviewText)).toHaveValue("Annexe A");
  await button(t.reviewApprove).press("Enter");
  await expect(dialog).toContainText(t.reviewQuestion);
  await button(t.reviewApprove).press("Enter");
  const row = page.locator(".docRow").filter({ hasText: title });
  await expect(row.locator(".green")).toBeVisible({ timeout: 20000 });
  await expect(row).not.toContainText(omitted);

  await button(title).press("Enter");
  await button(t.catalogueProcessing).press("Enter");
  await button(t.editPublished).press("Enter");
  await expect(dialog.last()).toContainText(t.copyHint);
  await page.keyboard.press("Escape");
  await expect(button(t.editPublished)).toBeFocused();
  await button(t.editPublished).press("Enter");
  await expect(dialog.last()).toContainText(title + " · v1");
  await screen("review-copy");
  const copy = page.waitForResponse(
    (r) => r.url().endsWith("/review-copy") && r.request().method() === "POST",
  );
  await button(t.startCopy).press("Enter");
  const queued = await copy;
  expect(queued.status()).toBe(202);
  const diagnostic = queued.headers()["location"];
  if (!diagnostic) throw new Error("Missing status URL");
  expect(diagnostic).toMatch(/\/versions\/2\/diagnostic$/);
  expect((await request.get(diagnostic)).status()).toBe(404);
  await expect(open).toBeVisible({ timeout: 20000 });
  await open.press("Enter");
  await expect(dialog.locator(".coverageNotice")).toHaveCount(0);
  await expect(dialog.locator(".reviewExcerpt")).toHaveText(
    "Incident P1 - 15 minutes",
  );
  await combo(t.reviewJump).selectOption("2");
  await expect(label(t.reviewText)).toHaveValue("Annexe A");
  if (mobile) await button(t.reviewOriginal).press("Enter");
  await visual();
  if (mobile) await button(t.reviewTranscript).press("Enter");
  await expect(button(t.readAgain)).toBeVisible();
  await button(t.reviewApprove).press("Enter");
  await expect(dialog).toContainText(t.reviewQuestion);
  await button(t.reviewApprove).press("Enter");
  await expect(row.locator(".green")).toBeVisible({ timeout: 20000 });
  await button(title).press("Enter");
  await button(t.catalogueProcessing).press("Enter");
  await expect(dialog.locator(".versionReport")).toContainText(
    title + " · v2",
    { timeout: 20000 },
  );
  await expect(button(t.editPublished)).toBeVisible();
  await page.keyboard.press("Escape");

  const scan = t === fr ? "Garde Atlas" : "Atlas shift";
  await button(t.import).press("Enter");
  await label(t.audience).selectOption({ label: t.team + " · API" });
  await label(t.files).setInputFiles({
    name: scan + ".png",
    mimeType: "image/png",
    buffer: readFileSync(process.env.FILES_DIR + "/notice.png"),
  });
  await expect(dialog.getByRole("alert")).toHaveText(t.formatNoCapture);
  await expect(
    dialog.getByRole("button", { name: t.import, exact: true }),
  ).toBeDisabled();
  const audience = await label(t.audience).inputValue();
  expect(audience).toMatch(/^t/);
  await page.keyboard.press("Escape");
  // Exercise recovery of a scan submitted by a client without preflight.
  const user = await (await page.request.get("/api/v1/session")).json();
  const upload = await page.request.post(
    "/api/v1/organizations/" + user.selected + "/documents",
    {
      headers: { "X-CSRF-Token": user.csrf },
      data: {
        title: scan,
        format: "png",
        team_id: audience.slice(1),
        content: readFileSync(process.env.FILES_DIR + "/notice.png", "base64"),
      },
    },
  );
  expect(upload.status()).toBe(202);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: t.assistant, exact: true }),
  ).toBeVisible();
  await nav(t.documents);
  const failed = page.locator(".docRow").filter({ hasText: scan });
  await expect(failed.locator(".red")).toBeVisible({ timeout: 20000 });
  await button(scan).press("Enter");
  await button(t.catalogueProcessing).press("Enter");
  await expect(dialog).toContainText(t.emptyScan);
  await button(t.readAgain).focus();
  await button(t.readAgain).scrollIntoViewIfNeeded();
  await screen("scan-recovery");
  await button(t.readAgain).press("Enter");
  await expect(combo(t.readRule).locator("option")).toHaveCount(2);
  const unread = dialog.last().getByRole("checkbox");
  await expect(unread).toBeFocused();
  await unread.press("Space");
  await combo(t.readRule).selectOption("force");
  await button(t.readStart).press("Enter");
  await expect(dialog).toHaveCount(1);
  await expect(dialog).toContainText(t.readWait);
  await button(t.reviewOpen).press("Enter", { timeout: 20000 });
  await expect(dialog.last()).toContainText(t.emptyScan);
  await expect(button(t.reviewApprove)).toHaveCount(0);
  await button(t.readCompare).press("Enter");
  await expect(dialog.last()).toContainText("15 minutes");
  await expect(button(t.readDrop)).toBeVisible();
  const originalScan = await visual();
  expect((await request.get(originalScan ?? "")).status()).toBe(404);
  await button(t.readApply).press("Enter");
  await expect(dialog.last()).toContainText(t.readRestore);
  await button(t.readConfirm).press("Enter");
  await expect(dialog).toHaveCount(2);
  await expect(dialog.last()).toContainText(t.readApplied);
  await combo(t.reviewJump).selectOption("2");
  await expect(label(t.reviewText)).toHaveValue(/15 minutes/);
  await button(t.reviewApprove).press("Enter");
  await expect(dialog.last()).toContainText(t.reviewQuestion);
  await button(t.reviewApprove).press("Enter");
  await expect(failed.locator(".green")).toBeVisible({ timeout: 20000 });
});
