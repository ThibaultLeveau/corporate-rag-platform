import {
  test,
  expect,
  type APIRequestContext,
  type APIResponse,
} from "@playwright/test";
import { en, fr, type Messages } from "../src/i18n";
import { randomUUID } from "node:crypto";

const api = "/api/v1",
  organizations = api + "/organizations";
const password = process.env.TEST_PASSWORD ?? "";
const platformModel = process.env.EMBEDDING_MODEL || "fixture";
async function data(response: APIResponse) {
  expect(response.ok(), response.url() + " " + response.status()).toBeTruthy();
  return response.json();
}
async function auth(client: APIRequestContext) {
  const me = await data(await client.get(api + "/session"));
  return { "X-CSRF-Token": String(me.csrf) };
}
test("organization administration and access boundaries", async ({
  page,
  playwright,
  request,
}, info) => {
  test.setTimeout(75000);
  page.setDefaultTimeout(4500);
  const mobile = info.project.name.endsWith("mobile"),
    english = info.project.name.startsWith("en"),
    t = english ? en : fr;
  const domain = info.project.name + ".example.com";
  const owner = "camille@" + domain;
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const select = (name: string) =>
    page.getByRole("combobox", { name, exact: true });
  const heading = (name: string) =>
    page.getByRole("heading", { name, exact: true });
  const dialog = page.getByRole("dialog");
  async function screen(name: string) {
    await page.evaluate(() => document.fonts.ready);
    if (name !== "provider-changed")
      await page.evaluate(() => window.scrollTo(0, 0));
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + info.project.name + ".png",
        animations: "disabled",
      });
  }
  async function nav(name: string, locale: Messages = t) {
    if (mobile) await button(locale.menu).click();
    await button(name).click();
  }

  await page.goto("/");
  await expect(label(t.email)).toBeVisible();
  await screen("login");
  await label(t.email).fill("operator@example.com");
  await label(t.password).fill(password);
  await button(t.connect).click();
  await nav(t.evaluations);
  await expect(page.getByText(t.evNoOrg)).toBeVisible();
  await nav(t.embeddings);
  await expect(select(t.embeddings)).toHaveValue(platformModel);
  await expect(select(t.embeddings)).toBeDisabled();
  await screen("embeddings");
  const manual = await page.context().newPage();
  const response = await manual.goto(
    "/docs/technique?lang=" + (english ? "en" : "fr"),
  );
  expect(response?.status()).toBe(200);
  expect(response?.headers()["cache-control"]).toContain("no-store");
  await manual.locator('a[href="#backup"]').click();
  await expect(manual.locator("h2#backup")).toBeInViewport();
  await expect(manual.locator("h2#backup")).toHaveText(
    english ? "Backup and restore" : "Sauvegarde et restauration",
  );
  expect(
    await manual.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  if (mobile) {
    const jump = manual.locator('a[href="#contents"]');
    await expect(jump).toBeInViewport();
    await jump.press("Enter");
    await expect(manual.locator("nav")).toBeFocused();
  }
  await expect(manual.locator("nav")).toBeInViewport();
  await manual.locator('nav a[href="#architecture"]').press("Enter");
  await expect(manual.locator("h2#architecture")).toBeInViewport();
  await manual.close();
  await nav(t.organizations);
  await button(t.createOrg).click();
  await label(t.orgName).fill("Atlas");
  await label(t.ownerEmail).fill(owner);
  if (process.env.CAPTURE)
    await dialog.screenshot({
      path: "public/guide/organization-" + info.project.name + ".png",
      animations: "disabled",
    });
  await dialog.getByRole("button", { name: t.create, exact: true }).click();
  await expect(label(t.link)).toBeVisible();
  const primaryUrl = await label(t.link).inputValue();
  await button(t.done).click();
  const created = await data(await page.request.get(organizations));
  const primary = created.find((row: { email: string }) => row.email === owner);
  const path = organizations + "/" + primary.id;
  const second = await data(
    await page.request.post(organizations, {
      headers: await auth(page.request),
      data: { name: "Orion", email: owner },
    }),
  );
  await nav(t.signOut);
  await page.goto(primaryUrl);
  await expect(label(t.name)).toBeVisible();
  await screen("accept");
  await label(t.name).fill("Camille Durand");
  await label(t.password).fill(password);
  await button(t.join).click();
  await expect(heading(fr.assistant)).toBeVisible();
  if (mobile) await button(fr.menu).click();
  await expect(button(fr.evaluations)).toBeVisible();
  await button(fr.settings).click();
  if (english) {
    await select(fr.defaultLang).selectOption("en");
    await page
      .locator("section")
      .filter({ has: heading(fr.general) })
      .getByRole("button", { name: fr.save })
      .click();
    await expect(heading(en.settings)).toBeVisible();
    await nav(en.structure);
    await nav(en.settings);
  }
  await select(t.provider).selectOption("Alpha");
  await select(t.model).selectOption("alpha-mini");
  await screen("settings");
  let visible = ["alpha-mini"];
  await page.route("**/generation/models", (route) => {
    expect(route.request().method()).toBe("POST");
    expect(route.request().postData()).toBeNull();
    return route.fulfill({ json: { provider: "Alpha", models: visible } });
  });
  const key = randomUUID();
  await label(t.key).fill(key);
  await page
    .locator("section")
    .filter({ has: heading(t.modelTitle) })
    .getByRole("button", { name: t.save })
    .click();
  await expect(page.getByText(t.configured, { exact: true })).toBeVisible();
  expect(await page.content()).not.toContain(key);
  expect(
    await page.evaluate(() => JSON.stringify([localStorage, sessionStorage])),
  ).not.toContain(key);
  await expect(page.getByText(t.detectedOne)).toBeVisible();
  await expect(select(t.model).locator("option:enabled")).toHaveCount(1);
  await screen("configured");
  visible = [];
  await button(t.refreshModels).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(t.noModels)).toBeVisible();
  await expect(select(t.model)).toBeDisabled();
  await expect(select(t.model)).toHaveValue("alpha-mini");
  visible = ["alpha"];
  await button(t.refreshModels).click();
  await expect(page.getByText(t.missingModel)).toBeVisible();
  await expect(select(t.model)).toHaveValue("alpha-mini");
  await page.route(
    "**/generation/models",
    (route) => route.fulfill({ status: 424, json: { code: "listing_denied" } }),
    { times: 1 },
  );
  await button(t.refreshModels).click();
  await expect(
    page.getByText(t.listing_denied, { exact: false }),
  ).toBeVisible();
  await expect(select(t.model).locator("option:enabled")).toHaveCount(2);
  await page.route(
    "**/generation/models",
    (route) => route.fulfill({ status: 424, json: { code: "key_refused" } }),
    { times: 1 },
  );
  await button(t.refreshModels).click();
  await expect(page.getByText(t.key_refused, { exact: false })).toBeVisible();
  await page.route(
    "**/generation/test",
    (route) => route.fulfill({ status: 424, json: { code: "key_refused" } }),
    { times: 1 },
  );
  await button(t.test).click();
  await expect(page.getByRole("alert")).toHaveText(t.key_refused);
  await page.route(
    "**/generation/test",
    (route) =>
      route.fulfill({ status: 409, json: { code: "provider_changed" } }),
    { times: 1 },
  );
  await button(t.test).focus();
  await page.keyboard.press("Enter");
  const stale = page.getByRole("alert");
  await expect(stale).toHaveText(t.provider_changed);
  await expect(page.getByText(t.success)).toHaveCount(0);
  expect(await page.content()).not.toContain(key);
  await stale.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await expect(stale).toBeInViewport({ ratio: 1 });
  await expect(page.getByText(t.key_refused, { exact: false })).toHaveCount(0);
  await expect(button(t.test)).toHaveCount(0);
  await expect(button(t.reloadConnection)).toBeFocused();
  await screen("provider-changed");
  visible = ["alpha-mini"];
  await button(t.reloadConnection).press("Enter");
  await expect(stale).toHaveCount(0);
  await expect(page.getByText(t.detectedOne)).toBeVisible();
  visible = ["alpha"];
  await page.route(
    "**/generation/test",
    (route) => route.fulfill({ json: { ok: true } }),
    { times: 1 },
  );
  await button(t.test).click();
  await expect(page.getByText(t.success)).toBeVisible();
  await button(t.replace).click();
  await label(t.key).fill(randomUUID());
  await page
    .locator("section")
    .filter({ has: heading(t.modelTitle) })
    .getByRole("button", { name: t.save })
    .click();
  await expect(button(t.replace)).toBeVisible();
  await expect(page.getByText(t.missingModel)).toBeVisible();
  await select(t.model).selectOption("alpha");
  // The list already matches the unsaved selection. Only a completed PUT
  // confirms that navigating away will preserve the chosen model.
  await expect(page.getByText(t.detectedOne)).toBeVisible();
  const savedModel = page.getByText(t.keySaved, { exact: true });
  await expect(savedModel).toHaveCount(0);
  await page
    .locator("section")
    .filter({ has: heading(t.modelTitle) })
    .getByRole("button", { name: t.save })
    .click();
  await expect(savedModel).toBeVisible();
  await expect(page.getByText(t.detectedOne)).toBeVisible();
  await nav(t.structure);
  await nav(t.settings);
  await expect(page.getByText(t.detectedOne)).toBeVisible();
  await expect(select(t.model)).toHaveValue("alpha");
  await button(t.replace).click();
  await button(t.cancel).click();
  await button(t.remove).click();
  await dialog.getByRole("button", { name: t.remove }).click();
  await expect(page.getByText(t.missing)).toBeVisible();
  await page.unroute("**/generation/models");
  await button(t.providers).focus();
  await page.keyboard.press("Enter");
  const connection = (provider: string, purpose: string, saved: boolean) =>
    button([provider, purpose, saved ? t.configured : t.addKey].join(" · "));
  async function connect(provider: string, purpose: string) {
    await connection(provider, purpose, false).click();
    const entry = dialog.getByLabel(t.key, { exact: true });
    await expect(entry).toBeFocused();
    const value = randomUUID();
    await entry.fill(value);
    await dialog.getByRole("button", { name: t.addKey, exact: true }).click();
    await expect(connection(provider, purpose, true)).toBeVisible();
    expect(await page.content()).not.toContain(value);
    expect(
      await page.evaluate(() => JSON.stringify([localStorage, sessionStorage])),
    ).not.toContain(value);
  }
  await connect("OpenAI", t.generation);
  await connect("Claude", t.generation);
  await connect("Mistral", t.embedding);
  await expect(connection("Claude", t.embedding, false)).toHaveCount(0);
  if (process.env.CAPTURE)
    await dialog.screenshot({
      path: "public/guide/providers-" + info.project.name + ".png",
      animations: "disabled",
    });
  await connection("Mistral", t.embedding, true).click();
  await select(t.testModel).selectOption("mistral-embed");
  await dialog.getByRole("button", { name: t.test, exact: true }).click();
  await expect(dialog.getByText(t.success)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  const generator = page
    .locator("section")
    .filter({ has: heading(t.modelTitle) });
  for (const [provider, model] of [
    ["OpenAI", "gpt-4.1-mini"],
    ["Claude", "claude-sonnet-5-5"],
    ["OpenAI", "gpt-4.1-mini"],
  ] satisfies [string, string][]) {
    await select(t.provider).selectOption(provider);
    await expect(generator.getByLabel(t.key, { exact: true })).toHaveCount(0);
    await select(t.model).selectOption(model);
    await generator.getByRole("button", { name: t.save, exact: true }).click();
    await expect(
      generator.getByRole("button", { name: t.test, exact: true }),
    ).toBeEnabled();
    await expect(select(t.model)).toHaveValue(model);
  }
  await expect(
    select(t.embeddingProvider).getByRole("option", { name: "Claude" }),
  ).toHaveCount(0);
  await select(t.embeddingProvider).selectOption("Mistral");
  await select(t.embeddingModel).selectOption("mistral-embed");
  const embedPanel = page
    .locator("section")
    .filter({ has: heading(t.embeddings) });
  await embedPanel.scrollIntoViewIfNeeded();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  if (process.env.CAPTURE)
    await embedPanel.screenshot({
      path: "public/guide/org-index-" + info.project.name + ".png",
      animations: "disabled",
    });
  await button(t.applyIndex).click();
  await button(t.confirmIndex).click();
  await expect(dialog).toHaveCount(0);
  const syntheticHeaders = await auth(page.request);
  const draft = await data(
    await page.request.post(path + "/documents", {
      headers: syntheticHeaders,
      data: {
        title: "Atlas",
        format: "txt",
        content: Buffer.from("P1 15 minutes").toString("base64"),
      },
    }),
  );
  const resource = path + "/documents/" + draft.id;
  await expect
    .poll(
      async () => (await data(await page.request.get(resource))).latest.state,
      { timeout: 15000 },
    )
    .toBe("ready");
  await nav(t.structure);
  await nav(t.settings);
  await expect(select(t.model)).toHaveValue("gpt-4.1-mini");
  await expect(select(t.embeddingProvider)).toHaveValue("Mistral");
  await expect(select(t.embeddingModel)).toHaveValue("mistral-embed");
  await select(t.embeddingProvider).selectOption("");
  await button(t.applyIndex).click();
  await button(t.rebuildIndex).click();
  await expect(dialog).toHaveCount(0);
  await expect(select(t.embeddingModel)).toHaveValue(platformModel, {
    timeout: 15000,
  });
  expect(
    (await data(await page.request.get(path + "/embeddings"))).job,
  ).toBeNull();
  const hits = await data(
    await page.request.post(path + "/search", {
      headers: syntheticHeaders,
      data: { question: "P1" },
    }),
  );
  expect(hits[0].document_id).toBe(draft.id);
  await data(
    await page.request.delete(resource, { headers: syntheticHeaders }),
  );
  await button(t.providers).click();
  await connection("Mistral", t.embedding, true).click();
  await dialog.getByRole("button", { name: t.remove, exact: true }).click();
  await page
    .getByRole("dialog", { name: t.removeAsk })
    .getByRole("button", { name: t.remove, exact: true })
    .click();
  await expect(connection("Mistral", t.embedding, false)).toBeVisible();
  await expect(connection("OpenAI", t.generation, true)).toBeVisible();
  await page.keyboard.press("Escape");
  await nav(t.structure);
  await button(t.addBranch).click();
  await expect(label(t.branchName)).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await button(t.addBranch).click();
  await label(t.branchName).fill("Ingénierie");
  await dialog.getByRole("button", { name: t.create, exact: true }).click();
  await expect(button(t.addTeam)).toBeVisible();
  const ownerHeaders = await auth(page.request);
  async function directory() {
    return data(await page.request.get(path + "/directory"));
  }
  const root = (await directory()).branches[0].id;
  async function create(kind: string, name: string, parent_id: string | null) {
    const result = await data(
      await page.request.post(path + "/structure/" + kind, {
        headers: ownerHeaders,
        data: { name, parent_id },
      }),
    );
    return String(result.id);
  }
  const platform = await create("branches", "Plateforme", root),
    commerce = await create("branches", "Commerce", null);
  const sales = await create("teams", "Ventes", commerce),
    network = await create("teams", "Réseau", root);
  await page.reload();
  await nav(t.structure);
  await button(t.addTeam).click();
  await label(t.teamName).fill("API");
  await dialog
    .getByRole("combobox", { name: t.branch, exact: true })
    .selectOption(platform);
  await dialog.getByRole("button", { name: t.create, exact: true }).click();
  await expect(button(t.editTeam + " · API")).toBeVisible();
  const apiTeam = (await directory()).teams[0].id;
  const guest = await playwright.request.newContext({
    baseURL: process.env.BASE_URL,
  });
  for (const [name, role, teams] of [
    ["Léa Bernard", "member", [apiTeam, sales]],
    ["Alex Martin", "admin", [network]],
    ["Hugo Petit", "member", [apiTeam]],
    ["Sarah Lopez", "member", [sales]],
  ] satisfies [string, string, string[]][]) {
    const invitation = await data(
      await page.request.post(path + "/invitations", {
        headers: ownerHeaders,
        data: { email: name.split(" ")[1]?.toLowerCase() + "@" + domain, role },
      }),
    );
    const account = await data(
      await guest.post(api + "/invitations/accept", {
        data: { token: invitation.token, name, password },
      }),
    );
    await data(
      await page.request.put(path + "/members/" + account.id, {
        headers: ownerHeaders,
        data: { role, teams, active: true, grants: {} },
      }),
    );
  }
  expect((await guest.get(path + "/directory")).status()).toBe(403);
  expect((await guest.get(path + "/generation")).status()).toBe(403);
  await guest.dispose();
  await page.reload();
  await nav(t.structure);
  await expect(button(t.editTeam + " · API")).toBeVisible();
  await screen("structure");
  if (mobile) await select(t.branch).selectOption(platform);
  else await button("Plateforme").click();
  await button(t.editBranch).click();
  await select(t.parent).selectOption(commerce);
  await button(t.preview).click();
  await expect(heading(t.impact)).toBeVisible();
  await screen("move");
  await button(t.confirmMove).click();
  await expect(dialog).toHaveCount(0);
  await nav(t.members);
  await expect(button(t.editMember + " · Léa Bernard")).toBeVisible();
  await screen("members");
  await button(t.editMember + " · Léa Bernard").click();
  await expect(select(t.status)).toBeVisible();
  await screen("permissions");
  await select(t.status).selectOption("suspended");
  await dialog.getByRole("button", { name: t.save }).click();
  await expect(page.getByText(t.suspended, { exact: true })).toBeVisible();
  await button(t.invite).click();
  await label(t.email).fill("malik@" + domain);
  await screen("invite");
  await button(t.newLink).click();
  await expect(label(t.link)).toBeVisible();
  await button(t.done).click();
  await nav(t.invitations);
  await button(t.revoke).click();
  await dialog.getByRole("button", { name: t.revoke }).click();
  await expect(page.getByText(t.noInvitations)).toBeVisible();
  await nav(t.structure);
  const longName = "Long-" + "a".repeat(90);
  const dense = [
    longName,
    ...Array.from({ length: 16 }, (_, i) => "Department " + i),
  ];
  for (const name of dense) await create("teams", name, platform);
  await page.reload();
  await nav(t.structure);
  await expect(button(t.editTeam + " · " + longName)).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.getByRole("searchbox").fill(longName);
  await expect(page.locator(".teamRow")).toHaveCount(1);
  await nav(t.account);
  await screen("account");
  await select(t.preference).selectOption(english ? "fr" : "en");
  await button(t.save).click();
  const alt = english ? fr : en;
  await expect(heading(alt.account)).toBeVisible();
  await page.reload();
  await expect(heading(alt.assistant)).toBeVisible();

  const other = await data(
    await request.post(api + "/invitations/accept", {
      data: { name: "Camille Durand", token: second.token, password },
    }),
  );
  expect(other.organizations).toHaveLength(2);
  await page.reload();
  await expect(heading(alt.assistant)).toBeVisible();
  if (mobile) await button(alt.menu).click();
  await select(alt.choose).selectOption(second.org_id);
  // Both organizations can already show the assistant in French.
  // Wait for the new workspace before following a navigation action.
  await expect(page.locator(".crumb span").first()).toHaveText("Orion");
  await expect(heading(fr.assistant)).toBeVisible();
  await nav(fr.structure, fr);
  await expect(button(fr.addBranch)).toBeVisible();
  await expect(page.getByText("Ingénierie")).toHaveCount(0);
  await nav(fr.signOut, fr);
  await expect(label(t.email)).toBeVisible();
  await label(t.email).fill("lopez@" + domain);
  await label(t.password).fill(password);
  await button(t.connect).click();
  await expect(heading(t.assistant)).toBeVisible();
  if (mobile) await button(t.menu).click();
  await expect(button(t.settings)).toHaveCount(0);
  await expect(button(t.evaluations)).toHaveCount(0);
  await expect(button(t.members)).toHaveCount(0);
  expect((await page.request.get(path + "/generation")).status()).toBe(403);
});
