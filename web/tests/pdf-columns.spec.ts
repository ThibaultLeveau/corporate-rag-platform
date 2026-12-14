import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Read the correct column and physical page of a labeled PDF/A by keyboard", async ({
  page,
}, info) => {
  test.setTimeout(80000);
  const project = info.project.name;
  const t = project.startsWith("fr") ? fr : en;
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const dialog = page.getByRole("dialog").last();
  async function documents() {
    if (project.endsWith("mobile")) await button(t.menu).click();
    await button(t.documents).click();
  }
  async function save(stem: string) {
    await page.evaluate(() => document.fonts.ready);
    for (const node of await page
      .locator("html,dialog[open],.regionViewport,.passage")
      .all())
      expect(
        await node.evaluate((el) => el.clientWidth >= el.scrollWidth),
      ).toBe(true);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + stem + "-" + project + ".png",
        animations: "disabled",
      });
  }
  await page.goto("/");
  await label(t.email).fill(
    "camille@" + project + ".columns.atlas.example.com",
  );
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await documents();
  const name = "Permanence Atlas";
  const original = readFileSync(process.env.FILES_DIR + "/columns.pdf");
  await button(t.import).press("Enter");
  await label(t.audience).selectOption({ label: t.team + " · Réseau" });
  await label(t.files).setInputFiles({
    name: name + ".pdf",
    mimeType: "application/pdf",
    buffer: original,
  });
  const publish = dialog.getByRole("button", { name: t.import, exact: true });
  await expect(publish).toBeEnabled();
  await publish.focus();
  await expect(publish).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator(".docRow .green")).toHaveCount(1, {
    timeout: 16000,
  });
  await label(t.pickFile + " · " + name).check();
  await button(t.askFrom).focus();
  await expect(button(t.askFrom)).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
  await label(t.question).fill(
    t === fr
      ? "Quel délai pour le support P1 France ?"
      : "France P1 support delay?",
  );
  await expect(button(t.send)).toBeEnabled();
  await label(t.question).press("Enter");
  const answer = page.locator(".answer");
  await expect(answer).toContainText("15 minutes");
  await expect(answer).not.toContainText("45 minutes");
  await expect(page.locator(".cite")).toHaveCount(1);
  const source = button(t.seeSource + " 1");
  await source.press("Enter");
  await expect(dialog).toContainText(name);
  await expect(dialog.locator(".passage strong")).toHaveText(
    t.page + " 2 · " + t.pageLabel + " A-12 · " + t.sourceColumn + " 2",
  );
  await expect(dialog.locator("blockquote")).toHaveText(
    "France Support P1 sous 15 minutes. Référence INC-0427",
  );
  await expect(dialog).not.toContainText("45 minutes");
  const region = dialog.getByRole("img", { name: t.reviewVisual });
  await expect(region).toBeVisible();
  await region.evaluate((image: HTMLImageElement) => image.decode());
  expect(
    await region.evaluate((image: HTMLImageElement) => image.naturalWidth),
  ).toBeLessThan(750);
  await expect(button(t.reviewExpand)).toBeInViewport({ ratio: 1 });
  await save("pdf-columns");
  await button(t.reviewExpand).press("Enter");
  await expect(button(t.reviewReduce)).toHaveAttribute("aria-pressed", "true");
  const link = await dialog.getByRole("link").getAttribute("href");
  expect(link).toContain("?original=true");
  expect(
    (await (await page.request.get(link ?? "")).body()).equals(original),
  ).toBe(true);
  await page.keyboard.press("Escape");
  await expect(source).toBeFocused();
});
