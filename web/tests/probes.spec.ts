import { test, expect, type Request } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Track a private question through index cutover, inspect its passage and delete the check", async ({
  page,
  request,
}, info) => {
  test.setTimeout(75000);
  page.setDefaultTimeout(7500);
  const mobile = info.project.name.endsWith("mobile");
  const french = info.project.name.startsWith("fr");
  const t = french ? fr : en;
  const domain = info.project.name + ".checks.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const modal = page.getByRole("dialog", { name: t.testSearch, exact: true });
  const question = french
    ? "Quel délai pour l’incident REF-7421 ?"
    : "What is the response time for incident REF-7421?";
  async function nav(name: string) {
    if (mobile) await button(t.menu).click();
    await button(name).click();
  }
  async function capture(name: string) {
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    const active = page.getByRole("dialog").last();
    expect(
      await active.evaluate((el) => el.scrollWidth <= el.clientWidth),
    ).toBe(true);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + info.project.name + ".png",
        animations: "disabled",
      });
  }
  await page.goto("/");
  await label(t.email).fill("camille@" + domain);
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await expect(
    page.getByRole("heading", { name: t.assistant, exact: true }),
  ).toBeVisible();
  const member = await page.request
    .get("/api/v1/session")
    .then((r) => r.json());
  const org = "/api/v1/organizations/" + member.selected;
  const headers = { "X-CSRF-Token": member.csrf };
  const title = "Service Atlas";
  const doc = await page.request.post(org + "/documents", {
    headers,
    data: {
      title,
      format: "md",
      content: Buffer.from(
        "# Support\nAnnuaire du service\n# Incidents\nREF-7421 · Incident P1 · 15 minutes.",
      ).toString("base64"),
    },
  });
  expect(doc.status()).toBe(202);
  const id = (await doc.json()).id;
  const record = org + "/documents/" + id;
  await expect
    .poll(
      async () => (await (await page.request.get(record)).json()).published,
      { timeout: 15000 },
    )
    .toBe(1);
  const url = org + "/search-checks";
  const isSave = (request: Request) =>
    request.method() === "POST" && new URL(request.url()).pathname === url;
  await page.route(url, (route) =>
    isSave(route.request())
      ? route.fulfill({ status: 503, json: { code: "unavailable" } })
      : route.continue(),
  );
  await nav(t.documents);
  await button(title).click();
  await button(t.testSearch).press("Enter");
  await expect(modal).toBeVisible();
  await modal
    .getByRole("combobox", { name: t.expectedSource, exact: true })
    .selectOption("1");
  await expect(modal.locator("blockquote")).toContainText("15 minutes");
  await modal
    .getByRole("textbox", { name: t.probeQuestion, exact: true })
    .fill(question);
  await page.keyboard.press("Tab");
  await expect(button(t.probeSave)).toBeFocused();
  await capture("probe-create");
  const [rejected] = await Promise.all([
    page.waitForResponse((response) => isSave(response.request())),
    button(t.probeSave).press("Enter"),
  ]);
  expect(rejected.status()).toBe(503);
  await page.unroute(url);
  await expect(modal.getByRole("alert")).toHaveText(t.unavailable);
  await expect(
    modal.getByRole("textbox", { name: t.probeQuestion, exact: true }),
  ).toHaveValue(question);
  const submissionKeys: string[] = [];
  await page.route(url, async (route) => {
    if (!isSave(route.request())) return route.continue();
    submissionKeys.push(route.request().headers()["idempotency-key"] ?? "");
    if (submissionKeys.length > 1) return route.continue();
    expect((await route.fetch()).status()).toBe(202);
    await route.abort("connectionreset");
  });
  await button(t.probeSave).click();
  await expect(modal.getByRole("alert")).toHaveText(t.deliveryUnknown);
  await button(t.probeSave).press("Enter");
  await expect(modal.locator(".checkResult")).toHaveText(
    t.probeHit + " 1 / 5",
    { timeout: 12000 },
  );
  expect(submissionKeys[0]).toMatch(/^[a-f0-9-]{36}$/);
  expect(submissionKeys).toEqual([submissionKeys[0], submissionKeys[0]]);
  expect((await (await page.request.get(url)).json()).total).toBe(1);
  await page.unroute(url);
  await expect(modal.locator(".checkHistory")).toContainText(question);
  await expect(button(t.probeDelete)).toBeInViewport({ ratio: 1 });
  await expect(button(t.probeInspect)).toBeInViewport({ ratio: 1 });
  await capture("probe-result");
  const first = (await (await page.request.get(url)).json()).items[0];
  expect(first.question).toBe(question);
  expect(first.reference.section).toContain("Incidents");
  await expect(modal.locator(".checkDetails")).toContainText("Incidents");
  const other = await (
    await request.post("/api/v1/session", {
      data: { email: "lea@" + domain, password: process.env.TEST_PASSWORD },
    })
  ).json();
  expect((await (await request.get(url)).json()).total).toBe(0);
  expect(
    (
      await request.delete(url + "/" + first.id, {
        headers: { "X-CSRF-Token": other.csrf },
      })
    ).status(),
  ).toBe(404);
  await button(t.probeInspect).click();
  await expect(
    page.getByRole("dialog", { name: t.source, exact: true }),
  ).toContainText("15 minutes");
  await page.keyboard.press("Escape");
  await expect(button(t.probeInspect)).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(button(t.testSearch)).toBeFocused();
  await page.keyboard.press("Escape");
  await nav(t.settings);
  await button(t.rebuildIndex).click();
  const confirmation = page.getByRole("dialog", { name: t.rebuildIndex });
  await expect(confirmation).toContainText(t.indexConsent);
  await capture("probe-reindex");
  await confirmation.getByRole("button", { name: t.rebuildIndex }).click();
  await expect(confirmation).toHaveCount(0);
  await expect
    .poll(
      async () =>
        (await (await page.request.get(org + "/embeddings")).json()).job,
      { timeout: 15000 },
    )
    .toBeNull();
  await expect
    .poll(
      async () => (await (await page.request.get(url)).json()).items[0].state,
      { timeout: 10000 },
    )
    .toBe("hit");
  expect(
    (await page.request.get(org + "/citations/" + first.passage_id)).status(),
  ).toBe(200);
  await nav(t.documents);
  await button(title).click();
  await button(t.testSearch).click();
  const rerunKeys: string[] = [];
  await page.route(url + "/" + first.id + "/runs", async (route) => {
    rerunKeys.push(route.request().headers()["idempotency-key"] ?? "");
    if (rerunKeys.length > 1) return route.continue();
    expect((await route.fetch()).status()).toBe(202);
    await route.abort("connectionreset");
  });
  await button(t.probeRetry).click();
  await expect(modal.getByRole("alert")).toHaveText(t.deliveryUnknown);
  await button(t.probeRetry).click();
  await expect(modal.getByRole("status")).toContainText(t.probeRestarted);
  await expect(button(t.probeRetry)).toBeEnabled({ timeout: 10000 });
  expect(rerunKeys[0]).toMatch(/^[a-f0-9-]{36}$/);
  expect(rerunKeys).toEqual([rerunKeys[0], rerunKeys[0]]);
  expect(rerunKeys[0]).not.toBe(submissionKeys[0]);
  expect(
    (
      await page.request.post(record + "/versions", {
        headers,
        data: {
          format: "txt",
          content: Buffer.from("REF-7421 · Incident P1 · 30 minutes.").toString(
            "base64",
          ),
        },
      })
    ).status(),
  ).toBe(202);
  await expect(modal.locator(".checkResult")).toHaveText(t.probeChanged, {
    timeout: 16000,
  });
  await expect(button(t.probeInspect)).toHaveCount(0);
  const history = modal.locator(".checkHistory");
  const previous = history
    .getByRole("listitem")
    .filter({ hasText: t.probeChanged });
  const reopen = previous.getByRole("button", { name: t.probeReview });
  const unsaved = modal.getByRole("textbox", { name: t.probeQuestion });
  await unsaved.fill("REF-472");
  await reopen.press("Enter");
  await expect(modal).toHaveCount(0);
  const review = page.getByRole("dialog", { name: t.probeReview, exact: true });
  await expect(review).toContainText(question);
  const choice = review.getByRole("combobox", {
    name: t.expectedSource,
    exact: true,
  });
  const save = review.getByRole("button", { name: t.probeSave });
  await expect(choice).toHaveValue("-1");
  await expect(save).toBeDisabled();
  await expect(review.locator("blockquote")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(reopen).toBeFocused();
  await expect(unsaved).toHaveValue("REF-472");
  await expect(button(t.probeSave)).toBeDisabled();
  await reopen.press("Enter");
  await expect(choice).toHaveValue("-1");
  // Native select typeahead works with the "Passage" label in both locales.
  await choice.press("p");
  await expect(choice).toHaveValue("0");
  await expect(review.locator("blockquote")).toContainText("30 minutes");
  await expect(review).not.toContainText("15 minutes");
  await expect(save).toBeEnabled();
  await expect(save).toBeInViewport({ ratio: 1 });
  await capture("probe-review");
  const copies: string[] = [];
  await page.route(url, async (route) => {
    const incoming = route.request();
    if (!isSave(incoming)) return route.continue();
    copies.push(incoming.headers()["idempotency-key"] ?? "");
    if (copies.length > 1) return route.continue();
    expect((await route.fetch()).status()).toBe(202);
    await route.abort("connectionreset");
  });
  await save.press("Enter");
  await expect(review.getByRole("alert")).toHaveText(t.deliveryUnknown);
  await expect(review.locator("blockquote")).toContainText("30 minutes");
  await save.press("Enter");
  await expect(review).toHaveCount(0);
  await expect(unsaved).toHaveValue("REF-472");
  await page.unroute(url);
  expect(copies[0]).toMatch(/^[a-f0-9-]{36}$/);
  expect(copies).toEqual([copies[0], copies[0]]);
  expect(copies[0]).not.toBe(submissionKeys[0]);
  await expect(history.locator(".checkResult.hit")).toHaveText(
    t.probeHit + " 1 / 5",
    { timeout: 14000 },
  );
  const checks = await (await page.request.get(url)).json();
  expect(checks.total).toBe(2);
  const [replacement, obsolete] = checks.items;
  expect(obsolete.id).toBe(first.id);
  expect(obsolete.state).toBe("changed");
  expect(obsolete.passage_id).toBeNull();
  expect(obsolete.rank).toBeNull();
  expect(replacement.version).toBe(2);
  for (const field of [
    "question",
    "branch_id",
    "team_id",
    "folder_id",
    "include_subfolders",
    "document_ids",
  ])
    expect(replacement[field]).toEqual(first[field]);
  expect((await request.get(url + "/" + replacement.id)).status()).toBe(404);
  const removeOriginal = previous.getByRole("button", { name: t.probeDelete });
  await removeOriginal.click();
  await page.keyboard.press("Escape");
  await expect(previous).toContainText(question);
  await removeOriginal.click();
  await button(t.delete).click();
  await expect(previous).toHaveCount(0);
  await expect(history).toContainText(question);
  await button(t.probeDelete).click();
  await button(t.delete).click();
  await expect(modal).toContainText(t.probeEmpty);
  expect((await (await page.request.get(url)).json()).total).toBe(0);
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  // A failed private third edition must never be selected as evidence.
  const failed = await page.request.post(record + "/versions", {
    headers,
    data: {
      format: "pdf",
      content: Buffer.from("%PDF-Invalid").toString("base64"),
    },
  });
  expect(failed.status()).toBe(202);
  await expect
    .poll(async () => (await (await page.request.get(record)).json()).latest, {
      timeout: 14000,
    })
    .toMatchObject({ number: 3, state: "failed" });
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(
    page.locator(".docRow").filter({ hasText: title }),
  ).toContainText(t.failed);
  await label(t.pickFile + " · " + title).check();
  await button(title).press("Enter");
  await button(t.catalogueProcessing).press("Enter");
  await expect(page.locator(".versionReport")).toContainText(title + " · v3");
  await expect(page.locator(".diagnosticCheck")).toContainText(
    t.probePublication + " v2",
  );
  await button(t.testSearch).focus();
  await capture("probe-published");
  const filtered = page.waitForRequest((req) =>
    new URL(req.url()).pathname.endsWith("/passages"),
  );
  await button(t.testSearch).press("Enter");
  expect(
    new URL((await filtered).url()).searchParams.getAll("document_ids"),
  ).toEqual([id]);
  await expect(modal.locator("h3").first()).toHaveText(title + " · v2");
  await expect(modal.locator(".checkScope")).toContainText(
    t.selection + " (1)",
  );
  await expect(modal.locator("blockquote")).toContainText("30 minutes");
  await expect(modal).not.toContainText("15 minutes");
  await page.keyboard.press("Escape");
  await expect(button(t.testSearch)).toBeFocused();
  await page.keyboard.press("Escape");
  const reference = "Atlas · REF-4260";
  const added = await page.request.post(org + "/documents", {
    headers,
    data: {
      title: reference,
      format: "txt",
      content: Buffer.from("Incident P1 · 20 minutes.").toString("base64"),
    },
  });
  expect(added.status()).toBe(202);
  const target = org + "/documents/" + (await added.json()).id;
  await expect
    .poll(
      async () => (await (await page.request.get(target)).json()).published,
      { timeout: 15000 },
    )
    .toBe(1);
  await nav(t.assistant);
  const ask = french
    ? "Quel délai pour REF-4260 ?"
    : "What is the P1 delay for REF-4260?";
  await label(t.question).fill(ask);
  await label(t.question).press("Enter");
  await expect(page.locator(".answer")).toContainText("20 minutes");
  await expect(page.locator(".answer")).not.toContainText("30 minutes");
  await expect(page.locator(".cite")).toHaveCount(1);
  await button(t.seeSource + " 1").press("Enter");
  const source = page.getByRole("dialog", { name: t.source, exact: true });
  await expect(source).toContainText(reference);
  await expect(source).toContainText("20 minutes");
  await capture("reference-source");
  await page.keyboard.press("Escape");
  await label(t.question).fill(ask.replace("4260", "42600"));
  await label(t.question).press("Enter");
  await expect(page.locator(".answer").last()).toContainText(
    french ? "pas trouvé" : "couldn’t find",
  );
  await expect(page.locator(".answer").last().locator(".cite")).toHaveCount(0);
});
