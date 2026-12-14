import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Resume a required upload, approve its text and revoke a published attachment", async ({
  page,
  request,
}, info) => {
  test.setTimeout(80000);
  page.setDefaultTimeout(7500);
  const project = info.project.name;
  const mobile = project.endsWith("mobile");
  const french = project.startsWith("fr");
  const t = french ? fr : en;
  const domain = project + ".attachments.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const dialog = page.getByRole("dialog").last();
  const title = french ? "Astreinte API" : "API on-call";
  const section = french ? "Incident prioritaire" : "Priority incident";
  const source =
    "## " +
    section +
    "\n\n" +
    (french
      ? "Pour un incident P1, répondez sous **15 minutes**."
      : "For a P1 incident, respond within **15 minutes**.");
  const owner = await (
    await request.post("/api/v1/session", {
      data: { email: "camille@" + domain, password: process.env.TEST_PASSWORD },
    })
  ).json();
  const org = "/api/v1/organizations/" + owner.selected;
  const directory = await (await request.get(org + "/directory")).json();
  const team = (name: string) =>
    directory.teams.find((x: { name: string }) => x.name === name).id;
  const api = team("API");
  async function capture(name: string) {
    await page.evaluate(() => document.fonts.ready);
    for (const node of await page
      .locator(
        "html,dialog[open],.annexRows,.annexes,.articleProse,.draftActions",
      )
      .all())
      expect(
        await node.evaluate((el) => el.clientWidth >= el.scrollWidth),
      ).toBe(true);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + project + ".png",
        animations: "disabled",
      });
  }
  async function nav(name: string) {
    if (mobile) await button(t.menu).click();
    await button(name).click();
  }
  async function login(who: string) {
    await label(t.email).fill(who + "@" + domain);
    await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
    await button(t.connect).click();
    await nav(t.documents);
    if (mobile) await button(t.browseFolders).click();
  }
  await page.goto("/");
  await login("lea");
  const user = await (await page.request.get("/api/v1/session")).json();
  const headers = { "X-CSRF-Token": owner.csrf };
  const policy = await (await request.get(org + "/capture")).json();
  expect(
    (
      await request.put(org + "/capture", {
        data: { ...policy, validation: "all" },
        headers,
      })
    ).ok(),
  ).toBe(true);
  const drafts = org + "/article-drafts";
  const saved = await (
    await page.request.post(drafts, {
      data: { title, team_id: api, markdown: source },
      headers: { "X-CSRF-Token": user.csrf },
    })
  ).json();
  const draft = drafts + "/" + saved.id;
  await button(t.drafts).press("Enter");
  await page.locator(".draftResume").press("Enter");
  await expect(page.locator(".articleProse")).toContainText(section);
  await button(t.attachmentsTitle).press("Enter");
  const file = label(t.attachmentChoose);
  const appendix = french ? "Délai de réponse.txt" : "Response time.txt";
  const content = french
    ? "Canal API. Prévenir le responsable après 12 minutes."
    : "API channel. Notify the lead after 12 minutes.";
  const payload = {
    name: appendix,
    mimeType: "text/plain",
    buffer: Buffer.from(content),
  };
  await expect(file).toBeFocused();
  await file.setInputFiles(payload);
  await expect(label(t.attachmentOriginal)).not.toBeChecked();
  await label(t.attachmentOriginal).check();
  await expect(dialog).toContainText(t.attachmentWarning);
  await button(t.attachmentAdd).focus();
  await capture("article-attach-add");
  let declaration = "";
  await page.route(
    "**/article-drafts/*/attachments",
    async (route) => {
      declaration = route.request().headers()["idempotency-key"] ?? "";
      expect((await route.fetch()).status()).toBe(201);
      await route.abort();
    },
    { times: 1 },
  );
  await button(t.attachmentAdd).press("Enter");
  await expect(dialog.getByRole("alert")).toBeVisible();
  expect(declaration).toBeTruthy();
  const retry = page.waitForResponse(
    (r) => r.url().endsWith("/attachments") && r.request().method() === "POST",
  );
  await page.route(
    "**/attachments/*/file?revision=2",
    (route) => route.abort(),
    { times: 1 },
  );
  await button(t.attachmentAdd).press("Enter");
  const result = await retry;
  expect(result.request().headers()["idempotency-key"]).toBe(declaration);
  const attachment = (await result.json()).id;
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(dialog).toContainText(t.attachmentWaiting);
  await page.keyboard.press("Escape");
  await expect(button(t.attachmentsTitle)).toBeFocused();
  await expect(button(t.articlePublish)).toBeDisabled();
  expect(
    (await request.get(draft + "/attachments/" + attachment)).status(),
  ).toBe(404);
  // A refresh started outside the panel can arrive after a successful retry.
  // The byte upload changes attachment state without changing draft revision.
  let resume!: () => void;
  let received!: () => void;
  const held = new Promise<void>((complete) => {
    resume = complete;
  });
  const readWaiting = new Promise<void>((complete) => {
    received = complete;
  });
  await page.route(
    draft,
    async (route) => {
      const response = await route.fetch();
      const snapshot = await response.json();
      expect(snapshot.revision).toBe(2);
      expect(snapshot.attachments[0].state).toBe("waiting");
      received();
      await held;
      await route.fulfill({
        response,
        headers: { ...response.headers(), "X-Test-Held": "1" },
      });
    },
    { times: 1 },
  );
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await readWaiting;
  await button(t.attachmentsTitle).press("Enter");
  await button(t.attachmentResume + " · " + appendix).press("Enter");
  await expect(file).toBeFocused();
  await file.setInputFiles({ ...payload, buffer: Buffer.from("Incorrect") });
  await button(t.attachmentResume).press("Enter");
  await expect(dialog).toContainText(t.attachment_mismatch);
  await file.setInputFiles(payload);
  const receipt = page.waitForResponse(
    (r) =>
      r.request().method() === "PUT" &&
      r.url().endsWith("/" + attachment + "/file?revision=2"),
    { timeout: 8000 },
  );
  await button(t.attachmentResume).press("Enter");
  const uploaded = await receipt;
  expect(uploaded.status()).toBe(202);
  expect(uploaded.request().headers()["idempotency-key"]).toBeTruthy();
  expect((await uploaded.json()).state).toBe("pending");
  await expect(dialog.locator(".annexRow")).not.toContainText(
    t.attachmentWaiting,
  );
  const old = page.waitForResponse(
    (r) => r.url().endsWith(draft) && r.headers()["x-test-held"] === "1",
    { timeout: 8000 },
  );
  resume();
  await old;
  await page.evaluate(
    () =>
      new Promise<void>((done) =>
        requestAnimationFrame(() => requestAnimationFrame(() => done())),
      ),
  );
  await expect(dialog.locator(".annexRow")).not.toContainText(
    t.attachmentWaiting,
  );
  await expect(button(t.attachmentReview)).toBeVisible({ timeout: 20000 });
  const actions = await dialog.locator(".annexRow").evaluate((row) => {
    const a = row.querySelector(".annexInfo")?.getBoundingClientRect();
    const b = row.querySelector(".row")?.getBoundingClientRect();
    return (
      !!a && !!b && a.right <= b.left && a.top < b.bottom && b.top < a.bottom
    );
  });
  expect(actions).toBe(true);
  await button(t.attachmentReview).focus();
  await capture("article-attach");
  await button(t.attachmentReview).press("Enter");
  await expect(dialog).toContainText(content);
  await button(t.attachmentApprove).focus();
  await capture("article-attachment-check");
  await button(t.attachmentApprove).press("Enter");
  await expect(dialog).toContainText(t.attachmentReady);
  await button(t.attachmentRemove + " · " + appendix).press("Enter");
  await expect(dialog).toContainText(t.attachmentRemovedHint);
  await page.keyboard.press("Escape");
  await expect(button(t.attachmentRemove + " · " + appendix)).toBeFocused();
  await page.keyboard.press("Escape");
  expect(
    (await request.put(org + "/capture", { data: policy, headers })).ok(),
  ).toBe(true);
  await button(t.articlePreview).press("Enter");
  await expect(dialog.locator(".annexes")).toContainText(appendix);
  await button(t.articlePublish).press("Enter");
  const submitted = page.waitForResponse((r) => r.url().endsWith("/publish"));
  await dialog
    .getByRole("button", { name: t.articlePublish, exact: true })
    .press("Enter");
  const doc = (await (await submitted).json()).id;
  const url =
    org +
    "/article-attachments/" +
    attachment +
    "/file?document_id=" +
    doc +
    "&version=1";
  await expect(
    page.locator(".docRow").filter({ hasText: title }),
  ).toContainText(t.ready, { timeout: 20000 });
  expect((await request.get(url)).status()).toBe(404);
  await button(title).click();
  await button(t.articleOpen).press("Enter");
  await expect(page.locator(".articleReader .annexes")).toContainText(appendix);
  await page.locator(".articleReader .annexLink").press("Enter");
  await expect(dialog).toContainText(content);
  const download = page.waitForEvent("download");
  await button(t.download).press("Enter");
  expect((await download).suggestedFilename()).toBe(appendix);
  expect((await page.request.get(url)).status()).toBe(200);
  expect(
    (
      await request.put(org + "/members/" + user.id, {
        data: { role: "member", teams: [], grants: {}, active: true },
        headers,
      })
    ).ok(),
  ).toBe(true);
  expect((await page.request.get(url)).status()).toBe(404);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByText(content)).toHaveCount(0);
  await expect(page.locator(".articleReader .annexes")).toHaveCount(0);
});
