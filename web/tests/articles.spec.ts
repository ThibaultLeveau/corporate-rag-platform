import { expect, test } from "@playwright/test";
import { en, fr } from "../src/i18n";
test("Private writing, autosave recovery, rich Markdown and an authorized article citation", async ({
  page,
  request,
}, info) => {
  test.setTimeout(90000);
  page.setDefaultTimeout(7500);
  const mobile = info.project.name.endsWith("mobile");
  const french = info.project.name.startsWith("fr");
  const t = french ? fr : en;
  const domain = info.project.name + ".articles.atlas.example.com";
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const dialog = page.getByRole("dialog");
  async function nav(name: string) {
    if (mobile) await button(t.menu).click();
    await button(name).click();
  }
  async function capture(name: string) {
    await page.evaluate(() => document.fonts.ready);
    for (const node of await page
      .locator(
        "html,dialog[open],.articleModes,.articleTools,.draftEditor,.draftResume,.publicationSides section",
      )
      .all()) {
      expect(
        await node.evaluate((n) => n.scrollWidth <= n.clientWidth + 1),
      ).toBe(true);
    }
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + info.project.name + ".png",
        animations: "disabled",
      });
  }
  const password = process.env.TEST_PASSWORD;
  const owner = await (
    await request.post("/api/v1/session", {
      data: { email: "camille@" + domain, password },
    })
  ).json();
  const org = "/api/v1/organizations/" + owner.selected;
  const title = french ? "Astreinte Atlas" : "Atlas on-call";
  const title2 = french ? "Prise en charge" : "Response time";
  const summary = french
    ? "Incident P1. Répondre sous 15 minutes."
    : "P1 incident. Respond within 15 minutes.";
  const alt = french ? "Fiche de permanence Atlas" : "Atlas on-call notice";
  const body = page.getByRole("textbox", { name: t.draftBody });
  const saved = page.getByText(t.draftSaved, { exact: true });
  await page.goto("/");
  await label(t.email).fill("lea@" + domain);
  await label(t.password).fill(password ?? "");
  await button(t.connect).click();
  await nav(t.documents);
  if (mobile) await button(t.browseFolders).click();
  await button(t.drafts).press("Enter");
  await expect(page.getByText(t.draftEmpty)).toBeVisible();
  await page.keyboard.press("Escape");
  if (mobile) await button(t.browseFolders).click();
  await button(t.catalogueNew).press("Enter");
  await expect(body).toBeEditable();
  await expect(
    page
      .getByRole("combobox", { name: t.articleTemplate, exact: true })
      .locator("option"),
  ).toHaveCount(4);
  await expect(label(t.audience)).toHaveValue("-");
  expect(
    (await (await page.request.get(org + "/article-drafts")).json()).total,
  ).toBe(0);
  await label(t.audience).selectOption({ label: t.team + " · API" });
  await expect(label(t.chooseFolder)).toBeEnabled();
  await page
    .getByRole("combobox", { name: t.articleTemplate, exact: true })
    .focus();
  await expect(button(t.articlePublish)).toBeInViewport({ ratio: 1 });
  await capture("article-create");
  const collection = org + "/article-drafts";
  let attempts = 0,
    firstKey = "";
  await page.route(collection, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    attempts++;
    const key = route.request().headers()["idempotency-key"];
    if (!key) throw new Error("Missing first save key");
    if (attempts === 1) {
      firstKey = key;
      expect((await route.fetch()).status()).toBe(201);
      return route.abort("failed");
    }
    expect(key).toBe(firstKey);
    await route.continue();
  });
  const sample = french ? "Rétablir l’accès à Atlas" : "Restore Atlas access";
  await label(t.draftTitle).fill(sample);
  await page
    .getByRole("combobox", { name: t.articleTemplate, exact: true })
    .selectOption("procedure");
  await expect(body.locator("h2").first()).toHaveText(
    french ? "Objectif" : "Goal",
  );
  await expect(page.getByRole("alert")).toContainText(t.unavailable);
  await body.locator("p").first().click();
  await body.locator("p").first().selectText();
  await expect
    .poll(() => page.evaluate(() => getSelection()?.toString()))
    .toBe(
      french ? "Quel résultat faut-il obtenir ?" : "What result do you need?",
    );
  await page.keyboard.insertText(
    french
      ? "Retrouver l’accès au portail Atlas après un changement d’équipe."
      : "Restore access to the Atlas portal after a team change.",
  );
  await expect(saved).toBeVisible();
  expect(attempts).toBe(2);
  await page.unroute(collection);
  await expect(body.locator("p").first()).toContainText("Atlas");
  const us = await (await page.request.get(collection)).json();
  expect(us.total).toBe(1);
  expect(us.items[0].revision).toBe(2);
  const draftURL = collection + "/" + us.items[0].id;
  expect((await (await page.request.get(draftURL)).json()).markdown).toContain(
    " Atlas",
  );
  expect((await request.get(draftURL)).status()).toBe(404);
  await button(t.articlePreview).press("Enter");
  await expect(dialog.getByRole("article")).toContainText(
    french ? "Vérification" : "Verification",
  );
  const contents = page.locator(".articleContents");
  async function expandContents() {
    if (mobile)
      await contents
        .getByRole("button", { name: t.articleContents, exact: true })
        .press("Enter");
  }
  await expandContents();
  await expect(contents.locator("li")).toHaveCount(5);
  await contents.locator("li button").nth(3).press("Enter");
  await expect(page.locator(".articleProse h2").nth(3)).toBeFocused();
  await expect(page.locator(".articleProse h2").nth(3)).toBeInViewport();
  if (mobile) await expandContents();
  await expect(button(t.articlePublish)).toBeInViewport({ ratio: 1 });
  await expect(page.locator(".articleProse h2").nth(3)).toBeInViewport({
    ratio: 1,
  });
  await capture("article-contents");
  await contents.locator("li button").first().press("Enter");
  await capture("article-template");
  await button(t.articleMarkdown).click();
  const markdownEditor = page.getByRole("textbox", { name: t.articleMarkdown });
  await markdownEditor.fill(
    "## Atlas\n\n```\n## Code\n```\n\n## Atlas\n\nINC-0427",
  );
  await expect(saved).toBeVisible();
  await button(t.articlePreview).click();
  await expandContents();
  const links = contents.locator("li button");
  await expect(links).toHaveCount(2);
  const firstHeading = await links.first().getAttribute("data-block");
  expect(firstHeading).toBeTruthy();
  expect(await links.last().getAttribute("data-block")).not.toBe(firstHeading);
  await links.last().press("Enter");
  await expect(page.locator(".articleProse h2").last()).toBeFocused();
  await button(t.draftDiscard).press("Enter");
  await dialog
    .last()
    .getByRole("button", { name: t.draftDiscard, exact: true })
    .press("Enter");
  await expect(page.getByText(t.draftEmpty)).toBeVisible();
  await button(t.articleNew).press("Enter");
  await label(t.draftTitle).fill(title);
  await label(t.audience).selectOption({ label: t.team + " · API" });
  await body.click();
  await button(t.articleHeading).click();
  await page.keyboard.insertText(title2);
  await page.keyboard.press("Enter");
  await button(t.articleBold).click();
  await page.keyboard.insertText(summary);
  await button(t.articleBold).click();
  await expect(body.locator("strong")).toContainText("15 minutes");
  await expect(body.locator("h2")).toHaveText(title2);
  await page.keyboard.press("Enter");
  await button(t.articleTable).click();
  const table = body.locator("table");
  await expect(table).toBeVisible();
  const cells = table.locator("th, td");
  for (const [i, value] of [
    "Service",
    french ? "Délai" : "Delay",
    "Atlas",
    "15 min",
    "Orion",
    "30 min",
  ].entries()) {
    await cells.nth(i).click();
    await page.keyboard.insertText(value);
  }
  await expect(saved).toBeVisible();
  await capture("article-table");
  const afterTable = body.locator(":scope > p").last();
  await expect(afterTable).toBeEmpty();
  await afterTable.click();
  await button(t.articlePicture).click();
  await dialog
    .last()
    .locator('input[type="file"]')
    .setInputFiles(process.env.FILES_DIR + "/notice.png");
  await label(t.articleAlt).fill(alt);
  await expect(button(t.articleInsert)).toBeEnabled();
  await button(t.articleInsert).focus();
  await capture("article-image");
  await page.keyboard.press("Enter");
  const image = page.getByAltText(alt);
  await expect(image).toBeVisible({ timeout: 10000 });
  await expect
    .poll(() =>
      image.evaluate(
        (n) => n instanceof HTMLImageElement && n.naturalWidth > 0,
      ),
    )
    .toBe(true);
  await expect(saved).toBeVisible();
  const imageURL = await image.getAttribute("src");
  expect(imageURL).toContain("/article-drafts/");
  expect((await request.get(imageURL ?? "")).status()).toBe(404);
  // The earlier editor checks can outlive an idle HTTP connection.
  // Retry only this read on a reset, never the upload or an HTTP error.
  const listResponse = await page.request.get(collection, { maxRetries: 1 });
  expect(listResponse.status()).toBe(200);
  const listing = await listResponse.json();
  const url = org + "/article-drafts/" + listing.items[0].id;
  expect((await request.get(url)).status()).toBe(404);
  await button(t.articleMarkdown).click();
  const code = page.getByRole("textbox", { name: t.articleMarkdown });
  const source = await code.inputValue();
  expect(source).toContain("## " + title2);
  expect(source).toContain("![");
  expect(source).toContain("media/");
  expect(source).toContain("**" + summary + "**");
  await capture("article-markdown");
  const updated =
    source + "\n\n" + (french ? "Consulter le journal." : "Check the log.");
  await page.route(url, async (route) => {
    if (route.request().method() === "PUT") await route.abort("failed");
    else await route.continue();
  });
  await code.fill(updated);
  await expect(page.getByRole("alert")).toContainText(t.unavailable);
  await expect(code).toHaveValue(updated);
  await page.unroute(url);
  await button(t.save).click();
  await expect(saved).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(".draftResume")).toContainText(title);
  await page.reload();
  await nav(t.documents);
  if (mobile) await button(t.browseFolders).click();
  await button(t.drafts).click();
  await page.locator(".draftResume").focus();
  await capture("article-resume");
  await page.keyboard.press("Enter");
  await expect(table).toContainText("Orion");
  await expect(body).toContainText(
    french ? "Consulter le journal." : "Check the log.",
  );
  await expect(image).toBeVisible();
  await button(t.articlePreview).click();
  await expect(page.locator(".articleProse strong")).toHaveText(summary);
  await button(t.articlePublish).press("Enter");
  const confirm = page
    .getByRole("dialog", { name: t.articleConfirm, exact: true })
    .getByRole("button", { name: t.articlePublish, exact: true });
  await expect(confirm).toBeVisible();
  await confirm.focus();
  await capture("article-publish");
  let publicationKey = "",
    status = "";
  const endpoint = url + "/publish";
  await page.route(
    endpoint,
    async (route) => {
      publicationKey = route.request().headers()["idempotency-key"] ?? "";
      const response = await route.fetch();
      expect(response.status()).toBe(202);
      status = response.headers().location ?? "";
      await route.abort();
    },
    { times: 1 },
  );
  await confirm.press("Enter");
  await expect(dialog).toHaveCount(1);
  await expect(dialog).toContainText(t.articleLostReply);
  expect(publicationKey).toMatch(/^[a-f0-9-]{36}$/);
  expect(status).toMatch(/\/versions\/1\/diagnostic$/);
  expect((await request.get(status)).status()).toBe(404);
  expect((await page.request.get(url)).status()).toBe(404);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  const resend = button(t.articleResend);
  await resend.focus();
  await expect(resend).toBeFocused();
  await expect(resend).toBeInViewport({ ratio: 1 });
  await capture("article-resend");
  const accepted = page.waitForResponse(
    (r) => r.url().endsWith(endpoint) && r.request().method() === "POST",
  );
  await resend.press("Enter");
  const recovered = await accepted;
  expect(recovered.status()).toBe(202);
  expect(recovered.request().headers()["idempotency-key"]).toBe(publicationKey);
  expect(recovered.headers().location).toBe(status);
  expect((await recovered.json()).latest.number).toBe(1);
  await expect(page.getByText(t.articleSubmitted)).toBeVisible();
  await expect(
    page.locator(".docRow").filter({ hasText: title }),
  ).toContainText(t.ready, {
    timeout: 16000,
  });
  await button(title).click();
  await button(t.articleOpen).click();
  await expect(page.locator(".articleReader")).toContainText(summary);
  await expandContents();
  await contents.locator("li button").first().press("Enter");
  await expect(page.locator(".articleReader h2").first()).toBeFocused();
  await expect(page.locator(".articleReader h2").first()).toHaveText(title2);
  await expect(image).toBeVisible();
  const activeURL = await image.getAttribute("src");
  expect(activeURL).toContain("/versions/1/article/images/");
  expect((await request.get(activeURL ?? "")).status()).toBe(404);
  expect((await page.request.get(imageURL ?? "")).status()).toBe(404);
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await nav(t.assistant);
  await label(t.question).fill(
    french
      ? "Quel délai pour un incident P1 ?"
      : "What is the P1 response time?",
  );
  await label(t.question).press("Enter");
  await expect(page.locator(".answer")).toContainText("15 minutes");
  await button(t.seeSource + " 1").click();
  await button(t.articleOpen).click();
  await expect(dialog.last()).toContainText("Orion");
  await expect(image).toBeVisible();
  await expect
    .poll(() =>
      image.evaluate(
        (n) => n instanceof HTMLImageElement && n.naturalWidth > 0,
      ),
    )
    .toBe(true);
  await expect(page.locator(".articleReader [data-citation]")).toHaveText(
    title2,
  );
  await expect(page.locator(".articleReader [data-citation]")).toBeFocused();
  await capture("article-read");
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  // Keep the interception installed until the browser has actually lost
  // the acknowledgement. A successful POST alone does not test recovery.
  const editPath = "**/documents/*/draft";
  let editKey = "";
  let acceptedEdit: unknown;
  let editAttempts = 0;
  await page.route(editPath, async (route) => {
    expect(route.request().method()).toBe("POST");
    editAttempts++;
    editKey = route.request().headers()["idempotency-key"] ?? "";
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    acceptedEdit = await response.json();
    await route.abort("failed");
  });
  await nav(t.documents);
  await button(t.more + " · " + title).click();
  await expect(page.locator(".versionLine")).toContainText(t.activeVersion);
  await button(t.articleEdit).focus();
  await capture("article-edit");
  const failedEdit = page.waitForEvent(
    "requestfailed",
    (r) => r.method() === "POST" && r.url().endsWith("/draft"),
  );
  await page.keyboard.press("Enter");
  expect((await failedEdit).failure()).toBeTruthy();
  await expect(page.getByRole("alert")).toContainText(t.deliveryUnknown);
  expect(editAttempts).toBe(1);
  expect(editKey).toBeTruthy();
  expect(acceptedEdit).toMatchObject({ title, base_version: 1 });
  await page.unroute(editPath);
  const recoveredEdit = page.waitForResponse(editPath);
  await button(t.articleEdit).press("Enter");
  const replay = await recoveredEdit;
  expect(replay.request().headers()["idempotency-key"]).toBe(editKey);
  expect(await replay.json()).toEqual(acceptedEdit);
  expect((await (await page.request.get(collection)).json()).total).toBe(1);
  await expect(body).toContainText(summary);
  await button(t.articleMarkdown).click();
  await code.fill(updated.replace("15 minutes", "5 minutes"));
  await expect(saved).toBeVisible();
  const compare = button(t.comparePublication);
  await compare.press("Enter");
  const release = page.locator(".publicationSides section").first();
  const revision = page.locator(".publicationSides section").last();
  await expect(release.locator("mark")).toHaveText("15");
  await expect(revision.locator("mark")).toHaveText("5");
  await expect(
    page.locator(".publicationSides img,.publicationSides a"),
  ).toHaveCount(0);
  const changes = page.getByRole("checkbox", { name: t.onlyChanges });
  await expect(changes).toBeChecked();
  await expect(release).not.toContainText("media/");
  await expect(revision.locator(".comparedLines small")).toContainText(t.line);
  await capture("article-publication");
  await changes.press("Space");
  await expect(release).toContainText("media/");
  await expect(revision).toContainText("media/");
  await expect(
    page.locator(".publicationSides img,.publicationSides a"),
  ).toHaveCount(0);
  await release.focus();
  await page.keyboard.press("Tab");
  await expect(revision).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(compare).toBeFocused();
  await expect(code).toHaveValue(updated.replace("15 minutes", "5 minutes"));
  expect((await page.request.get(activeURL ?? "")).status()).toBe(200);
  await code.fill(updated.replace("15 minutes", "20 minutes"));
  await expect(saved).toBeVisible();
  await button(t.articlePublish).click();
  await confirm.click();
  await expect(
    page.locator(".docRow").filter({ hasText: title }),
  ).toContainText("v2", { timeout: 13000 });
  await expect(
    page.locator(".docRow").filter({ hasText: title }),
  ).toContainText(t.ready, {
    timeout: 15000,
  });
  expect((await page.request.get(activeURL ?? "")).status()).toBe(404);
  await button(t.more + " · " + title).click();
  await button(t.articleEdit).click();
  await expect(body).toContainText("20 minutes");
  // A raw HTML element or Markdown image must never trigger even a same-origin fetch.
  let attempted = 0;
  await page.route("**/article-not-allowed", async (route) => {
    attempted++;
    await route.abort("blockedbyclient");
  });
  await button(t.articleMarkdown).click();
  const invalid =
    '![Remote](/article-not-allowed)\n\n<img src="/article-not-allowed">';
  await code.fill(invalid);
  await expect(saved).toBeVisible();
  await button(t.articlePreview).click();
  await expect(page.locator(".articleProse")).toContainText(t.unsafe_article);
  await expect(page.locator(".articleProse img")).toHaveCount(0);
  expect(attempted).toBe(0);
  await button(t.articlePublish).click();
  await confirm.click();
  await expect(dialog.last().getByRole("alert")).toHaveText(t.unsafe_article);
  await page.keyboard.press("Escape");
  await button(t.articleMarkdown).click();
  const profile = await (await page.request.get("/api/v1/session")).json();
  const edit = (await (await page.request.get(org + "/article-drafts")).json())
    .items[0];
  const alternate = summary.replace("15 minutes", "20 minutes");
  const concurrent = await page.request.put(
    org + "/article-drafts/" + edit.id,
    {
      headers: { "X-CSRF-Token": profile.csrf },
      data: { title, revision: edit.revision, markdown: alternate },
    },
  );
  expect(concurrent.ok()).toBe(true);
  await code.fill(summary);
  await expect(page.getByRole("alert")).toHaveText(t.draft_conflict);
  await expect(code).toHaveValue(summary);
  const compareButton = page
    .locator(".draftCommands")
    .getByRole("button", { name: t.compare, exact: true });
  await compareButton.press("Enter");
  await expect(page.locator(".draftSides mark")).toHaveText(["15", "20"]);
  await expect(button(t.draftCopy)).toBeInViewport({ ratio: 1 });
  await capture("article-conflict");
  await page.keyboard.press("Escape");
  await expect(compareButton).toBeFocused();
  await expect(code).toHaveValue(summary);
  await button(t.draftReload).click();
  await dialog
    .last()
    .getByRole("button", { name: t.draftReload, exact: true })
    .click();
  await expect(body).toHaveText(alternate);
  await button(t.draftDiscard).click();
  await dialog
    .last()
    .getByRole("button", { name: t.draftDiscard, exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  expect(
    (await (await page.request.get(org + "/article-drafts")).json()).total,
  ).toBe(0);

  await button(t.newFolder).press("Enter");
  await label(t.folderName).fill("Atlas");
  await label(t.audience).selectOption({ label: t.team + " · API" });
  await button(t.save).press("Enter");
  await expect(page.locator(".pathTrail")).toHaveText("APIAtlas");
  await button(t.catalogueNew).press("Enter");
  await expect(body).toBeEditable();
  await expect(label(t.chooseFolder)).toHaveValue(/^[a-f0-9-]{36}$/);
  const parent = await label(t.chooseFolder).inputValue();
  const audience = await label(t.audience).inputValue();
  await page
    .getByRole("combobox", { name: t.articleTemplate, exact: true })
    .selectOption("incident");
  await expect(saved).toBeVisible();
  await expect(body).toContainText(french ? "Symptômes" : "Symptoms");
  const inFolder = (await (await page.request.get(collection)).json()).items[0];
  expect(inFolder.folder_id).toBe(parent);
  expect("t" + inFolder.team_id).toBe(audience);
  expect(inFolder.title).toBe(t.articleUntitled);
  await expect(
    page.getByRole("combobox", { name: t.articleTemplate, exact: true }),
  ).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(page.locator(".draftResume")).toContainText(t.articleUntitled);
  await page.locator(".draftResume").click();
  await button(t.articleMarkdown).click();
  const second = await page.context().newPage();
  const other = (name: string) =>
    second.getByRole("button", { name, exact: true });
  await second.goto("/");
  if (mobile) await other(t.menu).click();
  await other(t.documents).click();
  if (mobile) await other(t.browseFolders).click();
  await other(t.drafts).click();
  await second.locator(".draftResume").click();
  await other(t.articleMarkdown).click();
  const otherCode = second.getByRole("textbox", { name: t.articleMarkdown });
  await otherCode.fill(alternate);
  await expect(second.getByText(t.draftSaved, { exact: true })).toBeVisible();
  await page.bringToFront();
  await code.fill(summary);
  await compareButton.press("Enter");
  await expect(page.locator(".draftSides mark")).toHaveText(["15", "20"]);
  const third = summary.replace("15 minutes", "30 minutes");
  await otherCode.fill(third);
  await expect(second.getByText(t.draftSaved, { exact: true })).toBeVisible();
  const comparison = page.locator(".draftComparison");
  await button(t.draftCopy).press("Enter");
  await expect(comparison.getByRole("alert")).toHaveText(t.draft_conflict);
  await comparison
    .getByRole("button", { name: t.compare, exact: true })
    .click();
  await expect(page.locator(".draftSides mark")).toHaveText(["15", "30"]);
  const copyTitle = french ? "Incident Atlas" : "Atlas incident";
  await label(t.draftCopyTitle).fill(copyTitle);
  const copies = collection + "/" + inFolder.id + "/copies";
  await page.route(
    copies,
    async (route) => {
      expect((await route.fetch()).status()).toBe(201);
      return route.abort("failed");
    },
    { times: 1 },
  );
  await button(t.draftCopy).click();
  await expect(comparison.getByRole("alert")).toBeVisible();
  await expect(label(t.draftCopyTitle)).toHaveValue(copyTitle);
  await button(t.draftCopy).click();
  await expect(body).toHaveText(summary);
  await expect(label(t.draftTitle)).toHaveValue(copyTitle);
  await expect(otherCode).toHaveValue(third);
  await second.close();
  const pair = await (await page.request.get(collection)).json();
  expect(pair.total).toBe(2);
  expect(pair.items[0].folder_id).toBe(parent);
  expect(
    (await request.get(collection + "/" + pair.items[0].id)).status(),
  ).toBe(404);
  await page.keyboard.press("Escape");
  await expect(page.locator(".draftResume")).toHaveCount(2);
});
