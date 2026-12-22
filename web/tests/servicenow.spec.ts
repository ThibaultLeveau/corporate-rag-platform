import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("ServiceNow catalogue, keyboard setup, impact and safe purge", async ({
  page,
}, info) => {
  test.setTimeout(45000);
  const t = info.project.name.startsWith("fr") ? fr : en;
  const mobile = info.project.name.endsWith("mobile");
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const label = (name: string) => page.getByLabel(name, { exact: true });
  async function capture(name: string) {
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => window.scrollTo(0, 0));
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    if (process.env.CAPTURE)
      await page.screenshot({
        fullPage: true,
        path: "public/guide/" + name + "-" + info.project.name + ".png",
        animations: "disabled",
      });
  }
  await page.goto("/");
  await label(t.email).fill(
    "camille@" + info.project.name + ".servicenow.atlas.example.com",
  );
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  if (mobile) await button(t.menu).click();
  await button(t.settings).click();
  await button(t.integrations).click();
  await expect(
    page.getByRole("heading", { name: "ServiceNow", exact: true }),
  ).toHaveCount(1);
  await capture("servicenow");
  await button(t.snInstall).press("Enter");
  await expect(label(t.snBoth)).toBeChecked();
  await label(t.snName).fill("Support IT");
  await label(t.snOrigin).fill("https://sandbox.service-now.com");
  await expect(page.getByText(t.snApproval)).toBeVisible();
  await capture("servicenow-setup");
  await label(t.snIndex).check();
  await label(t.snSearch).check();
  await button(t.next).press("Enter");
  await expect(page.getByText(t.snBrief, { exact: true })).toBeVisible();
  await expect(page.locator(".sn pre")).toContainText("x_crag_bridge.queue");
  await expect(page.locator(".sn pre")).not.toContainText(
    "x_crag_bridge.index",
  );
  await button(t.next).click();
  await expect(label(t.snInternal)).not.toBeChecked();
  await expect(label(t.snImported)).not.toBeChecked();
  await label(t.snInternal).check();
  await label("Atlas").check();
  await page
    .locator("summary")
    .filter({ hasText: t.snAdvanced })
    .last()
    .click();
  await expect(label(t.snAdvancedAnswers)).toHaveCount(0);
  await label(t.snAnswers).check();
  await expect(label(t.snAdvancedAnswers)).not.toBeChecked();
  await label(t.snAdvancedAnswers).press("Space");
  await expect(label(t.snAdvancedAnswers)).toBeChecked();
  await capture("servicenow-answers");
  await label(t.snAnswers).uncheck();
  await expect(label(t.snAdvancedAnswers)).toHaveCount(0);
  await label(t.snAnswers).check();
  await expect(label(t.snAdvancedAnswers)).not.toBeChecked();
  await label(t.snAnswers).uncheck();
  await button(t.save).click();
  await button(t.snSimulate).click();
  await expect(page.getByText(t.snEstimate + " · 0")).toBeVisible();
  await button(t.snEnableSearch).click();
  await expect(page.getByText(t.sn_test)).toBeVisible();
  await button(t.close).click();
  await expect(page.getByText("Support IT")).toBeVisible();
  await button(t.snManage).click();
  await page.locator("summary").filter({ hasText: t.snAdvanced }).click();
  await button(t.snPurge).click();
  await page.keyboard.press("Escape");
  await expect(button(t.snPurge)).toBeFocused();
  await button(t.snPurge).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: t.snPurge })
    .click();
  await expect(page.getByText(t.snNoConnections)).toBeVisible();
});
