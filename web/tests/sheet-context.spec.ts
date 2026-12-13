import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Find a price on the right sheet and open the cited row", async ({
  page,
  request,
}, info) => {
  test.setTimeout(80000);
  page.setDefaultTimeout(7500);
  const project = info.project.name;

  const french = project.startsWith("fr");
  const t = french ? fr : en;
  const domain = project + ".prices.atlas.example.com";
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
      .locator("html,dialog[open],.sheetRow,.cellEvidence,.passage")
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
  const book = readFileSync(process.env.FILES_DIR + "/prices.xlsx");
  const title = french ? "Catalogue Atlas" : "Atlas catalogue";
  const response = await page.request.post(org + "/documents", {
    headers: { "X-CSRF-Token": user.csrf },
    data: {
      format: "xlsx",
      content: book.toString("base64"),
      title,
      team_id: api,
    },
  });
  expect(response.status()).toBe(202);
  const doc = org + "/documents/" + (await response.json()).id;
  await expect
    .poll(async () => (await (await page.request.get(doc)).json()).published, {
      timeout: 16000,
    })
    .toBe(1);
  const question = french
    ? "Quel est le tarif Pro 2026 ?"
    : "What is the Pro price for 2026?";
  await label(t.question).fill(question);
  await label(t.question).press("Enter");
  await expect(page.locator(".answer")).toContainText("149 € HT");
  await expect(page.locator(".cite")).toHaveCount(1);
  await button(t.seeSource + " 1").press("Enter");
  await expect(dialog).toContainText("Tarifs 2026 · " + t.cell + " D12");
  await expect(dialog.getByRole("rowheader")).toHaveText("Pro");
  await expect(dialog.getByRole("cell")).toHaveText("149 € HT");
  await button(t.viewRow).focus();
  await capture("sheet-source");
  await button(t.viewRow).press("Enter");
  const row = dialog.locator(".sheetRow");
  await expect(row).toContainText("A12:E12");
  const target = row.locator("tr[aria-current]");
  await expect(target).toBeFocused();
  await expect(target).toBeInViewport({ ratio: 1 });
  await expect(target.getByRole("rowheader")).toHaveText("D12");
  await expect(target.getByRole("cell")).toHaveText([
    "Tarif / Price",
    "149 € HT",
  ]);
  await expect(row).toContainText("2026-01-01");
  await expect(row).not.toContainText(/MASKED|119 €|999 €|C12|F12/);
  await capture("sheet-row");
  await button(t.closeRow).press("Enter");
  await expect(row).toHaveCount(0);
  await button(t.viewRow).press("Enter");
  await expect(target).toBeFocused();
  const revocation = await request.put(org + "/members/" + user.id, {
    data: { role: "member", teams: [], active: true, grants: {} },
    headers: { "X-CSRF-Token": owner.csrf },
  });
  expect(revocation.ok()).toBeTruthy();
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.locator(".sheetRow")).toHaveCount(0);
  await expect(page.getByText("149 € HT", { exact: false })).toHaveCount(0);
});
