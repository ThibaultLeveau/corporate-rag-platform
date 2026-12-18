import { test, expect, type APIResponse } from "@playwright/test";
import { en, fr } from "../src/i18n";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
async function data(response: APIResponse) {
  expect(response.ok(), response.url() + " " + response.status()).toBeTruthy();
  return response.json();
}
test("Atlas • upload, version failure, answer, page 2 and live revocation", async ({
  page,
  request,
}, info) => {
  test.setTimeout(80000);
  page.setDefaultTimeout(5000);
  const english = info.project.name.startsWith("en"),
    mobile = info.project.name.endsWith("mobile"),
    t = english ? en : fr,
    alt = english ? fr : en;
  const domain = info.project.name + ".atlas.example.com",
    password = process.env.TEST_PASSWORD;
  const pdf = readFileSync(process.env.FILES_DIR + "/atlas.pdf"),
    scan = readFileSync(process.env.FILES_DIR + "/scan.pdf");
  const owner = await data(
    await request.post("/api/v1/session", {
      data: { email: "camille@" + domain, password },
    }),
  );
  const org = "/api/v1/organizations/" + owner.selected,
    headers = { "X-CSRF-Token": owner.csrf };
  const directory = await data(await request.get(org + "/directory"));
  const get = (values: { id: string; name: string }[], name: string) =>
    values.find((v) => v.name === name)?.id ?? "";
  const api = get(directory.teams, "API"),
    network = get(directory.teams, "Réseau"),
    sales = get(directory.teams, "Ventes"),
    root = get(directory.branches, "Ingénierie");
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const dialog = page.getByRole("dialog");
  async function nav(name: string, locale = t) {
    if (mobile) await button(locale.menu).click();
    await button(name).click();
  }
  async function screen(name: string) {
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    if (
      process.env.CAPTURE &&
      (!process.env.CAPTURE_CHAT ||
        [
          "research",
          "scope",
          "answer",
          "source",
          "answer-recovery",
          "abstention",
          "history",
          "selection",
        ].includes(name))
    )
      await page.screenshot({
        path: "public/guide/" + name + "-" + info.project.name + ".png",
        animations: "disabled",
      });
  }
  const create = (title: string, text: string, team_id?: string) =>
    request.post(org + "/documents", {
      headers,
      data: {
        title,
        format: "txt",
        content: Buffer.from(text).toString("base64"),
        team_id,
      },
    });
  await data(await create("Annuaire commun", "Annuaire commun"));
  const hidden = await data(
    await create("SECRET_D", "Incident P1 P1 P1 P1 : 5 minutes", network),
  );
  await page.clock.install();
  await page.goto("/");
  await label(t.email).fill("lea@" + domain);
  await label(t.password).fill(password ?? "");
  await button(t.connect).click();
  await expect(
    page.getByRole("heading", { name: t.assistant, exact: true }),
  ).toBeVisible();
  await expect(label(t.scope).locator("option")).toHaveCount(6);
  await expect(label(t.scope)).not.toContainText("Réseau");
  const profile = await data(await page.request.get("/api/v1/session"));
  const memberHeaders = { "X-CSRF-Token": profile.csrf };
  expect(
    (await page.request.get(org + "/documents/" + hidden.id)).status(),
  ).toBe(404);
  expect(
    (
      await page.request.post(org + "/answers", {
        headers: memberHeaders,
        data: { question: "P1", team_id: network },
      })
    ).status(),
  ).toBe(404);
  for (const [title, scope] of [
    ["Grille commerciale", { team_id: sales }],
    ["Procédure d’escalade", { branch_id: root }],
  ] satisfies [string, object][]) {
    await data(
      await page.request.post(org + "/documents", {
        headers: memberHeaders,
        data: {
          ...scope,
          title,
          format: "txt",
          content: Buffer.from(title).toString("base64"),
        },
      }),
    );
  }
  await nav(t.documents);
  await expect(page.locator(".docRow .green")).toHaveCount(3, {
    timeout: 15000,
  });
  await button(t.import).click();
  await label(t.audience).selectOption("t" + api);
  const input = page.locator("input[type=file]");
  await input.setInputFiles([
    {
      name: "Gestion des incidents.pdf",
      mimeType: "application/pdf",
      buffer: pdf,
    },
    {
      name: "Astreinte.md",
      mimeType: "text/markdown",
      buffer: Buffer.from(
        "# Planning\nLe roulement est hebdomadaire.\n# Contact\nÉquipe API",
      ),
    },
  ]);
  await screen("upload");
  const digest = createHash("sha256").update(pdf).digest("hex");
  // Simulate damage in transit. Both the rejection and retry use the real API.
  await page.route(
    org + "/documents",
    (route) => {
      const body = route.request().postData() ?? "";
      expect(body).toContain(digest);
      return route.continue({ postData: body.replace(digest, "0".repeat(64)) });
    },
    { times: 1 },
  );
  await dialog.getByRole("button", { name: t.import, exact: true }).click();
  await expect(dialog.getByRole("alert")).toHaveText(t.checksum_mismatch);
  await expect(dialog.getByRole("status")).toContainText(t.received);
  await expect(label(t.audience)).toBeDisabled();
  await expect(label(t.audience)).toHaveValue("t" + api);
  await button(t.cancel).focus();
  await page.keyboard.press("Tab");
  await expect(button(t.retryUploads + " (1)")).toBeFocused();
  await screen("integrity");
  await page.keyboard.press("Enter");
  await expect(page.locator(".docRow .green")).toHaveCount(5, {
    timeout: 15000,
  });
  await expect(page.getByText("SECRET_D")).toHaveCount(0);
  await screen("library");
  await label(t.scope).selectOption("b" + root);
  await expect(page.locator(".fileButton")).toHaveCount(3);
  await label(t.scope).selectOption("t" + api);
  await expect(page.locator(".fileButton")).toHaveCount(2);
  await label(t.catalogueSearch).fill("incident");
  await expect(page.locator(".fileButton")).toHaveCount(1);
  await button("Gestion des incidents").click();
  await expect(dialog).toContainText("15 minutes");
  await page.keyboard.press("Escape");
  await button(t.more + " · Gestion des incidents").click();
  await button(t.replaceFile).click();
  await input.setInputFiles({
    name: "Scan.pdf",
    mimeType: "application/pdf",
    buffer: scan,
  });
  await button(t.replaceFile).click();
  await expect(page.locator(".docRow .red")).toBeVisible({ timeout: 10000 });
  await button(t.more + " · Gestion des incidents").click();
  await expect(dialog).toContainText(t.no_text);
  await expect(dialog.locator(".versionLine")).toHaveCount(2);
  await screen("failure");
  await button(t.retry).click();
  await expect(dialog).toHaveCount(0);
  await label(t.catalogueSearch).fill("");
  await button(t.more + " · Astreinte").click();
  await button(t.replaceFile).click();
  await input.setInputFiles({
    name: "Astreinte.md",
    mimeType: "text/markdown",
    buffer: Buffer.from(
      "# Planning\nLe roulement est mensuel.\n# Contact\nÉquipe API\n# Relève\nLe lundi à 9 h.",
    ),
  });
  // The worker has the bytes but the browser receives no confirmation.
  const sent: string[] = [];
  await page.route(/\/documents\/[^/]+\/versions$/, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    sent.push(route.request().headers()["idempotency-key"] ?? "");
    if (sent.length > 1) return route.continue();
    const accepted = await route.fetch();
    expect(accepted.status()).toBe(202);
    await route.abort("connectionreset");
  });
  await button(t.replaceFile).click();
  await expect(dialog.getByRole("alert")).toHaveText(t.uploadUnconfirmed);
  await expect(input).toBeDisabled();
  await expect(label(t.audience)).toBeDisabled();
  const resend = button(t.retryUploads + " (1)");
  await resend.focus();
  await screen("upload-recovery");
  await resend.press("Enter");
  await expect(dialog).toHaveCount(0);
  expect(sent[0]).toMatch(/^[a-f0-9-]{36}$/);
  expect(sent).toEqual([sent[0], sent[0]]);
  const duty = page.locator(".docRow").filter({ hasText: "Astreinte" });
  await expect(duty).toContainText("v2");
  await expect(duty.locator(".green")).toBeVisible({ timeout: 15000 });
  await button(t.more + " · Astreinte").click();
  await expect(dialog).toContainText(t.reused + " 1 / 3");
  await button(t.compare + " v1").press("Enter");
  await expect(dialog.locator(".diffRow")).toHaveCount(2);
  await expect(dialog.locator(".diffRow mark")).toHaveText([
    "hebdomadaire.",
    "mensuel.",
  ]);
  await expect(dialog).not.toContainText("Équipe API");
  expect(
    await dialog.evaluate(
      (el) =>
        el.scrollWidth <= el.clientWidth && el.scrollHeight <= el.clientHeight,
    ),
  ).toBe(true);
  expect(
    await dialog
      .locator(".diffRows")
      .evaluate((el) => el.scrollHeight <= el.clientHeight),
  ).toBe(true);
  await screen("compare");
  await label(t.onlyChanges).uncheck();
  await expect(dialog.locator(".diffRow")).toHaveCount(3);
  await expect(dialog).toContainText("Équipe API");
  await button(t.chooseTarget).click();
  await button(t.chooseVersion + " v2").click();
  await button(t.restore + " v1").click();
  await expect(dialog).toContainText("v3");
  await expect(button(t.confirmRestore)).toHaveClass("primary");
  await screen("restore");
  await button(t.confirmRestore).press("Enter");
  await expect(dialog).toHaveCount(0);
  await expect(duty).toContainText("v3");
  await expect(duty.locator(".green")).toBeVisible({ timeout: 15000 });
  await button(t.more + " · Astreinte").click();
  await expect(dialog).toContainText(t.restoredFrom + " v1");
  await expect(dialog).toContainText(t.reused + " 2 / 2");
  await button(t.compare + " v1").click();
  await expect(dialog).toContainText(t.noDifferences);
  await page.keyboard.press("Escape");
  await button(t.rename).click();
  await label(t.title).fill("Planning");
  await button(t.save).click();
  await button(t.more + " · Planning").click();
  await button(t.delete).click();
  await screen("delete");
  await button(t.delete).click();
  await expect(button("Planning")).toHaveCount(0);
  await nav(t.assistant);
  const extra: string[] = [];
  for (const suffix of ["A", "B", "C"]) {
    const row = await data(
      await create("Guide " + suffix.repeat(90), "Guide " + suffix),
    );
    extra.push(row.id);
  }
  await expect
    .poll(
      async () =>
        (
          await data(
            await page.request.get(org + "/documents?published_only=true"),
          )
        ).total,
      { timeout: 15000 },
    )
    .toBe(7);
  // Navigate during the initial search debounce, even on a slow runner.
  await page.clock.pauseAt(new Date(Date.now() + 2000));
  await button(t.chooseDocuments).click();
  const boxes = dialog.getByRole("checkbox");
  await expect(boxes).toHaveCount(6);
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  await boxes.first().check();
  await button(t.next).click();
  await expect(boxes).toHaveCount(1);
  await page.clock.fastForward(250);
  await page.clock.resume();
  await expect(dialog.locator(".pager")).toContainText(`${t.page} 2`);
  await expect(boxes).toHaveCount(1);
  await boxes.check();
  await button(t.selection + " (2)").click();
  await expect(dialog.locator("input:checked")).toHaveCount(2);
  await page.keyboard.press("Escape");
  for (const id of extra)
    expect(
      (await request.delete(org + "/documents/" + id, { headers })).ok(),
    ).toBe(true);
  await label(t.scope).selectOption("b" + root);
  await button(t.chooseDocuments).click();
  const search = dialog.getByRole("searchbox");
  await expect(search).toBeFocused();
  await expect(boxes).toHaveCount(2);
  await expect(dialog).not.toContainText("SECRET_D");
  await expect(button(t.applySelection)).toBeDisabled();
  await search.fill("incident");
  await expect(boxes).toHaveCount(1);
  await page.keyboard.press("Tab");
  await expect(boxes).toBeFocused();
  await page.keyboard.press("Space");
  await search.fill("");
  await expect(boxes).toHaveCount(2);
  await dialog.getByRole("checkbox", { name: /Procédure/ }).check();
  await button(t.selection + " (2)").click();
  await expect(dialog.locator("input:checked")).toHaveCount(2);
  await button(t.available).click();
  await expect(button(t.applySelection)).toBeEnabled();
  await screen("selection");
  await button(t.applySelection).click();
  await expect(label(t.scope)).toBeDisabled();
  await button(t.chooseDocuments + " (2)").click();
  await button(t.clearSelection).click();
  await expect(button(t.applySelection)).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(button(t.chooseDocuments + " (2)")).toBeFocused();
  await button(t.chooseDocuments + " (2)").click();
  await button(t.wholeScope).click();
  await label(t.scope).selectOption("t" + api);
  const question = english
    ? "What is the response time for a P1 incident?"
    : "Quel est le délai de prise en charge d’un incident P1 ?";
  await expect(label(t.answerMode)).toHaveValue("auto");
  await label(t.question).fill(question);
  await screen("scope");
  await button(t.chooseDocuments).click();
  await expect(boxes).toHaveCount(1);
  await boxes.check();
  await button(t.applySelection).click();
  await expect(label(t.question)).toHaveValue(question);
  await nav(t.account);
  await page
    .getByRole("combobox", { name: t.preference, exact: true })
    .selectOption(english ? "fr" : "en");
  await button(t.save).click();
  await expect(page.getByRole("heading", { name: alt.account })).toBeVisible();
  await nav(alt.assistant, alt);
  await expect(label(alt.scope)).toHaveValue("t" + api);
  await expect(label(alt.scope)).toBeDisabled();
  await expect(button(alt.chooseDocuments + " (1)")).toBeVisible();
  await expect(label(alt.question)).toHaveValue(question);
  await nav(alt.account, alt);
  await page
    .getByRole("combobox", { name: alt.preference, exact: true })
    .selectOption(english ? "en" : "fr");
  await button(alt.save).click();
  await expect(page.getByRole("heading", { name: t.account })).toBeVisible();
  await nav(t.assistant);
  let requestKey = "";
  let acceptedId = "";
  await page.route(
    "**/answers",
    async (route) => {
      requestKey = route.request().headers()["idempotency-key"] ?? "";
      const reply = await route.fetch();
      expect(reply.ok()).toBe(true);
      acceptedId = (await reply.json()).id;
      await route.abort("connectionreset");
    },
    { times: 1 },
  );
  await label(t.question).press("Enter");
  await expect(page.getByRole("alert")).toHaveText(t.deliveryUnknown);
  await expect(label(t.question)).toHaveValue(question);
  await expect(label(t.question)).toBeFocused();
  await expect(label(t.scope)).toHaveValue("t" + api);
  expect(requestKey).toBeTruthy();
  await screen("answer-recovery");
  const recovered = page.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().endsWith("/answers"),
  );
  // Move to the first citation as soon as it appears, before the next paint.
  await page.evaluate(() => {
    const observer = new MutationObserver(() => {
      const citation = document.querySelector<HTMLButtonElement>(".cite");
      if (citation) {
        observer.disconnect();
        citation.focus();
      }
    });
    observer.observe(document.body, { childList: true, subtree: true });
  });
  await label(t.question).press("Enter");
  const response = await recovered;
  expect(response.request().headers()["idempotency-key"]).toBe(requestKey);
  const completed = await response.json();
  expect(completed.id).toBe(acceptedId);
  expect(completed.turns).toHaveLength(1);
  await expect(page.locator(".answer")).toContainText("15 minutes");
  await page.evaluate(
    () =>
      new Promise<void>((done) =>
        requestAnimationFrame(() => requestAnimationFrame(() => done())),
      ),
  );
  await expect(button(t.seeSource + " 1")).toBeFocused();
  if (process.env.CAPTURE) await label(t.question).focus();
  await screen("answer");
  if (process.env.CAPTURE) await button(t.seeSource + " 1").focus();
  await page.keyboard.press("Enter");
  await expect(dialog).toContainText(t.page + " 2");
  await expect(dialog).toContainText("15 minutes");
  const url = await dialog.getByRole("link").getAttribute("href");
  expect(url).toBeTruthy();
  expect((await request.get(url ?? "")).status()).toBe(404);
  const file = await page.request.get(url ?? "", { maxRetries: 1 });
  expect((await file.body()).equals(pdf)).toBe(true);
  const region = dialog.getByAltText(t.reviewVisual);
  await expect
    .poll(() =>
      region.evaluate(
        (el) => el instanceof HTMLImageElement && el.naturalWidth > 0,
      ),
    )
    .toBe(true);
  await expect(dialog.locator(".sourceDoc")).toContainText(t.nativeText);
  await screen("source");
  const link = dialog.getByRole("link");
  await page.route(
    "**/versions/*/file?original=true",
    (route) =>
      route.fulfill({ status: 503, json: { code: "integrity_failed" } }),
    { times: 1 },
  );
  await link.press("Enter");
  await expect(dialog.getByRole("alert")).toHaveText(t.integrity_failed);
  const downloaded = page.waitForEvent("download");
  await link.press("Enter");
  const original = await downloaded;
  expect(original.suggestedFilename()).toBe("Gestion des incidents.pdf");
  expect(readFileSync(await original.path()).equals(pdf)).toBe(true);
  await expect(dialog.getByRole("alert")).toHaveCount(0);
  if (mobile) await button(t.back).click();
  else await page.keyboard.press("Escape");
  await expect(button(t.seeSource + " 1")).toBeFocused();
  await button(t.chooseDocuments + " (1)").click();
  await button(t.wholeScope).click();
  await label(t.scope).selectOption("");
  await expect(page.locator(".answer")).toHaveCount(0);
  await button(t.past).click();
  await expect(dialog).toContainText(question);
  await screen("history");
  await dialog.getByText(question, { exact: false }).first().click();
  await expect(page.locator(".answer")).toContainText("15 minutes");
  await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
  await expect(label(t.scope)).toHaveValue("t" + api);
  await expect(page.locator(".reply h3")).toContainText("Fast");
  await button(t.newChat).click();
  await label(t.answerMode).selectOption("deep_think");
  const comparison = english
    ? "Compare P1 and P2 response times"
    : "Comparer les délais P1 et P2";
  await label(t.question).fill(comparison);
  await button(t.send).press("Enter");
  const line = page.locator(".researchLine");
  await expect(line).toHaveCount(1);
  await expect(line).toHaveAttribute("aria-expanded", "false");
  const runId = await page.locator(".research").getAttribute("data-run");
  await line.press("Enter");
  await expect(page.getByText(t.researchPlan, { exact: true })).toBeVisible();
  await expect(page.locator(".researchLog section")).toHaveCount(2);
  await expect(page.locator(".researchLog")).not.toContainText("SECRET_D");
  await expect(line).toHaveCount(1);
  await page.reload();
  await expect(line).toHaveCount(1);
  await expect(line).toHaveAttribute("aria-expanded", "false");
  await expect(page.locator(".research")).toHaveAttribute(
    "data-run",
    runId ?? "",
  );
  await expect(line).toContainText(t.researchPartial, { timeout: 15000 });
  await expect(page.locator(".answer")).toContainText("15 minutes");
  await line.press("Space");
  await expect(
    page.locator(".researchLog section").nth(1).locator(".attempt"),
  ).toHaveCount(2);
  await expect(page.locator(".researchLog")).not.toContainText("SECRET_D");
  await expect(page.locator(".chatLog")).toHaveCount(1);
  expect(
    await page
      .locator(".chatLog")
      .evaluate((node) => node.scrollWidth <= node.clientWidth),
  ).toBe(true);
  await page.locator(".chatLog").evaluate((node) => (node.scrollTop = 0));
  await screen("research");
  await line.press("Enter");
  await expect(line).toHaveAttribute("aria-expanded", "false");
  await page.reload();
  await expect(page.locator(".research")).toHaveAttribute(
    "data-run",
    runId ?? "",
  );
  await expect(line).toHaveCount(1);
  await expect(line).toHaveAttribute("aria-expanded", "false");
  await button(t.seeSource + " 1").press("Enter");
  await expect(dialog).toContainText("15 minutes");
  if (mobile) await button(t.back).click();
  else await page.keyboard.press("Escape");
  await expect(label(t.answerMode)).toHaveValue("auto");
  await label(t.question).fill(comparison);
  await button(t.send).press("Enter");
  await expect(line).toHaveCount(2);
  await line.last().press("Space");
  await button(t.researchStop).press("Enter");
  await expect(line.last()).toContainText(t.researchCancelled);
  await expect(label(t.question)).toHaveValue(comparison);
  await expect(line).toHaveCount(2);
  await expect(line.first()).toContainText(t.researchPartial);
  await line.last().press("Enter");
  await button(t.chooseDocuments + " (1)").click();
  await expect(dialog).toContainText("Gestion des incidents");
  await data(
    await request.put(org + "/members/" + profile.id, {
      headers,
      data: { teams: [sales], grants: {}, active: true, role: "member" },
    }),
  );
  await expect(page.locator(".answer")).toHaveCount(0, { timeout: 11000 });
  await expect(dialog.getByRole("alert")).toHaveText(t.invalidSelection, {
    timeout: 11000,
  });
  await expect(dialog).not.toContainText("Gestion des incidents");
  await expect(button(t.applySelection)).toBeDisabled();
  await button(t.wholeScope).click();
  expect((await page.request.get(url ?? "", { maxRetries: 1 })).status()).toBe(
    404,
  );
  expect(
    await data(await page.request.get(org + "/conversations")),
  ).toHaveLength(0);
  expect(
    (await data(await page.request.get(org + "/documents"))).items
      .map((d: { title: string }) => d.title)
      .sort(),
  ).toEqual(["Annuaire commun", "Grille commerciale"]);
  await label(t.scope).selectOption("");
  await label(t.question).fill(
    english ? "Repeat the P1 delay" : "Répète le délai P1",
  );
  await button(t.send).click();
  await expect(page.locator(".answer")).toContainText(
    english ? "couldn’t find" : "pas trouvé",
  );
  await screen("abstention");
  await button(t.past).click();
  await dialog.locator(".historyItem .icon").click();
  await button(t.delete).click();
  await expect(dialog).toHaveCount(1);
  await expect(dialog).toContainText(t.emptyHistory);
  await page.keyboard.press("Escape");
  if (mobile) await button(t.menu).click();
  await page
    .getByRole("combobox", { name: t.choose, exact: true })
    .selectOption({ label: "Orion" });
  await expect(
    page.getByRole("heading", { name: alt.assistant, exact: true }),
  ).toBeVisible();
  await expect(page.locator(".answer")).toHaveCount(0);
  await expect(label(alt.scope)).toHaveValue("");
});
