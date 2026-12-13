import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Invite one peer, recover a private comment and revoke access in the open review", async ({
  page,
  request,
}, info) => {
  test.setTimeout(80000);
  page.setDefaultTimeout(7500);
  const project = info.project.name;
  const mobile = project.endsWith("mobile");
  const french = project.startsWith("fr");
  const t = french ? fr : en;
  const domain = project + ".reviews.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const dialog = page.getByRole("dialog").last();
  const title = french ? "Astreinte API" : "API on-call";
  const section = french ? "Incident prioritaire" : "Priority incident";
  const note = french
    ? "Les 15 minutes s’appliquent-elles aussi le week-end ?"
    : "Does the 15-minute limit also apply on weekends?";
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
        "html,dialog[open],.reviewNotes,.reviewDraft,.peerList,.reviewWorkspace,.articleProse",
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
  const grant = await request.put(org + "/members/" + owner.id, {
    data: {
      role: "owner",
      teams: [api],
      active: true,
      grants: { teams: [api] },
    },
    headers: { "X-CSRF-Token": owner.csrf },
  });
  expect(grant.ok()).toBeTruthy();
  const drafts = org + "/article-drafts";
  const saved = await (
    await page.request.post(drafts, {
      data: { title, team_id: api, markdown: source },
      headers: { "X-CSRF-Token": user.csrf },
    })
  ).json();
  expect((await request.get(drafts + "/" + saved.id)).status()).toBe(404);
  await button(t.drafts).press("Enter");
  const invite = button(t.reviewInvite + " · " + title);
  await invite.press("Enter");
  await expect(label(t.reviewRecipient)).toBeFocused();
  await label(t.reviewRecipient).fill("unknown");
  await expect(dialog.getByText(t.reviewNoPeer)).toBeVisible();
  await page.keyboard.press("Escape");
  if (await label(t.reviewRecipient).count())
    await page.keyboard.press("Escape");
  await expect(invite).toBeFocused();
  await invite.press("Enter");
  await page.getByRole("button", { name: "Camille Durand" }).press("Enter");
  const search = label(t.reviewRecipient);
  expect(await search.evaluate((el) => el.clientWidth)).toBeGreaterThan(280);
  await capture("article-review");
  const reply = page.waitForResponse(
    (r) => r.url().endsWith("/reviews") && r.request().method() === "POST",
  );
  await button(t.reviewInvite).press("Enter");
  const review = org + "/article-reviews/" + (await (await reply).json()).id;
  await expect(dialog.locator(".articleProse")).toContainText(section);
  await button(t.reviewClose).press("Enter");
  await expect(dialog).toContainText(t.reviewPurge);
  await page.keyboard.press("Escape");
  await expect(button(t.reviewClose)).toBeFocused();
  await page.keyboard.press("Escape");
  await button(t.reviews).press("Enter");
  await expect(dialog).toContainText(t.reviewInboxEmpty);
  await button(t.reviewSent).press("Enter");
  await expect(dialog).toContainText(title);
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await nav(t.signOut);
  await login("camille");
  await button(t.drafts).press("Enter");
  await button(t.reviews).press("Enter");
  await dialog.getByRole("button", { name: new RegExp(title) }).press("Enter");
  await expect(dialog.locator(".articleProse")).toContainText(section);
  await expect(button(t.reviewClose)).toHaveCount(0);
  await dialog
    .getByRole("combobox", { name: t.reviewAnchor, exact: true })
    .selectOption({ index: 2 });
  const comment = dialog.getByRole("textbox", {
    name: t.reviewComment,
    exact: true,
  });
  await comment.fill(note);
  let receipt = "";
  await page.route(
    "**/article-reviews/*/comments",
    async (route) => {
      receipt = route.request().headers()["idempotency-key"] ?? "";
      expect((await route.fetch()).status()).toBe(201);
      await route.abort();
    },
    { times: 1 },
  );
  await button(t.reviewReply).press("Enter");
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(comment).toHaveValue(note);
  const retry = page.waitForResponse((r) => r.url().endsWith("/comments"));
  await button(t.reviewReply).press("Enter");
  expect((await retry).request().headers()["idempotency-key"]).toBe(receipt);
  expect(receipt).toBeTruthy();
  await expect(dialog.locator(".reviewComment")).toHaveCount(1);
  await expect(dialog.locator(".reviewComment")).toContainText(note);
  await expect(comment).toHaveValue("");
  await expect(dialog.locator(".reviewComment small")).not.toContainText("**");
  await capture("article-comment");
  const revoked = await request.put(org + "/members/" + user.id, {
    data: { role: "member", teams: [api], active: true, grants: {} },
    headers: { "X-CSRF-Token": owner.csrf },
  });
  expect(revoked.ok()).toBeTruthy();
  expect((await page.request.get(review)).status()).toBe(404);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(page.getByText(note)).toHaveCount(0);
  await expect(page.locator(".articleProse")).toHaveCount(0);
  await expect(page.locator(".peerChoice")).toHaveCount(0);
});
