import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Link a publication without copying its contents and lose access while it is open", async ({
  request,
  page,
}, info) => {
  test.setTimeout(80000);
  const project = info.project.name;
  const mobile = project.endsWith("mobile");
  const french = project.startsWith("fr");
  const t = french ? fr : en;
  const domain = project + ".links.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const dialog = page.getByRole("dialog").last();
  const body = page.getByRole("textbox", { name: t.draftBody });
  const title = french ? "Gestion des incidents" : "Incident response";
  const target = french ? "Permanence commerciale" : "Sales on-call";
  const summary = french
    ? "Incident P1. Répondre sous 15 minutes."
    : "P1 incident. Respond within 15 minutes.";
  const reference = french
    ? "Appeler le relais de garde avant 18 h."
    : "Call the on-call team before 6 pm.";
  const owner = await (
    await request.post("/api/v1/session", {
      data: { email: "camille@" + domain, password: process.env.TEST_PASSWORD },
    })
  ).json();
  const org = "/api/v1/organizations/" + owner.selected;
  const drafts = org + "/article-drafts";
  let external = 0;
  await page.route("https://invalid.example/**", (route) => {
    external++;
    return route.abort();
  });
  async function capture(name: string) {
    await page.evaluate(() => document.fonts.ready);
    for (const node of await page
      .locator(
        "html,dialog[open],.articleModes,.articleTools,.draftEditor,.referencePicker,.referenceOptions,.referenceReader",
      )
      .all()) {
      expect(
        await node.evaluate((el) => el.clientWidth >= el.scrollWidth),
      ).toBe(true);
    }
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + project + ".png",
        animations: "disabled",
      });
  }
  async function docs() {
    if (mobile) await button(t.menu).click();
    await button(t.documents).click();
    if (mobile) await button(t.browseFolders).click();
  }
  await page.goto("/");
  await label(t.email).fill("lea@" + domain);
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await docs();
  const directory = await (await request.get(org + "/directory")).json();
  const team = (name: string) =>
    directory.teams.find((x: { name: string }) => x.name === name).id;
  const api = team("API"),
    sales = team("Ventes"),
    network = team("Réseau");
  const user = await (await page.request.get("/api/v1/session")).json();
  const headers = { "X-CSRF-Token": owner.csrf };
  for (const [actor, name, content, id, csrf] of [
    [request, "Nebula 42", "INTERNAL-3340", network, owner.csrf],
    [page.request, target, reference, sales, user.csrf],
  ] as const) {
    const auth = { "X-CSRF-Token": csrf };
    const created = await actor.post(drafts, {
      headers: auth,
      data: { title: name, markdown: "**" + content + "**", team_id: id },
    });
    expect(created.status()).toBe(201);
    const result = await actor.post(
      drafts + "/" + (await created.json()).id + "/publish",
      { headers: auth, data: { revision: 1 } },
    );
    expect(result.status()).toBe(202);
    const doc = org + "/documents/" + (await result.json()).id;
    await expect
      .poll(async () => (await (await actor.get(doc)).json()).published, {
        timeout: 16000,
      })
      .toBe(1);
  }
  await button(t.catalogueNew).click();
  await label(t.audience).selectOption("t" + api);
  await label(t.draftTitle).fill(title);
  await body.click();
  await page.keyboard.insertText(summary + " ");
  await expect(page.getByText(t.draftSaved)).toBeVisible();
  await button(t.articleLink).press("Enter");
  await expect(label(t.articleUrl)).toBeVisible();
  await button(t.referenceInternal).press("Enter");
  const search = label(t.searchDocs);
  await expect(search).toBeFocused();
  await search.fill("Nebula");
  await expect(dialog.getByRole("status")).toHaveText(t.noMatch);
  await expect(dialog).not.toContainText("Nebula 42");
  await search.fill(target.slice(0, 4));
  const result = dialog.getByRole("button", { name: target });
  await result.press("Enter");
  await expect(result).toHaveAttribute("aria-pressed", "true");
  await button(t.articleInsert).focus();
  await capture("article-internal");
  await button(t.articleInsert).press("Enter");
  await expect(body.locator(".documentReference")).toHaveText(
    "↗ " + t.referenceOpen,
  );
  await expect(body).not.toContainText(target);
  await expect(page.getByText(t.draftSaved)).toBeVisible();
  const privateDoc =
    drafts + "/" + (await (await page.request.get(drafts)).json()).items[0].id;
  const source = (await (await page.request.get(privateDoc)).json()).markdown;
  expect(source).toContain("[↗](internal/");
  expect(source).not.toContain(target);
  await button(t.articlePreview).click();
  await button(t.referenceOpen).press("Enter");
  await expect(dialog.locator(".passage")).toContainText(reference);
  await page.keyboard.press("Escape");
  await expect(button(t.referenceOpen)).toBeFocused();
  await button(t.articlePublish).press("Enter");
  const confirmation = page.getByRole("dialog", {
    name: t.articleConfirm,
    exact: true,
  });
  await expect(confirmation).toBeVisible();
  await confirmation
    .getByRole("button", { name: t.articlePublish, exact: true })
    .press("Enter");
  await expect(
    page.locator(".docRow").filter({ hasText: title }),
  ).toContainText(t.ready, { timeout: 18000 });
  const pick = label(t.pickFile + " · " + title);
  await pick.press("Space");
  await button(t.changeAudience).press("Enter");
  await label(t.audience).selectOption("t" + sales);
  await button(t.previewAccess).press("Enter");
  await expect(dialog).toContainText(t.outgoingLinks + " · 1");
  await expect(dialog).toContainText(t.separateAccess);
  await expect(dialog).toContainText(t.incomingLinks);
  await expect(dialog).not.toContainText(target);
  await expect(dialog).not.toContainText(reference);
  await button(t.confirmAudience).focus();
  await expect(button(t.confirmAudience)).toBeInViewport({ ratio: 1 });
  await capture("transfer-links");
  await page.keyboard.press("Escape");
  await expect(pick).toBeChecked();
  await pick.uncheck();
  await button(title).click();
  await button(t.articleOpen).click();
  await expect(button(t.referenceOpen)).toBeVisible();
  await expect(dialog).not.toContainText(target);
  const event = page.waitForResponse((r) =>
    r.url().includes("/article-links/"),
  );
  await button(t.referenceOpen).press("Enter");
  const loaded = await event;
  expect(loaded.status()).toBe(200);
  expect((await request.get(loaded.url())).status()).toBe(404);
  await expect(dialog).toContainText(target);
  await expect(dialog.locator(".passage")).toContainText(reference);
  await capture("article-linked");
  const readLink = dialog.getByRole("button", {
    name: t.articleOpen,
    exact: true,
  });
  await readLink.press("Enter");
  await expect(dialog.locator(".articleProse strong")).toHaveText(reference);
  await page.keyboard.press("Escape");
  await expect(readLink).toBeFocused();
  const revoked = await request.put(org + "/members/" + user.id, {
    headers,
    data: {
      teams: [api],
      grants: { teams: [api] },
      active: true,
      role: "member",
    },
  });
  expect(revoked.ok()).toBe(true);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(dialog.getByRole("alert")).toHaveText(t.not_found, {
    timeout: 11000,
  });
  await expect(dialog).not.toContainText(reference);
  await expect(dialog).not.toContainText(target);
  await expect(dialog.locator("img,.fileLink")).toHaveCount(0);
  expect((await page.request.get(loaded.url())).status()).toBe(404);
  await page.keyboard.press("Escape");
  await expect(dialog).toContainText(summary);
  await button(t.referenceOpen).press("Enter");
  await expect(dialog.getByRole("alert")).toHaveText(t.not_found);
  expect(external).toBe(0);
});
