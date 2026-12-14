import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Distinguish matching section headings, inspect notes and return to the citation", async ({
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
      .locator("html,dialog[open],.sectionEvidence,.passage")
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
    "camille@" + project + ".sections.atlas.example.com",
  );
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await documents();
  for (const [index, fmt] of [
    "docx",
    "odt",
    "rtf",
    "doc",
    "pages",
    "tex",
    "latex",
    "txt",
    "md",
  ].entries()) {
    const latex = fmt === "tex" || fmt === "latex";
    const name = "Support · " + fmt.toUpperCase();
    await button(t.import).press("Enter");
    await label(t.audience).selectOption({ label: t.team + " · Réseau" });
    await label(t.files).setInputFiles({
      name: name + "." + fmt,
      mimeType:
        fmt === "md"
          ? "text/markdown"
          : fmt === "txt"
            ? "text/plain"
            : latex
              ? "application/x-latex"
              : fmt === "docx"
                ? "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                : fmt === "pages"
                  ? "application/vnd.apple.pages"
                  : fmt === "doc"
                    ? "application/msword"
                    : fmt === "rtf"
                      ? "application/rtf"
                      : "application/vnd.oasis.opendocument.text",
      buffer: readFileSync(
        process.env.FILES_DIR + "/support." + (latex ? "tex" : fmt),
      ),
    });
    const protect = dialog.getByRole("checkbox", { name: t.previewOnly });
    await protect.press("Space");
    await expect(protect).toBeChecked();
    const publish = dialog.getByRole("button", { name: t.import, exact: true });
    await expect(publish).toBeEnabled();
    await publish.focus();
    await expect(publish).toBeFocused();
    await publish.press("Enter");
    await expect(page.locator(".docRow .green")).toHaveCount(index + 1, {
      timeout: 16000,
    });
    await label(t.pickFile + " · " + name).check();
    await button(t.askFrom).press("Enter");
    await label(t.question).fill(
      t === fr
        ? "Quel délai pour le support P1 France ?"
        : "France P1 support delay?",
    );
    await label(t.question).press("Enter");
    await expect(page.locator(".answer")).toContainText("15 minutes");
    await expect(page.locator(".answer")).not.toContainText("45 minutes");
    await expect(page.locator(".cite")).toHaveCount(1);
    const source = button(t.seeSource + " 1");
    await source.press("Enter");
    await expect(dialog).toContainText(name);
    await expect(dialog).toContainText("Atlas France › Escalade");
    await expect(dialog).toContainText(
      t.sourceParagraph + " · " + t.slideBlock + " 6",
    );
    await expect(dialog.getByRole("link")).toHaveCount(0);
    await button(t.viewSection).press("Enter");
    const focus = dialog.locator(".sectionEvidence mark");
    await expect(focus).toBeFocused();
    await expect(focus).toBeInViewport({ ratio: 1 });
    await expect(focus).toHaveText("Support P1 sous 15 minutes.");
    await expect(dialog).toContainText("INC-0427");
    if (fmt === "txt" || fmt === "md") {
      await expect(dialog.locator(".sourceRange")).toHaveText(t.line + " 11");
      await expect(
        dialog.locator(".sectionEvidence [aria-current]"),
      ).toContainText(t.line + " 11");
      await expect(dialog.locator(".sectionEvidence")).toContainText(
        t.line + " 13",
      );
      await expect(dialog).not.toContainText(/VDD_IO|Systèmes/);
    } else await expect(dialog).toContainText(t.sourceFootnote);
    if (latex) {
      const range = dialog.locator(".sourceRange");
      await expect(range).toHaveText(t.lines + " 13–14");
      expect(
        await range.evaluate((element) => {
          const r = document.createRange();
          r.selectNodeContents(element);
          return r.getClientRects().length;
        }),
      ).toBe(1);
      await expect(dialog.locator(".passage strong")).toContainText(
        t.lines + " 13–14",
      );
      await expect(
        dialog.locator(".sectionEvidence [aria-current]"),
      ).toContainText(t.lines + " 13–14");
      await expect(dialog.locator(".sectionEvidence")).toContainText(
        t.line + " 17",
      );
      await expect(dialog).not.toContainText("Calcul");
    }
    if (fmt === "pages" || latex || fmt === "txt" || fmt === "md")
      await expect(dialog).toContainText("Conservation 90 jours");
    else await expect(dialog).toContainText(t.sourceEndnote);
    await expect(dialog).not.toContainText(/MASKED|45 minutes|Belgique/);
    if (fmt === "docx") await save("word-section");
    if (fmt === "odt") await save("writer-notes");
    if (fmt === "rtf") await save("rtf-section");
    if (fmt === "doc") await save("doc-section");
    if (fmt === "pages") await save("pages-section");
    if (fmt === "tex") await save("latex-section");
    if (fmt === "txt") await save("txt-section");
    if (fmt === "md") {
      await expect(
        dialog.locator(".sectionEvidence [data-role='quote']"),
      ).toContainText(t.sourceQuote);
      await expect(
        dialog.locator(".sectionEvidence [data-role='list']"),
      ).toHaveCount(2);
      await expect(dialog).not.toContainText(/example.invalid|12 heures/);
      await save("markdown-section");
    }
    await page.keyboard.press("Tab");
    await expect(button(t.closeSection)).toBeFocused();
    await button(t.closeSection).press("Enter");
    await expect(button(t.viewSection)).toBeFocused();
    await expect(dialog.locator("blockquote")).toHaveText(
      "Support P1 sous 15 minutes.",
    );
    await page.keyboard.press("Escape");
    await expect(source).toBeFocused();
    await documents();
  }
});
