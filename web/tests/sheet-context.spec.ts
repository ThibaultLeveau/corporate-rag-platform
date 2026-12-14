import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

for (const format of ["xlsx", "xlsb", "numbers"]) {
  test(
    "Find a price on the right sheet and open the cited row · " + format,
    async ({ page, request }, info) => {
      test.setTimeout(80000);
      page.setDefaultTimeout(7500);
      const project = info.project.name;

      const french = project.startsWith("fr");
      const t = french ? fr : en;
      const apple = format === "numbers";
      const binary = format === "xlsb";
      const domain =
        project +
        (apple ? ".appleprices." : binary ? ".binaryprices." : ".prices.") +
        "atlas.example.com";
      const label = (name: string) => page.getByLabel(name, { exact: true });
      const button = (name: string) =>
        page.getByRole("button", { name, exact: true });
      const dialog = page.getByRole("dialog").last();
      const owner = await (
        await request.post("/api/v1/session", {
          data: {
            email: "camille@" + domain,
            password: process.env.TEST_PASSWORD,
          },
        })
      ).json();
      const org = "/api/v1/organizations/" + owner.selected;
      async function nav(name: string) {
        if (project.endsWith("mobile")) await button(t.menu).click();
        await button(name).click();
      }
      async function capture(name: string) {
        await page.evaluate(() => document.fonts.ready);
        for (const node of await page
          .locator("html,dialog[open],.sheetRow,.cellEvidence,.passage")
          .all())
          expect(
            await node.evaluate((el) => el.clientWidth >= el.scrollWidth),
          ).toBe(true);
        if (
          process.env.CAPTURE &&
          (format === "xlsx" || name === "sheet-row")
        ) {
          if (apple || binary) name = format + "-row";
          await page.screenshot({
            path: "public/guide/" + name + "-" + project + ".png",
            animations: "disabled",
          });
        }
      }
      await page.goto("/");
      await label(t.email).fill("lea@" + domain);
      await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
      await button(t.connect).click();
      await expect(
        page.getByRole("heading", { name: t.assistant, exact: true }),
      ).toBeVisible();
      const user = await (await page.request.get("/api/v1/session")).json();
      const book = readFileSync(process.env.FILES_DIR + "/prices." + format);
      const title = apple
        ? french
          ? "Tarifs Atlas · Numbers"
          : "Atlas rates · Numbers"
        : binary
          ? french
            ? "Tarifs Atlas · XLSB"
            : "Atlas rates · XLSB"
          : french
            ? "Catalogue Atlas"
            : "Atlas catalogue";
      await nav(t.documents);
      // A file can be selected before the server returns the ingest limits.
      let resume: (() => void) | undefined;
      const limits = new Promise<void>((resolve) => {
        resume = resolve;
      });
      await page.route(
        "**/ingestion/capabilities",
        async (route) => {
          await limits;
          await route.continue();
        },
        { times: 1 },
      );
      await button(t.import).press("Enter");
      await label(t.audience).selectOption({ label: t.team + " · API" });
      await label(t.files).setInputFiles({
        name: title + "." + format,
        mimeType: apple
          ? "application/vnd.apple.numbers"
          : binary
            ? "application/vnd.ms-excel.sheet.binary.macroEnabled.12"
            : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        buffer: book,
      });
      const control = dialog.getByRole("checkbox", { name: t.previewOnly });
      await expect(dialog).toContainText(t.attachmentWarning);
      await control.press("Space");
      await expect(control).toBeChecked();
      await expect(dialog).toContainText(t.previewKeep);
      const submit = dialog.getByRole("button", {
        name: t.import,
        exact: true,
      });
      await expect(submit).toBeDisabled();
      resume?.();
      await expect(submit).toBeEnabled();
      await expect(submit).toBeInViewport({ ratio: 1 });
      await capture("preview-policy");
      const receipt = page.waitForResponse(
        (r) =>
          r.request().method() === "POST" &&
          r.url().endsWith(org + "/documents"),
      );
      await submit.focus();
      await expect(submit).toBeFocused();
      await page.keyboard.press("Enter");
      const response = await receipt;
      expect(response.status()).toBe(202);
      expect((await response.json()).latest.preview_only).toBe(true);
      await expect(dialog).toHaveCount(0);
      const doc = org + "/documents/" + (await response.json()).id;
      await expect
        .poll(
          async () => (await (await page.request.get(doc)).json()).published,
          {
            timeout: 16000,
          },
        )
        .toBe(1);
      for (const suffix of ["", "?original=true", "?original=false"]) {
        expect(
          (await page.request.get(doc + "/versions/1/file" + suffix)).status(),
        ).toBe(404);
      }
      if (!apple) {
        await button(title).press("Enter");
        await button(t.catalogueProcessing).press("Enter");
        const warnings = dialog.locator(".cellIssues");
        await warnings.locator("summary").press("Enter");
        await expect(warnings).toContainText("Tarifs 2026 · F12");
        await expect(
          warnings.getByText(binary ? t.diagCellError : t.diagNoValue),
        ).toHaveCount(2);
        await expect(warnings).not.toContainText(/MASKED|2027|100\+200/);
        await expect(warnings).toBeInViewport({ ratio: 1 });
        await capture("sheet-issues");
        await page.keyboard.press("Escape");
        await expect(dialog).toHaveCount(0);
      }
      await nav(t.assistant);
      const question = apple
        ? french
          ? "Quel est le tarif Pro France 2026 ?"
          : "What is the France Pro price for 2026?"
        : french
          ? "Quel est le tarif Pro 2026 ?"
          : "What is the Pro price for 2026?";
      const price = apple ? "149 €" : "149 € HT";
      await label(t.question).fill(question);
      await label(t.question).press("Enter");
      await expect(page.locator(".answer")).toContainText(price);
      await expect(page.locator(".cite")).toHaveCount(1);
      await button(t.seeSource + " 1").press("Enter");
      await expect(dialog).toContainText(
        "Tarifs 2026 · " + (apple ? "France · " : "") + t.cell + " D12",
      );
      await expect(dialog.getByRole("rowheader")).toHaveText("Pro");
      await expect(dialog.getByRole("cell")).toHaveText(price);
      await expect(dialog).toContainText(t.previewOnly);
      await expect(dialog.getByRole("link")).toHaveCount(0);
      await button(t.viewRow).focus();
      await capture("sheet-source");
      await button(t.viewRow).press("Enter");
      const row = dialog.locator(".sheetRow");
      await expect(row).toContainText(apple ? "A12:F12" : "A12:E12");
      const target = row.locator("tr[aria-current]");
      await expect(target).toBeFocused();
      await expect(target).toBeInViewport({ ratio: 1 });
      await expect(target.getByRole("rowheader")).toHaveText("D12");
      await expect(target.getByRole("cell")).toHaveText([
        "Tarif / Price",
        price,
      ]);
      await expect(row).toContainText("2026-01-01");
      await expect(row).not.toContainText(
        /MASKED|119 €|999 €|C12|Belgique|179 €|955 €/,
      );
      if (apple) await expect(row).toContainText("15 %");
      else await expect(row).not.toContainText("F12");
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
      await expect(page.getByText(price, { exact: false })).toHaveCount(0);
    },
  );
}
