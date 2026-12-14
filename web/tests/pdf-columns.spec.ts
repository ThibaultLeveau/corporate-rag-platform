import { readFileSync } from "node:fs";
import { test, expect, type Page, type TestInfo } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Read the correct column and physical page of a labeled PDF/A by keyboard", async ({
  page,
}, info) => {
  await readPdf(page, info, "columns");
});

test("Inspect the cited PDF price on the correct page and table by keyboard", async ({
  page,
}, info) => {
  await readPdf(page, info, "tables");
});

test("Inspect the printed label and the saved value of a visible PDF field", async ({
  page,
}, info) => {
  await readPdf(page, info, "fields");
});

test("Review the original OCR value before asking for the matching row", async ({
  page,
}, info) => {
  await readPdf(page, info, "scan-tables");
});

async function readPdf(
  page: Page,
  info: TestInfo,
  sample: "columns" | "tables" | "fields" | "scan-tables",
) {
  const scan = sample === "scan-tables";
  const tables = sample === "tables" || scan;
  const fields = sample === "fields";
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
    "camille@" +
      project +
      (scan
        ? ".pdfscans"
        : fields
          ? ".pdffields"
          : tables
            ? ".pdftables"
            : ".columns") +
      ".atlas.example.com",
  );
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await documents();
  const name = scan
    ? "Atlas · Scan"
    : fields
      ? "Support Atlas"
      : tables
        ? "Atlas Pro"
        : "Permanence Atlas";
  if (scan) {
    const session = await (await page.request.get("/api/v1/session")).json();
    expect(
      (
        await page.request.put(
          "/api/v1/organizations/" + session.selected + "/capture",
          {
            data: { validation: "scans", languages: "fr+en" },
            headers: { "X-CSRF-Token": session.csrf },
          },
        )
      ).ok(),
    ).toBe(true);
  }
  const original = readFileSync(process.env.FILES_DIR + "/" + sample + ".pdf");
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
  if (scan) {
    await button(t.reviewOpen + " · " + name).press("Enter", {
      timeout: 24000,
    });
    const jump = label(t.reviewJump);
    await expect(jump.locator("option")).toHaveCount(50);
    await jump.selectOption("44");
    await expect(label(t.reviewText)).toHaveValue("149 € HT");
    await expect(dialog).toContainText(
      [
        t.page + " 2",
        t.pageLabel + " T-04",
        t.pdfTable + " 2",
        t.cell + " B2",
      ].join(" · "),
    );
    if (project.endsWith("mobile"))
      await button(t.reviewOriginal).press("Enter");
    const zone = dialog.getByRole("img", { name: t.reviewVisual });
    await expect(zone).toBeVisible();
    await zone.evaluate((image: HTMLImageElement) => image.decode());
    await save("pdf-scan-review");
    await button(t.reviewApprove).press("Enter");
    await expect(dialog).toContainText(t.reviewQuestion);
    await button(t.reviewApprove).press("Enter");
  }
  await expect(page.locator(".docRow .green")).toHaveCount(1, {
    timeout: 16000,
  });
  await label(t.pickFile + " · " + name).check();
  await button(t.askFrom).focus();
  await expect(button(t.askFrom)).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
  await label(t.question).fill(
    tables
      ? t === fr
        ? "Quel est le tarif Pro France 2026 ?"
        : "What is the Pro France price for 2026?"
      : t === fr
        ? "Quel délai pour le support P1 France ?"
        : "France P1 support delay?",
  );
  await expect(button(t.send)).toBeEnabled();
  await label(t.question).press("Enter");
  const answer = page.locator(".answer");
  await expect(answer).toContainText(tables ? "149 € HT" : "15 minutes");
  await expect(answer).not.toContainText(
    tables ? /(?:159|179|119) €/ : "45 minutes",
  );
  await expect(page.locator(".cite")).toHaveCount(1);
  const source = button(t.seeSource + " 1");
  await source.press("Enter");
  await expect(dialog).toContainText(name);
  await expect(dialog.locator(".passage strong")).toHaveText(
    tables
      ? [
          t.page + " 2",
          t.pageLabel + " T-04",
          t.pdfTable + " 2",
          t.cell + " B2",
        ].join(" · ")
      : fields
        ? t.page + " 2 · " + t.pageLabel + " S-02 · " + t.pdfField
        : t.page + " 2 · " + t.pageLabel + " A-12 · " + t.sourceColumn + " 2",
  );
  if (tables) {
    const evidence = dialog.getByRole("table", { name: t.cell + " B2" });
    await expect(evidence.getByRole("cell")).toHaveText("149 € HT");
    await expect(evidence.getByRole("rowheader")).toHaveText("Pro France");
    await expect(evidence.getByRole("columnheader").last()).toHaveText(
      "Tarif / Price 2026",
    );
  } else if (fields) {
    const evidence = dialog.getByRole("table", { name: t.pdfField });
    await expect(evidence.getByRole("cell")).toHaveText("15 minutes");
    await expect(evidence.getByRole("rowheader")).toHaveText(
      "Délai P1 France / P1 delay",
    );
    await expect(dialog).not.toContainText(/EXCLUDED|internal_/);
  } else
    await expect(dialog.locator("blockquote")).toHaveText(
      "France Support P1 sous 15 minutes. Référence INC-0427",
    );
  await expect(dialog).not.toContainText(
    tables ? /(?:159|179|119) €/ : "45 minutes",
  );
  const region = dialog.getByRole("img", { name: t.reviewVisual });
  await expect(region).toBeVisible();
  await region.evaluate((image: HTMLImageElement) => image.decode());
  expect(
    await region.evaluate((image: HTMLImageElement) => image.naturalWidth),
  ).toBeLessThan(fields ? 1601 : 750);
  await expect(button(t.reviewExpand)).toBeInViewport({ ratio: 1 });
  await save(
    scan
      ? "pdf-scan-price"
      : fields
        ? "pdf-field"
        : tables
          ? "pdf-table"
          : "pdf-columns",
  );
  if (tables) {
    await button(t.viewRow).press("Enter");
    const table = dialog.locator(".sheetRow");
    const target = table.locator("tr[aria-current]");
    await expect(target).toBeFocused();
    await expect(target).toBeInViewport({ ratio: 1 });
    await expect(table.locator("caption")).toContainText("A2:C2");
    await expect(target.locator("th,td")).toHaveText([
      "B2",
      "Tarif / Price 2026",
      "149 € HT",
    ]);
    await expect(table).toContainText("Pro France");
    await expect(table).toContainText("12 mois");
    await expect(dialog).not.toContainText(/(?:159|179|119) €/);
    if (!scan) await save("pdf-row");
    await button(t.closeRow).press("Enter");
  }
  await button(t.reviewExpand).press("Enter");
  await expect(button(t.reviewReduce)).toHaveAttribute("aria-pressed", "true");
  const link = await dialog.getByRole("link").getAttribute("href");
  expect(link).toContain("?original=true");
  expect(
    (await (await page.request.get(link ?? "")).body()).equals(original),
  ).toBe(true);
  await page.keyboard.press("Escape");
  await expect(source).toBeFocused();
}
