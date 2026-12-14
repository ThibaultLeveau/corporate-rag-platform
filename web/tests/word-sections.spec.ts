import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

const formats = {
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  odt: "application/vnd.oasis.opendocument.text",
  rtf: "application/rtf",
  doc: "application/msword",
  pages: "application/vnd.apple.pages",
  tex: "application/x-latex",
  latex: "application/x-latex",
  txt: "text/plain",
  md: "text/markdown",
};
const pages = {
  html: "text/html",
  htm: "text/html",
  xhtml: "application/xhtml+xml",
  epub: "application/epub+zip",
};
for (const [account, title, types] of [
  [
    "sections",
    "Distinguish matching section headings, inspect notes and return to the citation",
    formats,
  ],
  [
    "web",
    "Inspect visible web content and stay in the cited EPUB chapter",
    pages,
  ],
  [
    "handbooks",
    "Verify the instructions and physical lines in AsciiDoc and reStructuredText",
    { adoc: "text/asciidoc", asciidoc: "text/asciidoc", rst: "text/x-rst" },
  ],
] as const)
  test(title, async ({ page }, info) => {
    test.setTimeout(80000);
    const handbook = account === "handbooks";
    const structured = account === "web" || handbook;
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
      "camille@" + project + "." + account + ".atlas.example.com",
    );
    await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
    await button(t.connect).click();
    await documents();
    for (const [index, [fmt, mimeType]] of Object.entries(types).entries()) {
      const latex = fmt === "tex" || fmt === "latex";
      const name = "Support · " + fmt.toUpperCase();
      await button(t.import).press("Enter");
      await label(t.audience).selectOption({ label: t.team + " · Réseau" });
      await label(t.files).setInputFiles({
        name: name + "." + fmt,
        mimeType,
        buffer: readFileSync(
          process.env.FILES_DIR + "/support." + (latex ? "tex" : fmt),
        ),
      });
      const protect = dialog.getByRole("checkbox", { name: t.previewOnly });
      await protect.press("Space");
      await expect(protect).toBeChecked();
      const publish = dialog.getByRole("button", {
        name: t.import,
        exact: true,
      });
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
      if (structured || fmt === "txt" || fmt === "md") {
        const line = fmt === "rst" ? 15 : handbook ? 14 : 11;
        await expect(dialog.locator(".sourceRange")).toHaveText(
          t.line + " " + line,
        );
        await expect(
          dialog.locator(".sectionEvidence [aria-current]"),
        ).toContainText(t.line + " " + line);
        await expect(dialog.locator(".sectionEvidence")).toContainText(
          t.line + " " + (line + 2),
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
      if (
        structured ||
        fmt === "pages" ||
        latex ||
        fmt === "txt" ||
        fmt === "md"
      )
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
      if (structured || fmt === "md") {
        await expect(
          dialog.locator(".sectionEvidence [data-role='quote']"),
        ).toContainText(t.sourceQuote);
        await expect(
          dialog.locator(".sectionEvidence [data-role='list']"),
        ).toHaveCount(2);
        await expect(dialog).not.toContainText(/example.invalid|12 heures/);
        if (fmt === "epub") {
          await expect(dialog.locator(".passage strong")).toContainText(
            t.bookChapter + " 2",
          );
          const label = dialog.locator(".passage strong");
          expect(
            await label.evaluate((node, block) => {
              const text = node.firstChild;
              if (!(text instanceof Text)) return 0;
              const start = text.data.lastIndexOf(block);
              if (start < 0) return 0;
              const range = document.createRange();
              range.setStart(text, start);
              range.setEnd(text, start + block.length + 2);
              return range.getClientRects().length;
            }, t.slideBlock),
          ).toBe(1);
          await expect(dialog).not.toContainText(/OPS-001|référentiel/);
          await save("epub-section");
        }
        if (fmt === "html") await save("web-section");
        if (fmt === "md") await save("markdown-section");
        if (fmt === "adoc") await save("adoc-section");
        if (fmt === "rst") await save("rst-section");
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
