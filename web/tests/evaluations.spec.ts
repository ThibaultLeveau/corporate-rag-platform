import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { fr, en } from "../src/i18n";

test("Organization owner generates a private suite, reviews the score, compares and imports", async ({
  page,
}, info) => {
  test.setTimeout(95000);
  page.setDefaultTimeout(7500);
  const mobile = info.project.name.endsWith("mobile"),
    french = info.project.name.startsWith("fr");
  const t = french ? fr : en;
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const name = french ? "Incidents prioritaires" : "Priority incidents";
  async function capture(id: string) {
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + id + "-" + info.project.name + ".png",
        animations: "disabled",
      });
  }
  await page.goto("/");
  await label(t.email).fill(
    "camille@" + info.project.name + ".evaluations.atlas.example.com",
  );
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await expect(
    page.getByRole("heading", { name: t.assistant, exact: true }),
  ).toBeVisible();
  const member = await (await page.request.get("/api/v1/session")).json();
  expect(member.operator).toBe(false);
  expect(member.organizations).toContainEqual(
    expect.objectContaining({ id: member.selected, role: "owner" }),
  );
  const org = "/api/v1/organizations/" + member.selected;
  const headers = { "X-CSRF-Token": member.csrf };
  const url = org + "/evaluations";
  for (const title of ["Support", "Escalation"]) {
    const res = await page.request.post(org + "/documents", {
      headers,
      data: {
        title,
        format: "md",
        content: Buffer.from(title + " P1 response time 15 minutes.").toString(
          "base64",
        ),
      },
    });
    expect(res.status()).toBe(202);
    const path = org + "/documents/" + (await res.json()).id;
    await expect
      .poll(
        async () => (await (await page.request.get(path)).json()).published,
        { timeout: 15000 },
      )
      .toBe(1);
  }
  if (mobile) await button(t.menu).click();
  await expect(button(t.evaluations)).toBeVisible();
  if (mobile) await capture("evaluation-access");
  await button(t.evaluations).press("Enter");
  await expect(page.getByText(t.evEmpty)).toBeVisible();
  if (!mobile) await capture("evaluation-access");
  await expect(
    page.getByRole("link", { name: t.api, exact: true }),
  ).toHaveAttribute(
    "href",
    "/docs/api?lang=" + (french ? "fr" : "en") + "#guide-evaluations",
  );
  await button(t.evCreate).press("Enter");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button(t.evCreate).click();
  const modal = page.getByRole("dialog");
  await modal.getByLabel(t.title, { exact: true }).fill(name);
  await label(t.evTotal).fill("200");
  const counts = [t.evDirect, t.evMulti, t.evReason, t.evAbsent];
  const counter = modal.locator("output");
  await expect(modal.getByRole("spinbutton")).toHaveCount(5);
  for (const name of counts) await expect(label(name)).toHaveValue("50");
  await expect(counter).toHaveText("200 / 200");
  await expect(label(t.evReason)).toHaveAccessibleDescription(t.evDeduce);
  await page.keyboard.press("Tab");
  await expect(modal.getByRole("combobox", { name: t.evLang })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(label(t.evDirect)).toBeFocused();
  await label(t.evDirect).fill("60");
  await expect(counter).toHaveText("210 / 200");
  await expect(button(t.evGenerate)).toBeDisabled();
  await label(t.evMulti).fill("40");
  await expect(counter).toHaveText("200 / 200");
  await expect(button(t.evGenerate)).toBeEnabled();
  await label(t.evReason).fill("");
  await expect(button(t.evGenerate)).toBeDisabled();
  await label(t.evTotal).fill("1");
  await label(t.evTotal).fill("200");
  await expect(counter).toHaveText("200 / 200");
  await capture("evaluation-create");
  await label(t.evTotal).fill("4");
  await button(t.evGenerate).click();
  await expect(button(t.evDownload)).toBeVisible({ timeout: 18000 });
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    button(t.evDownload).click(),
  ]);
  const json = await readFile(await download.path());
  expect(JSON.parse(json.toString()).summary).toEqual({
    total: 4,
    direct: 1,
    multi: 1,
    reasoning: 1,
    abstention: 1,
  });
  for (const name of counts)
    await expect(page.locator(".evMix")).toContainText(name);

  await button(t.evReading).click();
  await expect(page.locator(".evCase")).toHaveCount(4);
  const filter = page.getByRole("combobox", { name: t.evType, exact: true });
  await expect(filter.locator("option")).toHaveCount(5);
  for (const name of counts) {
    await filter.selectOption({ label: name });
    await expect(page.locator(".evCase")).toHaveCount(1);
    await expect(page.locator(".evCase small").first()).toContainText(name);
  }
  await button(t.evSet).click();
  for (const count of [1, 2]) {
    await label(t.evLabel).fill((french ? "Version " : "Release ") + count);
    await page
      .getByRole("combobox", { name: t.evMode, exact: true })
      .selectOption("fast");
    await button(t.evReplay).click();
    await expect(button(t.evDetails)).toHaveCount(count, { timeout: 25000 });
    if (count === 1) {
      await button(t.evDetails).click();
      await expect(page.locator(".evCase")).toHaveCount(4);
      await expect(page.locator(".evBreakdown > div")).toHaveCount(4);
      for (const name of counts)
        await expect(page.locator(".evBreakdown")).toContainText(name);
      const metrics = page.getByRole("region", { name: t.evMetrics });
      const values = metrics.locator("dd");
      await expect(values).toHaveCount(5);
      await expect(values.nth(1)).toContainText("4 / 4");
      await expect(values.nth(2)).toContainText("3 / 3");
      await expect(values.nth(3)).toContainText("4 / 4");
      await filter.selectOption({ label: t.evAbsent });
      await expect(metrics.getByText(t.evNotMeasured)).toHaveCount(4);
      await filter.selectOption({ label: t.evMulti });
      await expect(values.nth(1)).toContainText("2 / 2");
      const start = mobile
        ? filter
        : page.getByRole("heading", { name: t.evBreakdown, exact: true });
      await start.evaluate((el) => {
        el.scrollIntoView({ block: "start" });
        window.scrollBy(0, -42);
      });
      await capture("evaluation-metrics");
      await filter.selectOption({ label: t.evAll });
      await expect(values.nth(1)).toContainText("4 / 4");
      await page
        .getByRole("button", {
          name: t.evReview + " · " + t.evWrong,
          exact: true,
        })
        .first()
        .click();
      await expect(button(t.evReset)).toBeVisible();
      await button(t.evSet).click();
    }
  }
  await expect(page.locator(".evScores")).toContainText("+25");
  await page.locator(".evScores").evaluate((el, narrow) => {
    el.scrollIntoView({ block: "center" });
    window.scrollBy(0, narrow ? 46 : -45);
  }, mobile);
  await capture("evaluation-score");
  await page.locator('input[type="file"]').setInputFiles({
    name: "suite.json",
    mimeType: "application/json",
    buffer: json,
  });
  await expect(
    page
      .getByRole("combobox", { name: t.evSet, exact: true })
      .locator("option"),
  ).toHaveCount(2);
  await expect(page.getByText(t.evNoRuns)).toBeVisible();
  expect(await (await page.request.get(org + "/conversations")).json()).toEqual(
    [],
  );
  expect((await page.request.get(url)).status()).toBe(200);
  await page.getByRole("link", { name: t.api, exact: true }).press("Enter");
  const guide = page.locator("article#guide-evaluations");
  await expect(guide.locator("h1")).toHaveText(t.evaluations);
  await guide.locator('a[href="#generate_evaluation"]').click();
  const operation = page.locator("article#generate_evaluation");
  await expect(operation.locator(".pill").first()).toHaveText(
    t.ownerOrOperator,
  );
  await expect(operation.locator("pre").first()).toContainText("/evaluations");
});
