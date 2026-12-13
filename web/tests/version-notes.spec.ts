import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Save version notes, compare concurrent edits and invalidate open forms", async ({
  page,
  request,
}, info) => {
  test.setTimeout(80000);
  page.setDefaultTimeout(7500);
  const project = info.project.name;
  const mobile = project.endsWith("mobile");
  const french = project.startsWith("fr");
  const t = french ? fr : en;
  const domain = project + ".notes.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const dialog = page.getByRole("dialog").last();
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
      .locator("html,dialog[open],.versionNote,.currentNote,.versionLine")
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
  await page.goto("/");
  await label(t.email).fill("lea@" + domain);
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await expect(
    page.getByRole("heading", { name: t.assistant, exact: true }),
  ).toBeVisible();
  const user = await (await page.request.get("/api/v1/session")).json();
  const headers = { "X-CSRF-Token": user.csrf };
  const title = french ? "Astreinte API" : "API on-call";
  const first = french
    ? "Le délai de prise en charge des incidents P1 passe à 15 minutes, y compris le week-end."
    : "The P1 response time is now 15 minutes, including weekends.";
  const local = french
    ? "Le délai de 15 minutes s’applique aussi les jours fériés."
    : "The 15-minute response time also applies on public holidays.";
  const other = french
    ? "Le responsable d’astreinte confirme la prise en charge."
    : "The on-call lead confirms receipt.";
  const drafts = org + "/article-drafts";
  const draft = await page.request.post(drafts, {
    headers,
    data: { team_id: api, title, markdown: "## Atlas\n\nP1 · 15 minutes" },
  });
  expect(draft.status()).toBe(201);
  const release = await page.request.post(
    drafts + "/" + (await draft.json()).id + "/publish",
    { headers, data: { revision: 1 } },
  );
  expect(release.status()).toBe(202);
  const path = org + "/documents/" + (await release.json()).id;
  await expect
    .poll(async () => (await (await page.request.get(path)).json()).published, {
      timeout: 16000,
    })
    .toBe(1);
  const note = path + "/versions/1/note";
  if (mobile) await button(t.menu).click();
  await button(t.documents).click();
  await button(title).press("Enter");
  await button(t.versions).press("Enter");
  const add = button(t.noteAdd + " · v1");
  const view = button(t.versionNote + " · v1");
  await add.press("Enter");
  const text = page.getByRole("textbox", { name: t.noteLabel, exact: true });
  await text.fill(first);
  await page.keyboard.press("Escape");
  await expect(dialog).toContainText(t.noteLost);
  await page.keyboard.press("Escape");
  await expect(text).toHaveValue(first);
  const save = button(t.save);
  await save.focus();
  await capture("version-note");
  let writes = 0;
  await page.route(note, async (route) => {
    if (route.request().method() !== "PUT") return route.continue();
    writes++;
    expect((await route.fetch()).ok()).toBeTruthy();
    await route.abort("failed");
  });
  await save.press("Enter");
  await expect(view).toBeFocused();
  expect(writes).toBe(1);
  await page.unroute(note);
  await view.press("Enter");
  await expect(text).toHaveValue(first);
  await text.fill(local);
  async function replace(value: string) {
    const current = await (await page.request.get(note)).json();
    expect(
      (
        await page.request.put(note, {
          headers,
          data: { revision: current.revision, text: value },
        })
      ).ok(),
    ).toBeTruthy();
  }
  await replace(other);
  await save.press("Enter");
  await expect(page.locator(".currentNote")).toContainText(other);
  await expect(text).toHaveValue(local);
  await expect(save).toBeDisabled();
  await button(t.noteResume).focus();
  await capture("version-note-conflict");
  await button(t.noteResume).press("Enter");
  await expect(text).toBeFocused();
  await save.press("Enter");
  await expect(view).toBeFocused();
  await view.press("Enter");
  await expect(text).toHaveValue(local);
  await button(t.noteClear).press("Enter");
  await replace(first);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.locator(".versionNote textarea")).toHaveValue(first);
  await dialog
    .getByRole("button", { name: t.noteClear, exact: true })
    .press("Enter");
  await expect(dialog.getByRole("alert")).toContainText(t.note_conflict);
  await expect(text).toHaveValue(first);
  await button(t.noteClear).press("Enter");
  await dialog
    .getByRole("button", { name: t.noteClear, exact: true })
    .press("Enter");
  await expect(add).toBeFocused();
  await add.press("Enter");
  await text.fill(first);
  await save.press("Enter");
  await view.press("Enter");
  await expect(text).toHaveValue(first);
  const revoke = await request.put(org + "/members/" + user.id, {
    data: { role: "member", teams: [api], active: true, grants: {} },
    headers: { "X-CSRF-Token": owner.csrf },
  });
  expect(revoke.ok()).toBeTruthy();
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(text).toHaveCount(0);
  expect((await page.request.get(note)).status()).toBe(403);
  await expect(page.getByText(first)).toHaveCount(0);
});
