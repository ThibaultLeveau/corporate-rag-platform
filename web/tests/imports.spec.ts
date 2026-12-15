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
        ".batchRows,.batchSummary,.transferNote,.entryActions,.batchToolbar,.batchDrop,.storagePolicy,.monitorViews,.monitorFilter,.monitorLine,.versionReport,.reportControls,.reportSummary,.reportRows,.importBounds,.importPlan,.planItems,.planCounts,.formatSummary,.attemptMetrics,.formatBreakdown,.batchSelection,.batchResult",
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
  const memo = Buffer.from(
    "<!--" + " ".repeat(3 * 1024 ** 2) + "--><p>Procédure P1</p>",
  );
  writeFileSync(dir + "/Mémo.html", memo);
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
  await label(t.limitFile).fill("64");
  await expect(page.getByText(t.extendedPolicy)).toBeVisible();
  await button(t.saveLimits).press("Enter");
  await expect(page.locator(".storagePolicy")).toContainText(t.saved);
  await page
    .locator(".storagePolicy")
    .evaluate((e) => e.scrollIntoView({ block: "center" }));
  await capture("import-limits");
  await nav(t.documents);
  await button(t.importCenter).press("Enter");
  await expect(page.getByText(t.batchEmpty, { exact: true })).toBeVisible();
  // Lose the first reply after commit. Both clicks belong to the same decision.
  await button(t.batchNew).click();
  await label(t.browse).setInputFiles({
    name: "Atlas.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Atlas"),
  });
  await label(t.audience).selectOption({ label: t.common });
  await expect(button(t.prepareBatch)).toBeEnabled();
  await button(t.prepareBatch).press("Enter");
  await button(t.cancelBatch).press("Enter");
  const cancel = button(t.confirmBatchCancel);
  let cancellationKey: string | null = null;
  await page.route(
    "**/imports/*/cancel?*",
    async (route) => {
      cancellationKey = await route.request().headerValue("Idempotency-Key");
      const result = await route.fetch();
      expect((await result.json()).skipped).toBe(1);
      await route.abort("connectionreset");
    },
    { times: 1 },
  );
  await cancel.press("Enter");
  await expect(page.getByRole("dialog").getByRole("alert")).toHaveText(
    t.deliveryUnknown,
  );
  expect(cancellationKey).toBeTruthy();
  await cancel.focus();
  await capture("import-recovery");
  const repeated = page.waitForRequest("**/imports/*/cancel?*");
  await cancel.press("Enter");
  expect(await (await repeated).headerValue("Idempotency-Key")).toBe(
    cancellationKey,
  );
  await expect(page.locator(".entryStatus.skipped")).toHaveCount(1);
  await button(t.forgetBatch).press("Enter");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: t.forgetBatch, exact: true })
    .press("Enter");
  await expect(page.getByText(t.batchEmpty, { exact: true })).toBeVisible();
  await button(t.batchNew).click();
  const zone = page.getByRole("group", { name: t.fileZone, exact: true });
  const paste = async (count = 1) => {
    await zone.focus();
    await zone.evaluate(
      (node, { data, copies }) => {
        const clipboardData = new DataTransfer();
        clipboardData.items.add(
          new File(
            [Uint8Array.from(atob(data), (c) => c.charCodeAt(0))],
            "image.png",
            { type: "image/png" },
          ),
        );
        for (let i = 0; i < copies; i++)
          node.dispatchEvent(
            new ClipboardEvent("paste", {
              bubbles: true,
              cancelable: true,
              clipboardData,
            }),
          );
      },
      {
        data: readFileSync(process.env.FILES_DIR + "/notice.png", "base64"),
        copies: count,
      },
    );
  };
  await label(t.browse).setInputFiles([
    {
      name: ".env",
      mimeType: "text/plain",
      buffer: Buffer.from("do not transmit"),
    },
    {
      name: "Notes.tmp",
      mimeType: "text/plain",
      buffer: Buffer.from("temporary"),
    },
    {
      name: "Catalogue.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("Catalogue"),
    },
  ]);
  await paste();
  await expect(page.locator(".batchSelection")).toContainText(
    t.hiddenEntries + " · 2",
  );
  await expect(page.locator(".batchSelection")).toContainText("Catalogue.txt");
  await expect(page.locator(".batchSelection")).not.toContainText(".env");
  await expect(page.locator(".batchSelection")).toContainText("Capture-1.png");
  await button(t.removeLocal + " · Catalogue.txt").focus();
  await button(t.prepareBatch).evaluate((b) =>
    b.scrollIntoView({ block: "end" }),
  );
  await expect(button(t.removeLocal + " · Catalogue.txt")).toBeInViewport({
    ratio: 1,
  });
  await capture("import-selection");
  await page.keyboard.press("Enter");
  await expect(zone).toBeFocused();
  // Two clipboard events in one turn must not overwrite one another.
  await paste(2);
  await expect(page.locator(".batchSelection li")).toHaveCount(3);
  await expect(page.locator(".batchSelection")).toContainText("Capture-3.png");
  await button(t.clearLocal).click();
  await label(t.pickDirectory).setInputFiles(dir);
  await expect(page.locator(".batchSelection")).toContainText(
    "Support/Équipe/Relais.md",
  );
  await expect(page.locator(".batchDrop")).toContainText("64 " + t.mib);
  await expect(page.locator(".batchDrop")).toContainText(
    t.otherFileLimit + " · 8 " + t.mib,
  );
  await expect(label(t.audience)).toHaveValue("-");
  await expect(button(t.prepareBatch)).toBeDisabled();
  await label(t.audience).selectOption({ label: t.common });
  await button(t.prepareBatch).focus();
  await expect(label(t.audience)).toBeInViewport({ ratio: 1 });
  await expect(button(t.prepareBatch)).toBeInViewport({ ratio: 1 });
  await expect(label(t.pickArchive)).toHaveCount(0);
  await capture("import-start");
  await page.keyboard.press("Enter");
  await expect(page.locator(".importEntry")).toHaveCount(3);
  await button(t.addSelection).press("Enter");
  const add = page.getByRole("dialog", { name: t.addSelection, exact: true });
  await expect(add).toBeVisible();
  await paste();
  await add.getByLabel(t.browse, { exact: true }).setInputFiles({
    name: "~$temp.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("hidden"),
  });
  await expect(add).toContainText(t.hiddenEntries + " · 1");
  await button(t.addToBatch).focus();
  await capture("import-add");
  const append = page.waitForRequest(
    (r) => r.method() === "POST" && r.url().endsWith("/items"),
  );
  await page.keyboard.press("Enter");
  const appended = await append;
  expect(
    appended.postDataJSON().files.map((f: { path: string }) => f.path),
  ).toEqual(["Capture-1.png"]);
  expect(appended.headers()["idempotency-key"]).toMatch(/^[a-f0-9-]{36}$/);
  await expect(page.locator(".importEntry")).toHaveCount(4);
  const remove = button(t.removeEntry + " · Capture-1.png");
  await remove.press("Enter");
  await expect(page.getByRole("dialog")).toContainText(t.removeEntryHint);
  await page.keyboard.press("Escape");
  await expect(remove).toBeFocused();
  await remove.press("Enter");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: t.removeEntry, exact: true })
    .press("Enter");
  await expect(page.locator(".importEntry")).toHaveCount(3);
  // Three slots in flight. Drop the reply for part 2 after fsync.
  await page.route(
    "**/uploads/*/parts/2",
    async (route) => {
      const result = await route.fetch();
      expect(result.ok()).toBe(true);
      await route.abort("failed");
    },
    { times: 1 },
  );
  await button(t.depositBatch + " (3)").click();
  await expect(page.getByRole("alert")).toHaveText(t.unavailable);
  const first = (await (await page.request.get(org + "/imports")).json())
    .items[0];
  expect(first.remaining).toBe(3);
  const url = org + "/imports/" + first.id;
  const interrupted = (await (await page.request.get(url)).json()).items[1];
  expect(interrupted).toMatchObject({
    path: "Support/Mémo.html",
    received_bytes: 3 * 1024 ** 2,
    state: "waiting",
  });
  const upload = org + "/uploads/" + interrupted.upload_id;
  expect((await (await page.request.get(upload)).json()).missing).toEqual([4]);
  await request.post("/api/v1/session", {
    data: { email: "lea@" + domain, password: process.env.TEST_PASSWORD },
  });
  expect((await request.get(url)).status()).toBe(404);
  expect((await request.get(upload)).status()).toBe(404);
  await page.reload();
  await nav(t.documents);
  await button(t.importCenter).press("Enter");
  await page.locator(".batchLine").first().click();
  await expect(page.locator(".entryStatus.staged")).toHaveCount(1);
  await expect(
    page.getByRole("progressbar", { name: t.depositBytes }),
  ).toHaveAttribute(
    "value",
    String(3 * 1024 ** 2 + Buffer.byteLength("Service Atlas")),
  );
  const format = new Intl.NumberFormat(t === fr ? "fr" : "en");
  await expect(page.locator(".transferNote")).toContainText(
    format.format(3 * 1024 ** 2 + 13) +
      " / " +
      format.format(
        memo.length + 13 + Buffer.byteLength("# Contact\nPoste 150"),
      ) +
      " " +
      t.byteUnit,
    { useInnerText: true },
  );
  await button(t.batchRefresh).focus();
  await capture("import-resume");
  await label(t.browse).setInputFiles({
    name: "Mémo.html",
    mimeType: "text/html",
    buffer: Buffer.alloc(memo.length, 32),
  });
  await expect(page.getByRole("alert")).toHaveText(t.resume_mismatch);
  await label(t.pickDirectory).setInputFiles(dir);
  const resumed: string[] = [];
  page.on("request", (r) => {
    const path = new URL(r.url()).pathname;
    if (path.startsWith(upload + "/parts/")) resumed.push(path);
  });
  await button(t.depositBatch + " (2)").press("Enter");
  await expect(page.locator(".entryStatus.staged")).toHaveCount(3);
  expect(resumed).toEqual([upload + "/parts/4"]);
  const discard = button(t.depositDiscard + " · Support/Agents.txt");
  await discard.press("Enter");
  await expect(page.getByRole("dialog")).toContainText(t.depositReset);
  await page.keyboard.press("Escape");
  await expect(discard).toBeFocused();
  expect(
    (await (await page.request.get(org + "/documents")).json()).total,
  ).toBe(0);
  const preview = button(t.previewBatch + " (3)");
  await preview.focus();
  await capture("import-stage");
  const modal = page.getByRole("dialog", { name: t.planTitle });
  const commits: string[] = [];
  page.on("request", (r) => {
    if (new URL(r.url()).pathname === url + "/commit")
      commits.push(r.headers()["idempotency-key"] ?? "");
  });
  // The response gets lost after the whole transaction has committed.
  await page.route(
    "**/imports/*/commit",
    async (route) => {
      const result = await route.fetch();
      expect(result.status()).toBe(202);
      expect(result.headers()["location"]).toBe(url);
      await route.abort("failed");
    },
    { times: 1 },
  );
  await preview.press("Enter");
  await expect(modal.getByRole("listitem")).toHaveCount(3);
  await expect(modal.getByText(t.planNew)).toBeVisible();
  expect(
    (await (await page.request.get(org + "/documents")).json()).total,
  ).toBe(0);
  await button(t.sendBatch).press("Enter");
  await expect(modal.getByRole("alert")).toHaveText(t.unavailable);
  expect((await (await page.request.get(url)).json()).remaining).toBe(0);
  await modal
    .getByRole("button", { name: t.retry, exact: true })
    .press("Enter");
  await expect(modal).toHaveCount(0);
  expect(commits[0]).toMatch(/^[a-f0-9-]{36}$/);
  expect(commits).toEqual([commits[0], commits[0]]);
  await page.reload();
  await nav(t.documents);
  await button(t.importCenter).press("Enter");
  await page.locator(".batchLine").first().click();
  await expect(page.locator(".entryStatus.ready")).toHaveCount(3, {
    timeout: 15000,
  });
  expect(
    (await (await page.request.get(org + "/documents")).json()).total,
  ).toBe(3);
  await expect(page.locator(".batchSummary")).toContainText(t.reportPublished);
  await button(t.importCenter).click();
  await button(t.batchNew).click();
  const ocr = async (enabled: boolean) => {
    const changed = await page.request.put(org + "/capture", {
      headers: { "X-CSRF-Token": me.csrf },
      data: { enabled, languages: "fr", threshold: 60 },
    });
    expect(changed.ok()).toBe(true);
  };
  await ocr(false);
  const zipped = {
    name: "Support.zip",
    mimeType: "application/zip",
    buffer: readFileSync(process.env.FILES_DIR + "/bundle.zip"),
  };
  await label(t.pickArchive).setInputFiles(zipped);
  await expect(zone).toBeFocused();
  await label(t.audience).selectOption({ label: t.common });
  const protectedBatch = page.getByRole("checkbox", {
    name: t.batchPreviewOnly,
  });
  await protectedBatch.press("Space");
  await expect(protectedBatch).toBeChecked();
  await button(t.prepareBatch).focus();
  await expect(label(t.audience)).toBeInViewport({ ratio: 1 });
  await expect(protectedBatch).toBeInViewport({ ratio: 1 });
  await expect(label(t.pickDirectory)).toHaveCount(0);
  let legacyUsed = false;
  page.on("request", (req) => {
    if (req.url().endsWith("/imports/zip")) legacyUsed = true;
  });
  await capture("import-zip");
  await page.keyboard.press("Enter");
  await expect(page.locator(".batchSummary")).toContainText(t.batchPreviewOnly);
  await expect(label(t.batchAction + " · Support.zip")).toHaveCount(0);
  await button(t.transferArchive).focus();
  await capture("archive-transfer");
  // A verified upload must be reopenable without retransferring local bytes.
  let parts = 0;
  page.on("request", (req) => {
    if (req.url().includes("/parts/") && req.method() === "PUT") parts++;
  });
  const archiveKeys = new Map<string, string[]>();
  page.on("request", (req) => {
    const suffix = req.url().split("/").at(-1);
    if (
      req.method() === "PUT" &&
      suffix &&
      ["upload", "complete", "expand"].includes(suffix)
    ) {
      archiveKeys.set(suffix, [
        ...(archiveKeys.get(suffix) ?? []),
        req.headers()["idempotency-key"] ?? "",
      ]);
    }
  });
  await page.route(
    "**/imports/*/expand",
    (route) => route.fulfill({ status: 503, json: { code: "unavailable" } }),
    { times: 1 },
  );
  await button(t.transferArchive).press("Enter");
  await expect(button(t.openArchive)).toBeEnabled();
  expect(parts).toBeGreaterThan(0);
  const completed = parts;
  await button(t.openArchive).press("Enter");
  await expect(button(t.previewBatch + " (4)")).toBeVisible();
  expect(parts).toBe(completed);
  for (const name of ["upload", "complete", "expand"])
    expect(archiveKeys.get(name)?.[0]).toBeTruthy();
  expect(archiveKeys.get("expand")).toHaveLength(2);
  expect(new Set(archiveKeys.get("expand")).size).toBe(1);
  expect(legacyUsed).toBe(false);
  const zipPreview = button(t.previewBatch + " (4)");
  const replace = label(t.batchAction + " · Support/Agents.txt");
  const duplicate = label(t.batchAction + " · Support/Copie.txt");
  await expect(replace).toHaveValue("skip");
  await expect(duplicate).toHaveValue("skip");
  await button(t.bulkCopy).press("Enter");
  await expect(replace).toHaveValue("copy");
  await expect(duplicate).toHaveValue("copy");
  await button(t.bulkSkip).press("Enter");
  await button(t.bulkVersions + " (1)").press("Enter");
  await expect(replace).toHaveValue("replace");
  await expect(duplicate).toHaveValue("skip");
  await expect(duplicate.locator('option[value="replace"]')).toBeDisabled();
  await expect(
    page.getByText(t.versionReserved + " · Support/Agents.txt", {
      exact: true,
    }),
  ).toBeVisible();
  await replace.selectOption("skip");
  await duplicate.selectOption("replace");
  await expect(replace.locator('option[value="replace"]')).toBeDisabled();
  await duplicate.selectOption("skip");
  await replace.selectOption("replace");
  await zipPreview.focus();
  await capture("import-conflicts");
  await page.keyboard.press("Enter");
  await expect(modal).toContainText("Agents · v2");
  await expect(modal).toContainText(t.planPdf);
  await expect(modal).toContainText(t.sameContent);
  await expect(modal).toContainText("Support/Consigne.png");
  await expect(modal.getByRole("listitem")).toHaveCount(4);
  await button(t.sendBatch).focus();
  await capture("import-preview");
  await page.keyboard.press("Escape");
  await expect(modal).toHaveCount(0);
  await expect(zipPreview).toBeFocused();
  await expect(duplicate).toHaveValue("skip");
  const changeLimits = async (file_mib: number, batch_files: number) => {
    const changed = await page.request.put(org + "/import-limits", {
      headers: { "X-CSRF-Token": me.csrf },
      data: { file_mib, batch_files },
    });
    expect(changed.ok()).toBe(true);
  };
  await changeLimits(20, 175);
  await zipPreview.press("Enter");
  await button(t.sendBatch).click();
  await expect(page.locator(".entryStatus.ready")).toHaveCount(1, {
    timeout: 14000,
  });
  await expect(page.locator(".entryStatus.failed")).toHaveCount(2, {
    timeout: 14000,
  });
  await changeLimits(64, 180);
  await label(t.batchFilter).selectOption("batchAttention");
  await expect(page.locator(".importEntry")).toHaveCount(2);
  const broken = page.locator(".importEntry").filter({ hasText: "Notice.pdf" });
  await expect(broken).toContainText(t.invalid_file);
  await expect(broken).toContainText(t.diagAnalysis);
  await expect(broken.getByRole("button")).toHaveCount(0);
  const image = page
    .locator(".importEntry")
    .filter({ hasText: "Consigne.png" });
  await expect(image).toContainText(t.ocr_disabled);
  await expect(image.getByRole("button", { name: t.retry })).toBeEnabled();
  await button(t.retry).focus();
  await capture("import-monitor");
  await expect(page.locator(".batchSummary")).toContainText(t.reportErrors);
  await button(t.reportOpen).press("Enter");
  const batchReport = page.getByRole("dialog", { name: t.reportTitle });
  const filter = batchReport.getByRole("combobox");
  await expect(filter).toBeFocused();
  await expect(filter).toHaveValue("attention");
  await expect(batchReport.getByRole("listitem")).toHaveCount(2);
  await expect(batchReport).toContainText("Support/Notice.pdf");
  await filter.selectOption("ready");
  await expect(batchReport).toContainText("Support/Agents.txt");
  await filter.selectOption("failed");
  await expect(batchReport).toContainText(t.reportErrors);
  const limits = batchReport
    .locator("summary")
    .filter({ hasText: t.appliedLimits })
    .first();
  await expect(limits).toBeVisible();
  await limits.press("Enter");
  const bounds = batchReport.getByRole("table", {
    name: t.appliedLimits + " · Support/Notice.pdf",
  });
  await expect(bounds).toBeVisible();
  await expect(bounds.getByRole("columnheader")).toHaveText([
    t.boundName,
    t.boundAdmission,
    t.boundSubmission,
  ]);
  await expect(bounds.getByRole("cell")).toHaveText([
    "64 " + t.mib,
    "20 " + t.mib,
    "64 " + t.mib,
    "64 " + t.mib,
    "256 " + t.mib,
    "256 " + t.mib,
    "180",
    "175",
  ]);
  await expect(limits).toBeFocused();
  await bounds.evaluate((node) => node.scrollIntoView({ block: "nearest" }));
  await expect(bounds).toBeInViewport({ ratio: 1 });
  await capture("import-report");
  await limits.press("Space");
  await expect(bounds).not.toBeVisible();
  await button("CSV").focus();
  for (const format of ["CSV", "JSON"]) {
    const waiting = page.waitForEvent("download");
    await button(format).press("Enter");
    const file = await waiting;
    expect(file.suggestedFilename()).toBe("import." + format.toLowerCase());
    const body = readFileSync(await file.path(), "utf8");
    expect(body).toContain("Support/Notice.pdf");
    expect(body).not.toContain("Support/Agents.txt");
    expect(body).not.toContain("PDF-Broken");
    if (format === "JSON")
      expect(JSON.parse(body)).toMatchObject({
        total: 2,
        outcome: "with_errors",
        items: [
          {
            retryable: false,
            error: "invalid_file",
            admission: { file_mib: 64 },
            submission: { file_mib: 20 },
          },
          { retryable: true, error: "ocr_disabled" },
        ],
      });
  }
  await expect(filter).toBeEnabled();
  await page.keyboard.press("Escape");
  await expect(button(t.reportOpen)).toBeFocused();
  await button(t.retry).focus();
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
      expect(await route.request().headerValue("Idempotency-Key")).toBeTruthy();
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
    await expect(page.locator(".entryStatus.failed")).toHaveCount(1);
    await button(t.stopProcessing).press("Enter");
    await expect(page.getByRole("dialog")).toContainText(t.stopProcessingHint);
    await button(t.stopProcessingAction).focus();
    await capture("import-stop");
    await page.keyboard.press("Escape");
    await expect(button(t.stopProcessing)).toBeFocused();
    await expect(page.locator(".batchSummary .batchBadge")).toHaveClass(
      /processing/,
    );
  } finally {
    resume();
  }
  await expect(page.locator(".entryStatus.failed")).toHaveCount(2, {
    timeout: 15000,
  });
  const docs = await (await page.request.get(org + "/documents")).json();
  expect(docs.total).toBe(5);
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
  ).toBe(5);
  await button(t.monitor).press("Enter");
  const jobs = page.locator("button.monitorLine");
  const views = page.getByRole("group", { name: t.diagFilter });
  await expect(jobs).toHaveCount(5);
  await expect(views).toContainText(t.failed);
  await expect(views).toContainText(t.ready);
  await expect(button(t.importCenter)).toBeFocused();
  await capture("ingestion");
  await button(t.metricFormats).press("Enter");
  const metrics = page.getByRole("dialog", { name: t.metricFormats });
  const txt = metrics.locator("summary").filter({ hasText: "TXT" });
  await expect(metrics).toContainText(t.metricMatched + " · 5");
  await expect(metrics.locator("summary")).toHaveCount(5);
  await txt.press("Enter");
  const peak = metrics.locator("details[open]").getByText(t.metricMemory);
  await expect(peak).toBeVisible();
  await expect(peak).toBeInViewport({ ratio: 1 });
  await capture("ingestion-metrics");
  await page.keyboard.press("Escape");
  await expect(button(t.metricFormats)).toBeFocused();
  const failure = jobs.filter({ hasText: "Consigne" });
  await views
    .getByRole("button", { name: new RegExp(t.failed) })
    .press("Enter");
  await expect(jobs).toHaveCount(2);
  await button(t.metricFormats).press("Enter");
  await expect(metrics.locator("summary")).toHaveCount(2);
  await expect(metrics.locator(".metricFailure")).toHaveText(["1", "1"]);
  await expect(txt).toHaveCount(0);
  await page.keyboard.press("Escape");
  await jobs.filter({ hasText: "Notice" }).press("Enter");
  await expect(page.getByRole("dialog")).toContainText(t.invalid_file);
  await expect(button(t.retry)).toHaveCount(0);
  await page.keyboard.press("Escape");
  await failure.press("Enter");
  const report = page.getByRole("dialog", { name: t.diagnostic });
  await expect(report.locator(".publicationRecord")).toHaveCount(0);
  await expect(report.locator(".phaseFailure")).toContainText(t.diagAnalysis);
  await expect(report).toContainText(t.probeNoIndex);
  await expect(button(t.testSearch)).toHaveCount(0);
  const target = docs.items.find(
    (item: { title: string }) => item.title === "Consigne",
  );
  const source = org + "/documents/" + target.id + "/versions/1/diagnostic";
  expect((await request.get(source)).status()).toBe(404);
  await button(t.metricRun).press("Enter");
  const run = page.getByRole("dialog", { name: t.metricRun, exact: true });
  const diagnostic = await (await page.request.get(source)).json();
  expect(diagnostic.processing_id).toMatch(/^[a-f0-9-]{36}$/);
  await expect(run.locator("code")).toHaveText(diagnostic.processing_id);
  await expect(run.getByText(t.metricMemory)).toBeInViewport({ ratio: 1 });
  await capture("ingestion-attempt");
  await page.keyboard.press("Escape");
  await expect(button(t.metricRun)).toBeFocused();
  await button(t.retry).focus();
  await capture("diagnostic-retry");
  await ocr(true);
  const retried = page.waitForRequest(
    (r) =>
      r.method() === "POST" && r.url().includes("/retry?expected_latest=1"),
  );
  await button(t.retry).press("Enter");
  expect((await (await retried).response())?.status()).toBe(202);
  await expect(report).toHaveCount(0);
  await expect
    .poll(async () => (await (await page.request.get(source)).json()).runs)
    .toBe(3);
  await views.getByRole("button", { name: new RegExp(t.ready) }).click();
  await expect(jobs).toHaveCount(4, { timeout: 14000 });
  await label(t.searchDocs).fill("Agents");
  await expect(jobs).toHaveCount(1);
  await jobs.press("Enter");
  await expect(report).toContainText(t.diagInput);
  await expect(report).toContainText("v2");
  const record = report.locator(".publicationRecord");
  await expect(record).toContainText(t.diagActivation);
  await expect(record).toContainText("Camille Durand");
  await expect(record.locator("time")).toHaveAttribute(
    "datetime",
    /^2026-03-17T09:08:00/,
  );
  await expect(record).toBeInViewport({ ratio: 1 });
  await capture("diagnostic");
  await button(t.testSearch).press("Enter");
  const check = page.getByRole("dialog", { name: t.testSearch, exact: true });
  await expect(check.locator("h3").first()).toHaveText("Agents · v2");
  await expect(check.locator("blockquote")).toContainText("Service Atlas");
  await page.keyboard.press("Escape");
  await expect(button(t.testSearch)).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(jobs).toBeFocused();
  await button(t.importCenter).click();
  await expect(button(t.monitor)).toBeFocused();
  // A second tab removes the receipt. Refocusing must also invalidate
  // the list behind the open report, including names and counters.
  await label(t.batchFilter).selectOption("");
  await expect(page.locator(".batchLine")).toHaveCount(1);
  await page.locator(".batchLine").first().click();
  await button(t.reportOpen).click();
  await expect(batchReport).toContainText("Support/Agents.txt");
  const forgotten = await page.request.delete(url, {
    headers: { "X-CSRF-Token": me.csrf },
  });
  expect(forgotten.ok()).toBe(true);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByRole("alert")).toHaveText(t.not_found);
  await expect(page.locator(".batchSummary,.importEntry")).toHaveCount(0);
  await expect(page.getByText("Support/Agents.txt")).toHaveCount(0);
});
