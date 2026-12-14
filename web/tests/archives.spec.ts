import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { en, fr } from "../src/i18n";

for (const seven of [false, true]) {
  const file = seven ? "support.7z" : "Atlas.tar.gz";
  test(
    "Review separate outcomes and cite the published text from " + file,
    async ({ page }, info) => {
      test.setTimeout(65000);
      const project = info.project.name;
      const mobile = project.endsWith("mobile");
      const t = project.startsWith("fr") ? fr : en;
      const label = (name: string) => page.getByLabel(name, { exact: true });
      const button = (name: string) =>
        page.getByRole("button", { name, exact: true });
      const nav = async (name: string) => {
        if (mobile) await button(t.menu).click();
        await button(name).click();
      };
      await page.goto("/");
      await label(t.email).fill(
        "camille@" +
          project +
          (seven ? ".sevenzip" : ".archives") +
          ".atlas.example.com",
      );
      await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
      await button(t.connect).click();
      await expect(
        page.getByRole("heading", { name: t.assistant, exact: true }),
      ).toBeVisible();
      await nav(t.documents);
      await button(t.importCenter).press("Enter");
      await button(t.batchNew).click();
      if (seven) {
        const picker = label(t.pickArchive);
        await expect(picker).toHaveAttribute("accept", /\.7z/);
        await picker.setInputFiles({
          name: file,
          mimeType: "application/x-7z-compressed",
          buffer: readFileSync(process.env.FILES_DIR + "/" + file),
        });
      } else {
        const zone = page.getByRole("group", { name: t.fileZone, exact: true });
        await zone.evaluate(
          (node, data) => {
            const dataTransfer = new DataTransfer();
            dataTransfer.items.add(
              new File(
                [Uint8Array.from(atob(data), (c) => c.charCodeAt(0))],
                "Atlas.tar.gz",
                { type: "application/gzip" },
              ),
            );
            node.dispatchEvent(
              new DragEvent("drop", {
                bubbles: true,
                cancelable: true,
                dataTransfer,
              }),
            );
          },
          readFileSync(process.env.FILES_DIR + "/Atlas.tar.gz", "base64"),
        );
      }
      await expect(page.locator(".batchSelection")).toContainText(file);
      await label(t.audience).selectOption({ label: t.common });
      await page.getByRole("checkbox", { name: t.batchPreviewOnly }).check();
      await button(t.prepareBatch).press("Enter");
      await button(t.transferArchive).press("Enter");
      await expect(page.locator(".entryStatus.rejected")).toHaveCount(1);
      await expect(page.locator(".entryStatus.skipped")).toHaveCount(1);
      await expect(page.locator(".entryStatus.staged")).toHaveCount(
        seven ? 2 : 1,
      );
      await expect(page.locator(".batchRows")).toContainText(
        "Équipe/Échéances.txt",
      );
      await expect(page.locator(".batchRows")).toContainText("Équipe/Note.pdf");
      if (seven) {
        const other = label(t.batchAction + " · Copies/Échéances.txt");
        await expect(other).toHaveValue("publish");
        await other.selectOption("skip");
        await expect(
          label(t.batchAction + " · Équipe/Échéances.txt"),
        ).toHaveValue("publish");
      }
      const preview = button(t.previewBatch + (seven ? " (2)" : " (1)"));
      await preview.focus();
      await expect(preview).toBeFocused();
      await page.evaluate(() => document.fonts.ready);
      for (const node of await page
        .locator("html,.batchRows,.batchSummary,.importEntry")
        .all())
        expect(
          await node.evaluate((el) => el.clientWidth >= el.scrollWidth),
        ).toBe(true);
      if (!seven && process.env.CAPTURE)
        await page.screenshot({
          path: "public/guide/archive-paths-" + project + ".png",
          animations: "disabled",
        });
      await preview.press("Enter");
      if (seven) {
        const plan = page.getByRole("dialog", { name: t.planTitle });
        await expect(plan).toContainText("Copies/Échéances.txt");
        await expect(plan).toContainText("Équipe/Échéances.txt");
        await button(t.sendBatch).focus();
        await expect(button(t.sendBatch)).toBeInViewport({ ratio: 1 });
        expect(
          await plan.evaluate((el) => el.clientWidth >= el.scrollWidth),
        ).toBe(true);
        if (process.env.CAPTURE)
          await page.screenshot({
            path: "public/guide/archive-seven-" + project + ".png",
            animations: "disabled",
          });
      }
      await button(t.sendBatch).press("Enter");
      await expect(page.locator(".entryStatus.ready")).toHaveCount(1, {
        timeout: 16000,
      });
      await nav(t.assistant);
      await label(t.question).fill(
        t === fr
          ? "INC-7621. Quel délai pour le P1 ?"
          : "INC-7621. P1 response delay?",
      );
      await label(t.question).press("Enter");
      await expect(page.locator(".answer")).toContainText("17 minutes");
      await expect(page.locator(".cite")).toHaveCount(1);
      const source = button(t.seeSource + " 1");
      await source.press("Enter");
      const modal = page.getByRole("dialog").last();
      await expect(modal).toContainText("Échéances");
      await expect(modal.locator("blockquote")).toContainText("INC-7621");
      await expect(modal.getByRole("link")).toHaveCount(0);
      await page.keyboard.press("Escape");
      await expect(source).toBeFocused();
    },
  );
}
