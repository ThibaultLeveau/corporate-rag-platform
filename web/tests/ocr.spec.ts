import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fr, en } from "../src/i18n";

test("Review scans before indexing, compare with the original and open a protected region", async ({
  page,
  request,
}, info) => {
  test.setTimeout(100000);
  page.setDefaultTimeout(7500);
  const mobile = info.project.name.endsWith("mobile");
  const t = info.project.name.startsWith("fr") ? fr : en;
  const domain = info.project.name + ".ocr.atlas.example.com";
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
  const languages = page.getByRole("combobox", {
    name: t.captureLanguage,
    exact: true,
  });
  await expect(languages).toHaveValue("fr+en");
  await languages.selectOption("auto");
  await expect(page.getByText(t.automaticRule)).toBeVisible();
  await languages.selectOption("en");
  await expect(page.getByText(t.automaticRule)).toHaveCount(0);
  await languages.selectOption("auto");
  await page
    .getByRole("combobox", { name: t.captureValidation, exact: true })
    .selectOption("scans");
  await label(t.captureLimit).fill("20");
  await button(t.captureSave).press("Enter");
  await expect(page.getByText(t.captureSaved)).toBeVisible();
  await page
    .locator(".capturePolicy")
    .evaluate((el) => el.scrollIntoView({ block: "center" }));
  await screen("capture-policy");
  await page.reload();
  await nav(t.settings);
  await expect(languages).toHaveValue("auto");
  await nav(t.signOut);
  await login("lea");
  await nav(t.documents);
  await button(t.import).press("Enter");
  await label(t.audience).selectOption({ label: t.team + " · API" });
  await label(t.files).setInputFiles({
    name: "Intervention Atlas.png",
    mimeType: "image/png",
    buffer: readFileSync(process.env.FILES_DIR + "/notice.png"),
  });
  await dialog.getByRole("button", { name: t.import, exact: true }).click();
  const open = button(t.reviewOpen + " · Intervention Atlas");
  await expect(open).toBeVisible({ timeout: 20000 });
  await button(t.importCenter).press("Enter");
  await button(t.monitor).press("Enter");
  await page
    .locator("button.monitorLine")
    .filter({ hasText: "Intervention Atlas" })
    .press("Enter");
  await expect(page.getByRole("dialog", { name: t.diagnostic })).toContainText(
    t.diagMin,
  );
  await button(t.reviewOpen).focus();
  const report = page.getByRole("dialog", { name: t.diagnostic });
  await expect(
    report.getByRole("heading", { name: t.diagnostic }),
  ).toBeInViewport({ ratio: 1 });
  expect(
    await button(t.reviewOpen).evaluate((element) => {
      const dialog = element.closest("dialog");
      if (!dialog) return false;
      const frame = dialog.getBoundingClientRect();
      const bounds = element.getBoundingClientRect();
      return frame.bottom - bounds.bottom >= 6 && bounds.top - frame.top >= 6;
    }),
  ).toBe(true);
  await screen("diagnostic-ocr");
  await page.keyboard.press("Enter");
  await expect(label(t.reviewText)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(button(t.reviewOpen)).toBeVisible();
  await page.keyboard.press("Escape");
  await button(t.importCenter).click();
  await expect(button(t.monitor)).toBeFocused();
  // Simulate moving directly to the document before the next browser paint.
  await page.locator(".importCenter .batchBack").evaluate(async (back) => {
    if (!(back instanceof HTMLButtonElement))
      throw new Error("Missing back button");
    back.focus();
    back.click();
    await Promise.resolve();
    if (!document.activeElement?.classList.contains("openImports"))
      throw new Error("Missing focus on return to Documents");
    const next = document.querySelector<HTMLButtonElement>(".reviewPrompt");
    if (!next) throw new Error("Missing review action");
    next.focus();
    await new Promise<void>((done) => requestAnimationFrame(() => done()));
  });
  await expect(open).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(label(t.reviewText)).toHaveValue("Intervention Atlas");
  await dialog
    .getByRole("button", { name: t.next, exact: true })
    .press("Enter");
  await expect(label(t.reviewText)).toHaveValue(/15 minutes/);
  if (mobile) await button(t.reviewOriginal).press("Enter");
  const url = await visual();
  expect(url).toMatch(/regions\/2$/);
  expect((await request.get(url ?? "")).status()).toBe(401);
  const loginResult = await request.post("/api/v1/session", {
    data: { email: "camille@" + domain, password: process.env.TEST_PASSWORD },
  });
  expect(loginResult.ok()).toBeTruthy();
  expect((await request.get(url ?? "")).status()).toBe(404);
  await button(t.reviewExpand).press("Enter");
  await expect(button(t.reviewReduce)).toBeFocused();
  await button(t.reviewReduce).press("Enter");
  if (mobile) await button(t.reviewTranscript).press("Enter");
  await label(t.reviewText).fill("Incident P1 : 15 minutes.");
  if (mobile) await expect(button(t.reviewApprove)).toHaveCount(0);
  else await expect(button(t.reviewApprove)).toBeDisabled();
  await expect(button(t.reviewSave)).toBeDisabled();
  await page
    .getByRole("combobox", { name: t.correctionReason, exact: true })
    .selectOption("wording");
  if (mobile) {
    await button(t.reviewOriginal).press("Enter");
    expect(await visual()).toBe(url);
    await button(t.reviewTranscript).press("Enter");
    await expect(label(t.reviewText)).toHaveValue("Incident P1 : 15 minutes.");
    await expect(
      page.getByRole("combobox", { name: t.correctionReason, exact: true }),
    ).toHaveValue("wording");
    await expect(label(t.reviewJump)).toHaveValue("2");
  }
  await button(t.reviewSave).focus();
  await screen("scan-review");
  await page.route("**/versions/*/review", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({ status: 503, json: { code: "unavailable" } })
      : route.continue(),
  );
  await button(t.reviewSave).press("Enter");
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(label(t.reviewText)).toHaveValue("Incident P1 : 15 minutes.");
  await page.unroute("**/versions/*/review");
  const decisions: string[] = [];
  await page.route("**/versions/*/review", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    decisions.push(route.request().headers()["idempotency-key"] ?? "");
    if (decisions.length !== 1) return route.continue();
    expect((await route.fetch()).status()).toBe(200);
    await route.abort("connectionreset");
  });
  await button(t.reviewSave).press("Enter");
  await expect(dialog.getByRole("alert")).toHaveText(t.deliveryUnknown);
  await expect(label(t.reviewText)).toHaveValue("Incident P1 : 15 minutes.");
  await button(t.reviewSave).focus();
  await screen("correction-recovery");
  await button(t.reviewSave).press("Enter");
  await expect(dialog.getByText(t.reviewSaved)).toBeVisible();
  expect(decisions[0]).toMatch(/^[a-f0-9-]{36}$/);
  expect(decisions).toEqual([decisions[0], decisions[0]]);
  await expect(
    dialog.getByText(t.reviewCorrected, { exact: true }),
  ).toBeVisible();
  const history = page.getByRole("dialog", {
    name: t.correctionHistory,
    exact: true,
  });
  await button(t.correctionHistory).press("Enter");
  await expect(history).toContainText(t.reasonWording);
  await expect(history.locator(".correctionCompare p").last()).toHaveText(
    "Incident P1 : 15 minutes.",
  );
  const proof = history.getByAltText(t.reviewVisual);
  await expect
    .poll(() =>
      proof.evaluate(
        (el) => el instanceof HTMLImageElement && el.naturalWidth > 0,
      ),
    )
    .toBe(true);
  const proofUrl = await proof.getAttribute("src");
  expect(proofUrl).toMatch(/corrections\/2\/region$/);
  expect((await request.get(proofUrl ?? "")).status()).toBe(404);
  await expect(button(t.correctionOlder)).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(button(t.correctionHistory)).toBeFocused();
  await button(t.reviewReject).press("Enter");
  await expect(dialog).toContainText(t.reviewRejectQuestion);
  await page.keyboard.press("Escape");
  await button(t.reviewApprove).press("Enter");
  await expect(dialog).toContainText(t.reviewQuestion);
  await button(t.reviewApprove).press("Enter");
  await expect(page.locator(".docRow .green")).toHaveCount(1, {
    timeout: 15000,
  });
  expect(decisions[2]).toMatch(/^[a-f0-9-]{36}$/);
  expect(decisions[2]).not.toBe(decisions[0]);
  await page.unroute("**/versions/*/review");
  await button(t.importCenter).press("Enter");
  await button(t.monitor).press("Enter");
  await page
    .locator("button.monitorLine")
    .filter({ hasText: "Intervention Atlas" })
    .press("Enter");
  await button(t.correctionHistory).press("Enter");
  await expect(history).toContainText(t.reasonWording);
  await expect(proof).toHaveAttribute("src", proofUrl ?? "");
  await expect
    .poll(() =>
      proof.evaluate(
        (el) => el instanceof HTMLImageElement && el.naturalWidth > 0,
      ),
    )
    .toBe(true);
  await page.keyboard.press("Escape");
  await expect(button(t.correctionHistory)).toBeFocused();
  await page.keyboard.press("Escape");
  await button(t.importCenter).press("Enter");
  await page.locator(".importCenter .batchBack").press("Enter");
  await label(t.pickFile + " · Intervention Atlas").check();
  await button(t.askFrom).press("Enter");
  await label(t.question).fill(
    t === fr
      ? "Quel délai pour un incident P1 ?"
      : "What is the response time for a P1 incident?",
  );
  await expect(button(t.send)).toBeEnabled();
  await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
  // Distinguish a missing submission or server failure from a rendering delay.
  // The actual request includes retrieval and generation, both time-bounded.
  const posted = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname.endsWith("/answers"),
    { timeout: 35000 },
  );
  await label(t.question).press("Enter");
  const reply = await posted;
  expect(reply.status()).toBe(200);
  expect(await reply.finished()).toBeNull();
  await expect(page.locator(".answer")).toContainText("15 minutes");
  await button(t.seeSource + " 1").press("Enter");
  await expect(dialog.locator("blockquote")).toHaveText(
    "Incident P1 : 15 minutes.",
  );
  expect(await visual()).toBe(url);
  await screen("scan-source");
  expect((await request.get(url ?? "")).status()).toBe(404);
  await page.keyboard.press("Escape");
  await expect(button(t.seeSource + " 1")).toBeFocused();

  await test.step("Check the native heading and a line spanning 80 PDF strips", async () => {
    const pdf = readFileSync(process.env.FILES_DIR + "/tiles.pdf");
    const title = "Relevé Atlas";
    await nav(t.documents);
    await button(t.import).press("Enter");
    await label(t.audience).selectOption({ label: t.team + " · API" });
    await label(t.files).setInputFiles({
      name: title + ".pdf",
      mimeType: "application/pdf",
      buffer: pdf,
    });
    await dialog.getByRole("button", { name: t.import, exact: true }).click();
    const review = button(t.reviewOpen + " · " + title);
    await expect(review).toBeVisible({ timeout: 20000 });
    await review.press("Enter");
    await expect(dialog.locator(".reviewExcerpt")).toHaveText("Atlas");
    await expect(label(t.reviewJump).locator("option")).toHaveCount(2);
    await dialog
      .getByRole("button", { name: t.next, exact: true })
      .press("Enter");
    await expect(label(t.reviewText)).toHaveValue(/15 minutes/);
    if (mobile) await button(t.reviewOriginal).press("Enter");
    const zone = await visual();
    expect(zone).toMatch(/regions\/2$/);
    expect((await request.get(zone ?? "")).status()).toBe(404);
    await button(t.reviewApprove).focus();
    await screen("mixed-pdf");
    await button(t.reviewApprove).press("Enter");
    await expect(dialog).toContainText(t.reviewQuestion);
    await button(t.reviewApprove).press("Enter");
    await expect(page.locator(".docRow .green")).toHaveCount(2, {
      timeout: 15000,
    });
    await label(t.pickFile + " · " + title).check();
    await button(t.askFrom).press("Enter");
    await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
    await label(t.question).fill(
      t === fr ? "Quel délai pour P1 ?" : "Response time for P1?",
    );
    await expect(button(t.send)).toBeEnabled();
    await label(t.question).press("Enter");
    await expect(page.locator(".answer")).toContainText("15 minutes", {
      timeout: 15000,
    });
    await expect(page.locator(".cite")).toHaveCount(1);
    await button(t.seeSource + " 1").press("Enter");
    await expect(dialog).toContainText(title);
    await expect(dialog.locator("blockquote")).toContainText("15 minutes");
    expect(await visual()).toBe(zone);
    expect((await request.get(zone ?? "")).status()).toBe(404);
    const original = await dialog.getByRole("link").getAttribute("href");
    expect(original).toBeTruthy();
    expect(
      (await (await page.request.get(original ?? "")).body()).equals(pdf),
    ).toBe(true);
    expect((await request.get(original ?? "")).status()).toBe(404);
  });
  await test.step("Inspect a four-page PDF and keep page diagnostics private", async () => {
    await page.keyboard.press("Escape");
    await nav(t.documents);
    const title = "Atlas 2026";
    await button(t.import).press("Enter");
    await label(t.audience).selectOption({ label: t.team + " · API" });
    await label(t.files).setInputFiles({
      name: title + ".pdf",
      mimeType: "application/pdf",
      buffer: readFileSync(process.env.FILES_DIR + "/layers.pdf"),
    });
    await dialog.getByRole("button", { name: t.import, exact: true }).click();
    await expect(button(t.reviewOpen + " · " + title)).toBeVisible({
      timeout: 20000,
    });
    await button(t.importCenter).press("Enter");
    await button(t.monitor).press("Enter");
    await page
      .locator("button.monitorLine")
      .filter({ hasText: title })
      .press("Enter");
    const report = page.waitForResponse((r) =>
      new URL(r.url()).pathname.endsWith("/pages"),
    );
    await button(t.pageReport).press("Enter");
    const response = await report;
    expect(response.status()).toBe(200);
    expect((await request.get(response.url())).status()).toBe(404);
    const sheet = page.getByRole("dialog", { name: t.pageReport, exact: true });
    await expect(sheet.getByRole("listitem")).toHaveCount(4);
    await expect(sheet).toContainText("4 / 4");
    for (const text of [t.nativeText, t.ocrText, t.pageBlank, t.pageMixed])
      await expect(sheet).toContainText(text);
    await expect(sheet.getByText(t.diagMin, { exact: false })).toHaveCount(2);
    const priority = sheet.getByRole("listitem").first();
    await expect(priority).toContainText(t.page + " 4");
    await expect(priority).toContainText(t.layerHidden);
    await expect(priority).toContainText(t.automaticLanguage + " · FR+EN");
    await expect(sheet).not.toContainText("15 minutes");
    await expect(sheet).toBeInViewport();
    await screen("diagnostic-pages");
    await page.keyboard.press("Escape");
    await expect(button(t.pageReport)).toBeFocused();
    await page.keyboard.press("Escape");
    await button(t.importCenter).press("Enter");
    await page.locator(".importCenter .batchBack").press("Enter");
    await button(t.reviewOpen + " · " + title).press("Enter");
    await expect(label(t.layerJump)).toBeVisible();
    await label(t.layerJump).selectOption("4");
    await expect(dialog).toContainText(t.layerHidden);
    await expect(dialog).not.toContainText("99 h");
    await expect(label(t.reviewText)).toHaveValue(/^Support 24 ?h$/);
    if (mobile) await button(t.reviewOriginal).press("Enter");
    const fourth = await visual();
    if (mobile) await button(t.reviewTranscript).press("Enter");
    expect(fourth).toMatch(/regions\/4$/);
    const exact = await label(t.reviewText).inputValue();
    await label(t.reviewText).fill(
      exact === "Support 24 h" ? "Support 24 h." : "Support 24 h",
    );
    await page
      .getByRole("combobox", { name: t.correctionReason, exact: true })
      .selectOption("spacing");
    await button(t.reviewSave).focus();
    await screen("layer-review");
    await button(t.reviewSave).press("Enter");
    await expect(
      dialog.getByText(t.reviewCorrected, { exact: true }),
    ).toBeVisible();
    await button(t.correctionHistory).press("Enter");
    await expect(history).toContainText(t.reasonSpacing);
    await expect(history.locator(".correctionCompare p").first()).toHaveText(
      exact,
    );
    await expect
      .poll(() =>
        proof.evaluate(
          (el) => el instanceof HTMLImageElement && el.naturalWidth > 0,
        ),
      )
      .toBe(true);
    await screen("correction-history");
    await page.keyboard.press("Escape");
    await expect(button(t.correctionHistory)).toBeFocused();
    await label(t.reviewJump).selectOption("2");
    await expect(label(t.reviewText)).toHaveValue("P1 sous 15 minutes");
    if (mobile) await button(t.reviewOriginal).press("Enter");
    const second = await visual();
    expect(second).toMatch(/regions\/2$/);
    await button(t.reviewApprove).press("Enter");
    await expect(dialog).toContainText(t.reviewQuestion);
    await button(t.reviewApprove).press("Enter");
    await expect(page.locator(".docRow .green")).toHaveCount(3, {
      timeout: 16000,
    });
    const after = await page.request.get(response.url());
    expect(await after.json()).toEqual(await response.json());
    await label(t.pickFile + " · " + title).check();
    await button(t.askFrom).press("Enter");
    await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
    await label(t.question).fill(
      t === fr ? "Quel délai pour P1 ?" : "P1 response time?",
    );
    await expect(button(t.send)).toBeEnabled();
    await label(t.question).press("Enter");
    await expect(page.locator(".answer")).toContainText("15 minutes", {
      timeout: 15000,
    });
    await button(t.seeSource + " 1").press("Enter");
    await expect(dialog).toContainText(title);
    await expect(dialog).toContainText(t.page + " 2");
    await expect(dialog.locator("blockquote")).toHaveText("P1 sous 15 minutes");
    expect(await visual()).toBe(second);
    expect((await request.get(second ?? "")).status()).toBe(404);
    await screen("layer-source");
    await page.keyboard.press("Escape");
  });

  await test.step("Read the third frame of an actual rotated TIFF and open the same region from its citation", async () => {
    const title = "Astreinte Atlas";
    await nav(t.documents);
    await button(t.import).press("Enter");
    await label(t.audience).selectOption({ label: t.team + " · API" });
    await label(t.files).setInputFiles({
      name: title + ".tiff",
      mimeType: "image/tiff",
      buffer: readFileSync(process.env.FILES_DIR + "/shift.tiff"),
    });
    await dialog.getByRole("button", { name: t.import, exact: true }).click();
    await expect(button(t.reviewOpen + " · " + title)).toBeVisible({
      timeout: 20000,
    });
    await button(t.importCenter).press("Enter");
    await button(t.monitor).press("Enter");
    await page
      .locator("button.monitorLine")
      .filter({ hasText: title })
      .press("Enter");
    const report = page.waitForResponse((r) =>
      new URL(r.url()).pathname.endsWith("/pages"),
    );
    await button(t.pageReport).press("Enter");
    const response = await report;
    expect(response.status()).toBe(200);
    expect((await request.get(response.url())).status()).toBe(404);
    const sheet = page.getByRole("dialog", { name: t.pageReport, exact: true });
    await expect(sheet.getByRole("listitem")).toHaveCount(3);
    await expect(sheet).toContainText("3 / 3");
    await expect(sheet.getByText(t.pageBlank, { exact: true })).toHaveCount(1);
    const third = sheet
      .getByRole("listitem")
      .filter({ hasText: t.page + " 3" });
    await expect(third).toContainText(t.ocrText);
    await expect(third).toContainText(t.automaticLanguage + " · FR+EN");
    await expect(third).toContainText(t.pageRotation);
    await expect(third).toBeInViewport({ ratio: 1 });
    await screen("tiff-pages");
    await page.keyboard.press("Escape");
    await expect(button(t.pageReport)).toBeFocused();
    await page.keyboard.press("Escape");
    await button(t.importCenter).press("Enter");
    await page.locator(".importCenter .batchBack").press("Enter");
    await button(t.reviewOpen + " · " + title).press("Enter");
    await label(t.reviewJump).selectOption("2");
    await expect(label(t.reviewText)).toHaveValue("P1 sous 15 minutes");
    if (mobile) await button(t.reviewOriginal).press("Enter");
    const original = await visual();
    expect(original).toMatch(/regions\/2$/);
    await button(t.reviewApprove).press("Enter");
    await expect(dialog).toContainText(t.reviewQuestion);
    await button(t.reviewApprove).press("Enter");
    await expect(page.locator(".docRow .green")).toHaveCount(4, {
      timeout: 16000,
    });
    await label(t.pickFile + " · " + title).check();
    await button(t.askFrom).press("Enter");
    await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
    await label(t.question).fill(
      t === fr ? "Quel délai pour P1 ?" : "P1 response time?",
    );
    await expect(button(t.send)).toBeEnabled();
    await label(t.question).press("Enter");
    await expect(page.locator(".answer")).toContainText("15 minutes", {
      timeout: 15000,
    });
    await button(t.seeSource + " 1").press("Enter");
    await expect(dialog).toContainText(title);
    await expect(dialog).toContainText(t.page + " 3");
    await expect(dialog.locator("blockquote")).toHaveText("P1 sous 15 minutes");
    expect(await visual()).toBe(original);
    expect((await request.get(original ?? "")).status()).toBe(404);
    await screen("tiff-source");
  });
});
