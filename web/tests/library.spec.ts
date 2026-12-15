import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Folder permissions, drag and keyboard moves, archive and assistant", async ({
  page,
  request,
}, info) => {
  test.setTimeout(90000);
  page.setDefaultTimeout(7500);
  const mobile = info.project.name.endsWith("mobile");
  const t = info.project.name.startsWith("fr") ? fr : en;
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const dialog = page.getByRole("dialog");
  const rail = page.getByRole("navigation", { name: t.folders, exact: true });
  const treeButton = (name: string) =>
    rail.getByRole("button", { name, exact: true });
  async function nav(name: string) {
    if (mobile) await button(t.menu).click();
    await button(name).click();
  }
  async function tree(name: string) {
    if (
      mobile &&
      (await button(t.browseFolders).getAttribute("aria-expanded")) === "false"
    )
      await button(t.browseFolders).click();
    await treeButton(name).press("Enter");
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
        await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth),
      ).toBe(true);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + info.project.name + ".png",
        animations: "disabled",
      });
  }
  await page.goto("/");
  await label(t.email).fill(
    "lea@" + info.project.name + ".library.atlas.example.com",
  );
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await nav(t.documents);
  await label(t.scope).selectOption({ label: t.branch + " · Ingénierie" });
  await button(t.import).press("Enter");
  await expect(label(t.audience)).toHaveValue("-");
  await expect(
    dialog.getByRole("button", { name: t.import, exact: true }),
  ).toBeDisabled();
  await page.keyboard.press("Escape");
  await label(t.scope).selectOption("");
  await button(t.newFolder).press("Enter");
  await expect(label(t.folderName)).toBeFocused();
  await expect(label(t.audience)).toHaveValue("-");
  await label(t.folderName).fill("Opérations");
  await expect(button(t.save)).toBeDisabled();
  await label(t.audience).selectOption({ label: t.team + " · API" });
  await expect(dialog.locator(".audiencePath")).toHaveText(
    "Atlas / Ingénierie / Plateforme / API",
  );
  await screen("folders");
  const foldersSent: string[] = [];
  await page.route(/\/organizations\/[^/]+\/folders$/, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    foldersSent.push(route.request().headers()["idempotency-key"] ?? "");
    if (foldersSent.length !== 1) return route.continue();
    expect((await route.fetch()).status()).toBe(201);
    await route.abort("connectionreset");
  });
  await button(t.save).press("Enter");
  await expect(dialog.getByRole("alert")).toHaveText(t.deliveryUnknown);
  await expect(label(t.folderName)).toHaveValue("Opérations");
  await button(t.save).focus();
  await screen("folder-recovery");
  await button(t.save).press("Enter");
  await expect(page.locator(".pathTrail")).toHaveText("APIOpérations");
  expect(foldersSent[0]).toMatch(/^[a-f0-9-]{36}$/);
  expect(foldersSent).toEqual([foldersSent[0], foldersSent[0]]);
  await button(t.newFolder).click();
  await expect(label(t.audience)).toBeDisabled();
  await label(t.folderName).fill("Astreinte");
  await button(t.save).click();
  await expect(page.locator(".pathTrail")).toContainText("Astreinte");
  expect(foldersSent[2]).toMatch(/^[a-f0-9-]{36}$/);
  expect(foldersSent[2]).not.toBe(foldersSent[0]);
  await button(t.import).click();
  await expect(label(t.audience)).toBeDisabled();
  await label(t.files).setInputFiles([
    {
      name: "Procédure P1.pdf",
      mimeType: "application/pdf",
      buffer: readFileSync(process.env.FILES_DIR + "/atlas.pdf"),
    },
    {
      name: "Téléphones de garde.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("Équipe de garde"),
    },
  ]);
  await dialog.getByRole("button", { name: t.import, exact: true }).click();
  await expect(page.locator(".docRow .green")).toHaveCount(2, {
    timeout: 15000,
  });
  const pick = (title: string) => label(t.pickFile + " · " + title);
  await pick("Procédure P1").press("Space");
  await pick("Téléphones de garde").check();
  await button(t.tags).click();
  await label(t.addTags).fill("support, procédure");
  await screen("tags");
  await button(t.save).click();
  await expect(page.locator(".fileTags")).toHaveCount(2);
  await tree("Opérations");
  await expect(label(t.subfolders)).toBeChecked();
  await expect(page.locator(".fileButton")).toHaveCount(2);
  await label(t.subfolders).uncheck();
  await expect(page.locator(".fileButton")).toHaveCount(0);
  await label(t.subfolders).check();
  await expect(page.locator(".fileButton")).toHaveCount(2);
  await label(t.catalogueSearch).fill("minutes");
  await expect(page.locator(".fileButton")).toHaveText(["Procédure P1"]);
  await button("Procédure P1").focus();
  const top = await page.evaluate(() => window.scrollY);
  await page.keyboard.press("Enter");
  await expect(dialog).toContainText("15 minutes");
  await button(t.catalogueBody).press("Enter");
  await expect(dialog.locator(".passage")).toHaveCount(2);
  await screen("catalogue-text");
  await button(t.catalogueProcessing).press("Enter");
  await expect(dialog).toContainText(t.diagInput);
  const passageRequest = page.waitForRequest((req) =>
    new URL(req.url()).pathname.endsWith("/passages"),
  );
  await button(t.testSearch).press("Enter");
  const parameters = new URL((await passageRequest).url()).searchParams;
  expect(parameters.get("folder_id")).toMatch(/^[a-f0-9-]{36}$/);
  expect(parameters.get("include_subfolders")).toBe("true");
  const check = page.getByRole("dialog", { name: t.testSearch, exact: true });
  await expect(check.locator(".checkScope")).toContainText("Opérations");
  await expect(check.locator(".checkScope")).toContainText(t.withChildren);
  await expect(check.locator("blockquote")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(button(t.testSearch)).toBeFocused();
  await button(t.catalogueAccess).press("Enter");
  await expect(dialog).toContainText("Atlas / Ingénierie / Plateforme / API");
  await expect(dialog).toContainText("Opérations / Astreinte");
  await expect(dialog).toContainText(t.catalogueGrant);
  await label(t.catalogueLang).fill("fr");
  await button(t.save).press("Enter");
  await expect(dialog).toContainText(t.catalogueSaved);
  await screen("catalogue-access");
  await page.keyboard.press("Escape");
  await expect(button("Procédure P1")).toBeFocused();
  expect(await page.evaluate(() => window.scrollY)).toBe(top);
  await expect(label(t.catalogueSearch)).toHaveValue("minutes");
  await button(t.moreFilters).press("Enter");
  await label(t.catalogueType).selectOption("pdf");
  await label(t.catalogueLang).selectOption("fr");
  await label(t.tags).selectOption("support");
  await expect(label(t.catalogueAuthor).locator("option")).toHaveCount(2);
  await label(t.catalogueAuthor).selectOption({ index: 1 });
  await label(t.catalogueStart).fill("2026-03-01");
  await label(t.catalogueEnd).fill("2026-02-28");
  await expect(button(t.applySelection)).toBeDisabled();
  await expect(dialog).toContainText(t.catalogueDates);
  await label(t.catalogueEnd).fill("2035-12-31");
  await expect(label(t.catalogueLang).locator("option:checked")).toContainText(
    "fr",
  );
  await expect(label(t.tags).locator("option:checked")).toContainText(
    "support",
  );
  await button(t.applySelection).focus();
  await screen("catalogue-filters");
  await button(t.applySelection).press("Enter");
  await expect(dialog).toHaveCount(0);
  await expect(page.locator(".fileButton")).toHaveText(["Procédure P1"]);
  await button("Procédure P1").press("Enter");
  await button(t.versions).press("Enter");
  await expect(dialog).toContainText(t.activeVersion);
  await page.keyboard.press("Escape");
  await expect(button(t.catalogueClear)).toBeVisible();
  await button(t.catalogueClear).press("Enter");
  await label(t.catalogueSearch).fill("");
  await expect(page.locator(".fileButton")).toHaveCount(2);
  await button(t.moreFilters).press("Enter");
  await label(t.tags).selectOption("support");
  await button(t.applySelection).press("Enter");
  await pick("Procédure P1").check();
  await expect(page.locator(".selectedRow")).toHaveCount(1);
  await expect(button(t.reviewPicks)).toBeEnabled();
  await screen("filter-library");
  if (!mobile) {
    await page.locator(".selectedRow").dragTo(treeButton("Opérations"));
    await expect(dialog).toContainText(t.destination);
    await expect(label(t.audience)).toHaveCount(0);
    await button(t.previewAccess).click();
    await expect(dialog).toContainText(t.scopeUnchanged);
    await button(t.confirmMove).click();
    await expect(dialog).toHaveCount(0);
    await tree("Opérations");
    await label(t.subfolders).uncheck();
    await expect(page.locator(".fileButton")).toHaveCount(1);
    await label(t.subfolders).check();
  } else await button(t.clearSelection).click();
  await expect(page.locator(".fileButton")).toHaveCount(2);
  await button(t.askFolder).click();
  await expect(page.locator(".folderSummary")).toContainText("Opérations");
  await label(t.question).fill(
    t === fr
      ? "Quel est le délai pour un incident P1 ?"
      : "What is the response time for a P1 incident?",
  );
  await button(t.chooseDocuments).click();
  await expect(label(t.subfolders)).toBeChecked();
  await expect(dialog.locator(".selectionRow")).toHaveCount(2);
  await screen("folder-scope");
  await button(t.applySelection).click();
  await expect(dialog).toHaveCount(0);
  await expect(button(t.send)).toBeEnabled();
  await label(t.question).press("Enter");
  await expect(page.locator(".answer")).toContainText("15 minutes");
  await button(t.newChat).click();
  await button(t.past).click();
  await dialog.locator(".historyItem button").first().click();
  await expect(dialog).toHaveCount(0);
  await expect(page.locator(".answer")).toContainText("15 minutes");
  await expect(page.locator(".folderSummary")).toContainText(t.withChildren);
  // Only the contributor's tag connects "support" to the P1 procedure.
  const question =
    t === fr
      ? "Quel délai annonce le support ?"
      : "What delay does support specify?";
  await label(t.question).fill(question);
  await label(t.question).press("Enter");
  await expect(page.locator(".answer")).toHaveCount(2);
  const answer = page.locator(".answer").last();
  await expect(answer).toContainText("15 minutes");
  await answer.locator(".cite").press("Enter");
  await expect(dialog).toContainText("Procédure P1");
  await expect(dialog).toContainText(t.page + " 2");
  await expect(dialog).toContainText("Incident P1 : 15 minutes.");
  await expect
    .poll(() =>
      dialog
        .locator(".regionImage img")
        .evaluate(
          (el) => el instanceof HTMLImageElement && el.naturalWidth > 0,
        ),
    )
    .toBe(true);
  await screen("tag-query");
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await nav(t.documents);
  await tree(t.subfolders + " · API");
  await tree(t.folderOptions + " · Opérations");
  await button(t.transfer).press("Enter");
  await expect(label(t.audience)).toHaveCount(0);
  await expect(dialog).toContainText(
    t.sourceAudience + " · " + t.team + " · API",
  );
  await page.keyboard.press("Escape");
  await tree(t.folderOptions + " · Opérations");
  await button(t.changeAudience).press("Enter");
  await expect(label(t.audience)).toBeFocused();
  await expect(label(t.audience)).toHaveValue("-");
  await expect(button(t.previewAccess)).toBeDisabled();
  await label(t.audience).selectOption({ label: t.branch + " · Ingénierie" });
  await button(t.previewAccess).press("Enter");
  await expect(dialog.locator("dd")).toHaveText(["1", "0"]);
  await expect(dialog).toContainText(t.planUntil);
  await expect(dialog).toContainText(t.incomingLinks);
  await expect(dialog).not.toContainText(t.outgoingLinks);
  await button(t.confirmAudience).focus();
  await expect(button(t.confirmAudience)).toBeFocused();
  await expect(button(t.confirmAudience)).toBeInViewport({ ratio: 1 });
  await screen("transfer");
  let attempts = 0;
  let previous = "";
  await page.route("**/library/moves", async (route) => {
    const command = route.request();
    expect(command.postDataJSON().intent).toBe("transfer");
    const id = await command.headerValue("Idempotency-Key");
    expect(id).toBeTruthy();
    attempts++;
    if (attempts === 1) {
      previous = id ?? "";
      const success = await route.fetch();
      expect(success.status()).toBe(200);
      await route.fulfill({ status: 503, json: { code: "unavailable" } });
    } else {
      expect(id).toBe(previous);
      await route.continue();
    }
  });
  await button(t.confirmAudience).press("Enter");
  await expect(dialog.getByRole("alert")).toHaveText(t.unavailable);
  await expect(dialog.locator("dd")).toHaveText(["1", "0"]);
  await button(t.confirmAudience).press("Enter");
  await expect(dialog).toHaveCount(0);
  expect(attempts).toBe(2);
  await expect(page.locator(".docRow .audience")).toHaveText([
    "Ingénierie",
    "Ingénierie",
  ]);
  await tree(t.subfolders + " · Ingénierie");
  await tree(t.folderOptions + " · Opérations");
  await button(t.archiveItems).click();
  await screen("archive");
  async function disconnectOnce(path: string) {
    const keys: string[] = [];
    await page.route(path, async (route) => {
      keys.push(route.request().headers()["idempotency-key"] ?? "");
      if (keys.length !== 1) return route.continue();
      expect((await route.fetch()).status()).toBe(200);
      await route.abort("connectionreset");
    });
    return keys;
  }
  const archived = await disconnectOnce("**/library/archive");
  await button(t.archiveItems).press("Enter");
  await expect(dialog.getByRole("alert")).toHaveText(t.deliveryUnknown);
  await button(t.archiveItems).press("Enter");
  await expect(dialog).toHaveCount(0);
  expect(archived[0]).toMatch(/^[a-f0-9-]{36}$/);
  expect(archived).toEqual([archived[0], archived[0]]);
  await expect(page.locator(".fileButton")).toHaveCount(0);
  await tree(t.catalogueArchive);
  await tree(t.archiveActions + " · Opérations");
  await button(t.reviewDeletion).press("Enter");
  await expect(dialog.locator("dd")).toHaveText(["2", "2"]);
  await expect(label(t.purgeCheck)).toBeFocused();
  await expect(button(t.purgeConfirm)).toBeDisabled();
  await expect(button(t.purgeConfirm)).toBeInViewport({ ratio: 1 });
  await screen("archive-purge");
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await tree(t.archiveActions + " · Opérations");
  await button(t.releaseItems).click();
  await expect(dialog).toHaveCount(0);
  expect(archived[2]).not.toBe(archived[0]);
  await tree(t.catalogueRecent);
  await expect(page.locator(".fileButton")).toHaveCount(2);
  await expect(page.locator(".viewNote")).toContainText(t.catalogueMonth);
  await screen("catalogue-views");
  await tree(t.catalogueAttention);
  await expect(page.locator(".fileButton")).toHaveCount(0);
  await tree(t.catalogueReview);
  await expect(page.locator(".fileButton")).toHaveCount(0);
  await tree(t.allDocs);
  await expect(page.locator(".fileButton")).toHaveCount(2);
  await tree(t.folderOptions + " · Opérations");
  await button(t.renameFolder).press("Enter");
  await label(t.folderName).fill("Opérations " + "A".repeat(80));
  await button(t.save).click();
  await expect(dialog).toHaveCount(0);
  if (mobile) await button(t.browseFolders).click();
  await expect(rail).toContainText("A".repeat(80));
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await tree(t.subfolders + " · Opérations " + "A".repeat(80));
  await tree(t.folderOptions + " · Astreinte");
  await button(t.delete).click();
  await button(t.delete).click();
  await expect(dialog.getByRole("alert")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  if (
    mobile &&
    (await button(t.browseFolders).getAttribute("aria-expanded")) === "true"
  )
    await button(t.browseFolders).click();
  const owner = await request.post("/api/v1/session", {
    data: {
      email: "camille@" + info.project.name + ".library.atlas.example.com",
      password: process.env.TEST_PASSWORD,
    },
  });
  expect(owner.ok()).toBe(true);
  const { selected, csrf } = await owner.json();
  const article = await request.post(
    "/api/v1/organizations/" + selected + "/documents",
    {
      headers: { "X-CSRF-Token": csrf },
      data: {
        title: "Accueil Atlas",
        format: "pdf",
        content: readFileSync(process.env.FILES_DIR + "/common.pdf").toString(
          "base64",
        ),
      },
    },
  );
  expect(article.ok()).toBe(true);
  // Keep the overflow fixture out of the help illustration.
  await tree(t.subfolders + " · Ingénierie");
  await expect(treeButton(t.folderOptions + " · Astreinte")).toHaveCount(0);
  await tree(t.commonOnly);
  await expect(page.locator(".docRow .green")).toHaveCount(1, {
    timeout: 15000,
  });
  await expect(page.locator(".fileButton")).toHaveText(["Accueil Atlas"]);
  await expect(label(t.subfolders)).toBeChecked();
  await screen("audience-roots");
  await button("Accueil Atlas").press("Enter");
  await expect(button(t.catalogueProcessing)).toHaveCount(0);
  await button(t.catalogueAccess).press("Enter");
  await expect(dialog).toContainText(t.catalogueNoGrant);
  await expect(label(t.catalogueLang)).toHaveCount(0);
  await page.keyboard.press("Escape");
  await button(t.askFolder).press("Enter");
  await expect(page.locator(".folderSummary")).toContainText(t.commonOnly);
  await label(t.question).fill(
    t === fr
      ? "Quel délai pour un incident P1 ?"
      : "How long for a P1 incident?",
  );
  await label(t.question).press("Enter");
  await expect(page.locator(".answer")).toContainText("27 minutes");
  await expect(page.locator(".answer")).not.toContainText("15 minutes");
  await page.locator(".answer .cite").press("Enter");
  await expect(dialog).toContainText(t.page + " 2");
  await expect(dialog).toContainText("Accueil Atlas");
  await page.keyboard.press("Escape");
  await nav(t.documents);
  await tree(t.allDocs);
  await tree(t.subfolders + " · Ingénierie");
  const longName = "Opérations " + "A".repeat(80);
  await tree(t.folderOptions + " · " + longName);
  await button(t.archiveItems).press("Enter");
  await button(t.archiveItems).press("Enter");
  await expect(dialog).toHaveCount(0);
  await tree(t.catalogueArchive);
  await tree(t.archiveActions + " · " + longName);
  await button(t.reviewDeletion).press("Enter");
  await expect(label(t.purgeCheck)).toBeFocused();
  await label(t.purgeCheck).press("Space");
  await expect(button(t.purgeConfirm)).toBeEnabled();
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  const purged = await disconnectOnce("**/library/purges");
  await button(t.purgeConfirm).press("Enter");
  await expect(dialog.getByRole("alert")).toHaveText(t.deliveryUnknown);
  await expect(label(t.purgeCheck)).toBeChecked();
  await button(t.purgeConfirm).press("Enter");
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText(t.archivePurged)).toBeVisible();
  expect(purged[0]).toMatch(/^[a-f0-9-]{36}$/);
  expect(purged).toEqual([purged[0], purged[0]]);
  await tree(t.allDocs);
  await expect(page.locator(".fileButton")).toHaveText(["Accueil Atlas"]);
});
