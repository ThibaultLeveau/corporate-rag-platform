import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Recover ODP and read the exact slide table in an ODP and a PPTX", async ({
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
      .locator("html,dialog[open],.sheetRow,.cellEvidence,.passage")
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
  await label(t.email).fill("camille@" + project + ".slides.atlas.example.com");
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await documents();
  await button("Atlas · ODP").click();
  if (!(await button(t.readSlides + " · v1").isVisible()))
    await button(t.versions).click();
  await expect(dialog).toContainText(t.presentation_review);
  await button(t.readSlides + " · v1").press("Enter");
  await expect(dialog).toContainText(t.readSlidesHint);
  const confirm = dialog.getByRole("button", {
    name: t.readSlides,
    exact: true,
  });
  await confirm.focus();
  await expect(confirm).toBeInViewport({ ratio: 1 });
  await save("slide-recovery");
  await confirm.press("Enter");
  await expect(dialog).toHaveCount(0);
  await expect(page.locator(".docRow .green")).toHaveCount(1, {
    timeout: 16000,
  });
  await button(t.import).press("Enter");
  await label(t.audience).selectOption({ label: t.team + " · Réseau" });
  await label(t.files).setInputFiles({
    name: "Atlas · PPTX.pptx",
    mimeType:
      "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    buffer: readFileSync(process.env.FILES_DIR + "/rates.pptx"),
  });
  await dialog.getByRole("checkbox", { name: t.previewOnly }).press("Space");
  await expect(
    dialog.getByRole("button", { name: t.import, exact: true }),
  ).toBeEnabled();
  await dialog
    .getByRole("button", { name: t.import, exact: true })
    .press("Enter");
  await expect(page.locator(".docRow .green")).toHaveCount(2, {
    timeout: 16000,
  });
  for (const name of ["Atlas · ODP", "Atlas · PPTX"]) {
    await label(t.pickFile + " · " + name).check();
    // Enter replaces the library, so the button disappears before keyup.
    await button(t.askFrom).focus();
    await expect(button(t.askFrom)).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
    await label(t.question).fill(
      t === fr
        ? "Quel est le tarif Pro France 2026 ?"
        : "What is the Pro France price for 2026?",
    );
    await label(t.question).press("Enter");
    await expect(page.locator(".answer")).toContainText("149 € HT");
    await expect(page.locator(".cite")).toHaveCount(1);
    await button(t.seeSource + " 1").press("Enter");
    await expect(dialog).toContainText(name);
    await expect(dialog).toContainText(
      t.slide + " 3 · " + t.slideBlock + " 3 · " + t.cell + " B2",
    );
    await expect(dialog.getByRole("link")).toHaveCount(0);
    await button(t.viewRow).press("Enter");
    const row = dialog.locator(".sheetRow");
    const target = row.locator("tr[aria-current]");
    await expect(target).toBeFocused();
    await expect(target).toBeInViewport({ ratio: 1 });
    await expect(target).toContainText("149 € HT");
    await expect(row).toContainText("A2:C2");
    await expect(row).toContainText("Pro France");
    await expect(row).toContainText("12 mois");
    await expect(dialog).not.toContainText(/MASKED|179 €|900 €|Belgique/);
    if (name.endsWith("PPTX")) await save("slide-table");
    await page.keyboard.press("Escape");
    await documents();
  }
});
