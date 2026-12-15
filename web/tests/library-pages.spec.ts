import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";
import type { Model } from "../src/client";

test("Review the full selection across pages and hide it on team revocation", async ({
  page,
  request,
}, info) => {
  test.setTimeout(80000);
  const french = info.project.name.startsWith("fr");
  const t = french ? fr : en;
  const mobile = info.project.name.endsWith("mobile");
  const domain = info.project.name + ".pages.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const bar = page.getByRole("group", { name: t.selection, exact: true });
  const next = page
    .locator(".pager")
    .getByRole("button", { name: t.next, exact: true });
  const previous = page
    .locator(".pager")
    .getByRole("button", { name: t.previous, exact: true });
  async function nav(name: string) {
    if (mobile) await button(t.menu).click();
    await button(name).click();
  }
  await page.goto("/");
  await label(t.email).fill("lea@" + domain);
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await expect(
    page.getByRole("heading", { name: t.assistant, exact: true }),
  ).toBeVisible();
  const who: Model["Profile"] = await (
    await page.request.get("/api/v1/session")
  ).json();
  const org = "/api/v1/organizations/" + who.selected;
  const rights: Model["Access"] = await (
    await page.request.get(org + "/access")
  ).json();
  const team = rights.teams.find((v) => v.name === "API")?.id;
  const sales = rights.teams.find((v) => v.name === "Ventes")?.id;
  expect(team && sales).toBeTruthy();
  const docs = org + "/documents";
  const older = french ? "Conditions de renouvellement" : "Renewal terms";
  const primary = french ? "Escalade des incidents" : "Incident escalation";
  const series = french ? "Fiche de service" : "Service brief";
  const headers = { "X-CSRF-Token": who.csrf };
  async function upload(title: string, team_id: string | undefined) {
    const response = await page.request.post(docs, {
      headers,
      data: {
        title,
        team_id,
        format: "txt",
        content: Buffer.from(
          title +
            (title === primary
              ? " · REF-7421 · Incident P1 · 15 minutes."
              : " · Atlas"),
        ).toString("base64"),
      },
    });
    expect(response.status()).toBe(202);
    return String((await response.json()).id);
  }
  const last = await upload(older, sales);
  async function waitFor(count: number) {
    await expect
      .poll(
        async () =>
          (await (await page.request.get(docs + "?published_only=true")).json())
            .total,
        { timeout: 35000 },
      )
      .toBe(count);
  }
  await waitFor(1);
  for (let i = 1; i <= 19; i++)
    await upload(series + " " + String(i).padStart(2, "0"), team);
  const first = await upload(primary, team);
  await waitFor(21);
  await nav(t.documents);
  const select = (name: string) => label(t.pickFile + " · " + name);
  await select(primary).press("Space");
  await expect(bar).toBeVisible();
  await next.press("Enter");
  await expect(select(older)).toBeVisible();
  await expect(bar).toBeVisible();
  await expect(select(older)).toBeFocused();
  await select(older).press("Space");
  const review = button(t.reviewPicks);
  await expect(review).toContainText("2 / 50");
  await review.press("Enter");
  const dialog = page.getByRole("dialog", { name: t.reviewPicks, exact: true });
  await expect(dialog.locator(".selectionRow strong")).toHaveText([
    primary,
    older,
  ]);
  const checkboxes = dialog.getByRole("checkbox");
  await expect(checkboxes.first()).toBeFocused();
  await expect(dialog).toContainText("Atlas / Ingénierie / Plateforme / API");
  await expect(dialog).toContainText("Atlas / Commerce / Ventes");
  await page.evaluate(() => document.fonts.ready);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  await expect(button(t.applySelection)).toBeInViewport({ ratio: 1 });
  if (process.env.CAPTURE)
    await page.screenshot({
      path: "public/guide/library-pages-" + info.project.name + ".png",
      animations: "disabled",
    });
  await checkboxes.first().press("Space");
  await page.keyboard.press("Escape");
  await expect(review).toBeFocused();
  await expect(review).toContainText("2 / 50");
  await previous.press("Enter");
  await expect(select(primary)).toBeChecked();
  const whole = label(t.selectPage);
  await expect(whole).toBeVisible();
  expect(
    await whole.evaluate(
      (el) => el instanceof HTMLInputElement && el.indeterminate,
    ),
  ).toBe(true);
  await whole.press("Space");
  await expect(review).toContainText("21 / 50");
  await whole.press("Space");
  await expect(review).toContainText("1 / 50");
  await select(primary).press("Space");
  await expect(review).toContainText("2 / 50");
  await review.press("Enter");
  await checkboxes.last().press("Space");
  await button(t.applySelection).press("Enter");
  await expect(review).toContainText("1 / 50");
  await next.press("Enter");
  await expect(select(older)).toBeChecked();
  const selectionURL = /\/documents\?.*batch_ids=/;
  await page.route(selectionURL, (route) =>
    route.fulfill({ status: 503, json: { code: "unavailable" } }),
  );
  await previous.press("Enter");
  await select(primary).check();
  await expect(bar.getByRole("alert")).toHaveText(t.unavailable);
  await expect(button(t.askFrom)).toHaveCount(0);
  await page.unroute(selectionURL);
  await bar.getByRole("button", { name: t.retry }).click();
  await expect(review).toContainText("2 / 50");
  await button(t.askFrom).focus();
  await page.keyboard.press("Enter");
  await expect(button(t.chooseDocuments + " (2)")).toBeVisible();
  const submitted = page.waitForRequest(
    (r) =>
      r.method() === "POST" && new URL(r.url()).pathname === org + "/answers",
  );
  await label(t.question).fill(
    french
      ? "Quel délai pour l’incident P1 REF-7421 ?"
      : "What is the P1 delay for REF-7421?",
  );
  await expect(button(t.send)).toBeEnabled();
  await label(t.question).press("Enter");
  expect((await submitted).postDataJSON().document_ids).toEqual(
    [first, last].sort(),
  );
  await expect(page.locator(".answer")).toContainText("15 minutes");
  await expect(page.locator(".cite")).toHaveCount(1);
  await button(t.seeSource + " 1").press("Enter");
  await expect(page.getByRole("dialog")).toContainText(primary);
  await expect(page.getByRole("dialog")).not.toContainText(older);
  await page.keyboard.press("Escape");
  await nav(t.documents);
  await select(primary).check();
  await next.click();
  await select(older).check();
  await expect(review).toContainText("2 / 50");
  await button(t.tags).click();
  const tags = page.getByRole("dialog", { name: t.editTags });
  await expect(tags).toContainText(primary);
  await expect(tags).toContainText(older);
  await label(t.addTags).fill("atlas");
  await button(t.save).press("Enter");
  await expect(tags).toHaveCount(0);
  await expect(bar).toHaveCount(0);
  await previous.click();
  await expect(page.locator(".fileTags")).toHaveCount(2);
  await select(primary).check();
  await label(t.catalogueSearch).fill(older);
  await expect(bar).toHaveCount(0);
  await expect(page.locator(".fileButton")).toHaveText([older]);
  await label(t.catalogueSearch).fill("");
  await select(primary).check();
  await select(older).check();
  await expect(review).toContainText("2 / 50");
  await review.press("Enter");
  await expect(dialog).toContainText(older);
  const owner = await request.post("/api/v1/session", {
    data: { email: "camille@" + domain, password: process.env.TEST_PASSWORD },
  });
  expect(owner.ok()).toBe(true);
  const admin: Model["Profile"] = await owner.json();
  expect(admin.selected).toBe(who.selected);
  expect(
    (
      await request.put(org + "/members/" + who.id, {
        headers: { "X-CSRF-Token": admin.csrf },
        data: {
          teams: [team],
          grants: { teams: [team] },
          role: "member",
          active: true,
        },
      })
    ).ok(),
  ).toBe(true);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(dialog.getByRole("alert")).toHaveText(t.batchUnavailable, {
    timeout: 8500,
  });
  await expect(dialog).not.toContainText(older);
  await expect(dialog).not.toContainText(primary);
  await expect(dialog.getByRole("checkbox")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(bar.getByRole("alert")).toHaveText(t.batchUnavailable);
  await expect(button(t.askFrom)).toHaveCount(0);
  await expect(button(t.tags)).toHaveCount(0);
  expect((await page.request.get(docs + "/" + last)).status()).toBe(404);
  await button(t.clearSelection).click();
  await expect(bar).toHaveCount(0);
  await expect(select(older)).toHaveCount(0);
  await expect(select(primary)).toBeEnabled();
});
