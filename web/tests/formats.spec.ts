import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { en, fr } from "../src/i18n";

test("Structured evidence opens the exact cell and slide within a selection", async ({
  page,
  request,
}, info) => {
  test.setTimeout(60000);
  const mobile = info.project.name.endsWith("mobile");
  const t = info.project.name.startsWith("fr") ? fr : en;
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const dialog = page.getByRole("dialog").last();
  const book = readFileSync(process.env.FILES_DIR + "/schedule.xlsx");
  const rates = readFileSync(process.env.FILES_DIR + "/rates.xls");
  const email = readFileSync(process.env.FILES_DIR + "/notice.msg");
  const handbook = readFileSync(process.env.FILES_DIR + "/guide.epub");
  const steps = readFileSync(process.env.FILES_DIR + "/steps.dita");
  const deck = readFileSync(process.env.FILES_DIR + "/guidance.pptx");
  async function documents() {
    if (mobile) await button(t.menu).click();
    await button(t.documents).click();
  }
  async function screen(name: string) {
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    expect(
      await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth),
    ).toBe(true);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + info.project.name + ".png",
        animations: "disabled",
      });
  }
  await page.clock.install();
  await page.goto("/");
  await label(t.email).fill(
    "lea@" + info.project.name + ".formats.atlas.example.com",
  );
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await documents();
  await button(t.import).press("Enter");
  await label(t.audience).selectOption({ label: t.team + " · API" });
  const summary = dialog.locator("summary");
  await summary.press("Enter");
  await expect(dialog).toContainText("XLSX, XLSB, XLS, NUMBERS");
  await expect(dialog).toContainText("PPTX, PPT, KEY");
  await expect(dialog).toContainText("GIF, HEIC, HEIF");
  await expect(dialog).toContainText("DITAMAP");
  await expect(dialog).toContainText("VSDX, DRAWIO, SVG");
  await expect(dialog).toContainText("TEX, LATEX");
  await expect(dialog).toContainText("XHTML, EML, MSG, MBOX, EPUB");
  // Both decision buttons must fit below the expanded list at the guide sizes.
  await expect(
    dialog.getByRole("button", { name: t.import, exact: true }),
  ).toBeInViewport({ ratio: 1 });
  await screen("file-formats");
  await button(t.formatCheck).press("Enter");
  const formats = dialog.getByRole("combobox", {
    name: t.formatSelect,
    exact: true,
  });
  await expect(formats).toBeFocused();
  await expect(dialog).toContainText("FR + EN");
  for (const name of ["zip", "tar", "tar.gz", "tgz", "gz", "7z"]) {
    await formats.selectOption(name);
    await expect(dialog).toContainText(t.separateArchive);
    await expect(dialog).toContainText(t.expandedLimit);
  }
  await expect(dialog).toContainText(t === fr ? "blocs solid" : "solid blocks");
  await formats.selectOption("pdf");
  await expect(dialog).toContainText("PDF/A");
  await expect(dialog).toContainText(
    t === fr ? "libellé et colonne" : "label and column",
  );
  for (const fmt of [
    "py",
    "js",
    "ts",
    "tsx",
    "jsx",
    "sql",
    "java",
    "sh",
    "css",
    "go",
    "rs",
    "c",
    "cpp",
    "h",
    "cs",
    "php",
    "rb",
  ]) {
    await formats.selectOption(fmt);
    await expect(dialog).toContainText(
      t === fr ? "Code statique" : "Static code",
    );
    await expect(dialog).toContainText(
      t === fr ? "Lignes physiques" : "Physical lines",
    );
  }
  await formats.selectOption("svg");
  await expect(dialog).toContainText("Inter");
  await expect(dialog).toContainText(
    t === fr ? "identifiant de forme" : "shape ID",
  );
  await formats.selectOption("vsdx");
  await expect(dialog).toContainText(
    t === fr ? "forme Visio" : "Visio shape ID",
  );
  await formats.selectOption("drawio");
  await expect(dialog).toContainText(
    t === fr ? "cellule Draw.io" : "Draw.io cell ID",
  );
  for (const fmt of ["html", "htm", "xhtml"]) {
    await formats.selectOption(fmt);
    await expect(dialog).toContainText(
      t === fr ? "Texte statique" : "Static text",
    );
    await expect(dialog).toContainText(
      t === fr ? "Styles externes" : "External or ambiguous",
    );
  }
  await formats.selectOption("epub");
  await expect(dialog).toContainText(
    t === fr ? "Chapitre, section" : "Chapter, section",
  );
  await formats.selectOption("xml");
  await expect(dialog).toContainText(
    t === fr ? "Chemin de l’élément" : "Element path",
  );
  for (const ext of ["dita", "ditamap"]) {
    await formats.selectOption(ext);
    await expect(dialog).toContainText(
      t === fr ? "Sujet ou entrée de carte" : "Topic or map entry",
    );
  }
  await formats.selectOption("log");
  await expect(dialog).toContainText(
    t === fr ? "Événement et lignes physiques" : "Event and physical lines",
  );
  await expect(dialog).toContainText(
    t === fr ? "Retirez les secrets" : "Remove secrets",
  );
  for (const fmt of ["json", "jsonl", "yaml", "yml", "toml", "ini"]) {
    await formats.selectOption(fmt);
    await expect(dialog).toContainText(
      t === fr ? "Clés, indices" : "Keys, indices",
    );
    await expect(dialog).toContainText(
      t === fr ? "chemin de la valeur" : "value path",
    );
  }
  for (const fmt of ["adoc", "asciidoc", "rst"]) {
    await formats.selectOption(fmt);
    await expect(dialog).toContainText(
      fmt === "rst" ? "reStructuredText" : "AsciiDoc",
    );
    await expect(dialog).toContainText(t === fr ? "Inclusions" : "Includes");
  }
  await formats.selectOption("md");
  await expect(dialog).toContainText(
    t === fr ? "Markdown statique" : "Static Markdown",
  );
  await expect(dialog).toContainText(
    t === fr ? "destinations de liens" : "link targets",
  );
  await formats.selectOption("txt");
  await expect(dialog).toContainText(
    t === fr ? "titres soulignés" : "headings underlined",
  );
  for (const ext of ["tex", "latex"]) {
    await formats.selectOption(ext);
    await expect(dialog).toContainText("LaTeX");
    await expect(dialog).toContainText(
      t === fr ? "lignes de la source" : "source lines",
    );
  }
  await formats.selectOption("xlsx");
  await expect(dialog).toContainText(t.formatPointer);
  await expect(dialog).toContainText(
    t === fr ? "Feuille, cellule et ligne" : "Sheet, cell and row",
  );
  await expect(dialog).toContainText("8 " + t.mib);
  await expect(dialog).toContainText(t.macros_refused);
  await expect(dialog.getByText(t.macros_refused)).toBeInViewport({ ratio: 1 });
  await screen("format-coverage");
  await formats.selectOption("pages");
  await expect(dialog).toContainText(
    t === fr ? "Pages récent" : "Modern single-file Pages",
  );
  await expect(dialog).toContainText(t.formatPictures);
  await formats.selectOption("doc");
  await expect(dialog).toContainText("Word 97–2003");
  await expect(dialog).toContainText("FR + EN");
  await expect(dialog).toContainText(t.formatPictures);
  await formats.selectOption("ppt");
  await expect(dialog).toContainText("PowerPoint 97–2003");
  await expect(dialog).toContainText(
    t === fr
      ? "Grilles ambiguës, effets complexes ou images liées refusés"
      : "Ambiguous grids, complex effects and linked pictures are rejected",
  );
  await expect(dialog).toContainText(t === fr ? "PNG ou JPEG" : "PNG or JPEG");
  await expect(dialog).toContainText("FR + EN");
  await formats.selectOption("key");
  await expect(dialog).toContainText("Keynote");
  await expect(dialog).toContainText(
    t === fr ? "Diapositives ignorées" : "Skipped slides",
  );
  await expect(dialog).toContainText(t === fr ? "PNG ou JPEG" : "PNG or JPEG");
  await expect(dialog).toContainText("FR + EN");
  await formats.selectOption("gif");
  await expect(dialog).toContainText(
    t === fr ? "Chaque vue" : "Every GIF frame",
  );
  for (const format of ["heic", "heif"]) {
    await formats.selectOption(format);
    await expect(dialog).toContainText("HEVC");
    await expect(dialog).toContainText(t === fr ? "séquences" : "sequences");
  }
  await formats.selectOption("numbers");
  await expect(dialog).toContainText(
    t === fr ? "Feuille, tableau et cellule" : "Sheet, table and cell",
  );
  await formats.selectOption("xlsb");
  await expect(dialog).toContainText(
    t === fr ? "Fichiers chiffrés" : "Encrypted files",
  );
  await expect(dialog.getByText(t.macros_refused)).toBeInViewport({ ratio: 1 });
  await page.keyboard.press("Escape");
  await expect(button(t.formatCheck)).toBeFocused();
  await summary.press("Enter");
  await label(t.files).setInputFiles({
    name: "Macro.XLSM",
    mimeType: "application/octet-stream",
    buffer: book,
  });
  await expect(dialog.getByRole("alert")).toHaveText(t.macros_refused);
  await expect(
    dialog.getByRole("button", { name: t.import, exact: true }),
  ).toBeDisabled();
  await label(t.files).setInputFiles([
    {
      name: "Astreinte.xlsx",
      mimeType:
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      buffer: book,
    },
    {
      name: "Consignes.pptx",
      mimeType:
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
      buffer: deck,
    },
    { name: "Tarifs.xls", mimeType: "application/vnd.ms-excel", buffer: rates },
    {
      name: "Support.msg",
      mimeType: "application/vnd.ms-outlook",
      buffer: email,
    },
    { name: "Guide.epub", mimeType: "application/epub+zip", buffer: handbook },
    { name: "Atlas.dita", mimeType: "application/xml", buffer: steps },
  ]);
  await dialog.getByRole("button", { name: t.import, exact: true }).click();
  await expect(page.locator(".docRow .green")).toHaveCount(6, {
    timeout: 15000,
  });
  await expect(
    page.locator(".docRow").filter({ hasText: "Astreinte" }),
  ).toContainText("XLSX");
  for (const [title, answer, artifact] of [
    ["Astreinte", "15 minutes", book],
    ["Consignes", "21 minutes", deck],
    ["Tarifs", "15 %", rates],
    ["Support", "15 minutes", email],
    ["Guide", "15 minutes", handbook],
    ["Atlas", "15 minutes", steps],
  ] as const) {
    await label(t.pickFile + " · " + title).check();
    // Enter replaces the library, so the button disappears before keyup.
    await button(t.askFrom).focus();
    await expect(button(t.askFrom)).toBeFocused();
    if (title === "Consignes") {
      // A quick selection after returning must survive the search debounce.
      await page.clock.fastForward(250);
      await page.clock.resume();
      await expect(button(t.askFrom)).toBeFocused();
    }
    await page.keyboard.press("Enter");
    await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
    await label(t.question).fill(
      title === "Tarifs"
        ? t === fr
          ? "Quel taux pour l’incident P1 ?"
          : "What discount rate does the Taux column give for P1?"
        : t === fr
          ? "Quel est le délai pour un incident P1 ?"
          : "What is the response time for a P1 incident?",
    );
    await expect(button(t.send)).toBeEnabled();
    await label(t.question).press("Enter");
    await expect(page.locator(".answer")).toContainText(answer);
    await expect(page.locator(".cite")).toHaveCount(1);
    await button(t.seeSource + " 1").press("Enter");
    await expect(dialog).toContainText(title);
    await expect(dialog).not.toContainText("MASKED");
    const url = await dialog.getByRole("link").getAttribute("href");
    expect(url).toContain("?original=true");
    if (title === "Astreinte") {
      expect((await request.get(url ?? "")).status()).toBe(401);
      const login = await request.post("/api/v1/session", {
        data: {
          email: "camille@" + info.project.name + ".formats.atlas.example.com",
          password: process.env.TEST_PASSWORD,
        },
      });
      expect(login.ok()).toBeTruthy();
    }
    expect((await request.get(url ?? "")).status()).toBe(404);
    expect(
      (await (await page.request.get(url ?? "")).body()).equals(artifact),
    ).toBe(true);
    if (title === "Astreinte") {
      const table = dialog.getByRole("table", { name: t.cell + " C7" });
      await expect(table.getByRole("cell")).toHaveText("15 minutes");
      await expect(table.getByRole("rowheader")).toHaveText("Incident P1");
      await expect(dialog).toContainText("Atlas · " + t.cell + " C7");
      await screen("cell-source");
    } else if (title === "Tarifs") {
      const table = dialog.getByRole("table", { name: t.cell + " B2" });
      await expect(table.getByRole("cell")).toHaveText("15 %");
      await expect(table.getByRole("rowheader")).toHaveText("Incident P1");
      await expect(
        table.getByRole("columnheader", { name: "Taux" }),
      ).toBeVisible();
      await expect(dialog).toContainText("Atlas · " + t.cell + " B2");
      await screen("excel-rate");
    } else if (title === "Support" || title === "Guide" || title === "Atlas") {
      const section = title === "Support" ? "Atlas · Équipe" : "Atlas";
      if (title === "Guide") {
        await expect(dialog).toContainText(t.bookChapter + " 1 · Atlas");
        await expect(dialog).toContainText(
          t.sourceParagraph + " · " + t.slideBlock + " 2",
        );
      } else if (title === "Atlas") {
        await expect(dialog).toContainText(
          "Atlas · " +
            t.ditaTopic +
            " atlas · " +
            t.ditaStep +
            " 1 · " +
            t.line +
            " 5",
        );
      } else {
        const message = dialog.getByRole("region", { name: t.mailSource });
        await expect(message).toContainText(section);
        await expect(message).toContainText(
          t.mailMessage + " 1 · " + t.mailBody,
        );
      }
      const excerpt = dialog.locator("blockquote");
      await expect(excerpt).toContainText("Incident P1 : 15 minutes.");
      if (title === "Atlas") {
        await button(t.viewSection).press("Enter");
        const focus = dialog.locator(".sectionEvidence mark");
        await expect(focus).toBeFocused();
        await expect(focus).toHaveText("Incident P1 : 15 minutes.");
        await expect(dialog).toContainText("Call Support.");
        await expect(dialog).not.toContainText("Log the result.");
      }
      if (title === "Guide")
        await expect(excerpt).not.toContainText("Contacts");
      await screen(
        title === "Support"
          ? "outlook-source"
          : title === "Guide"
            ? "book-source"
            : "topic-source",
      );
    } else {
      await expect(dialog).toContainText(t.slide + " 2");
      await expect(dialog.locator("blockquote")).toHaveText(
        "Incident P1 • 21 minutes",
      );
      await screen("slide-source");
    }
    await page.keyboard.press("Escape");
    await expect(button(t.seeSource + " 1")).toBeFocused();
    if (title === "Astreinte")
      await page.clock.pauseAt(new Date(Date.now() + 2000));
    await documents();
  }
});
