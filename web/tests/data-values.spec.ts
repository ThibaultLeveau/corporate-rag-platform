import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

const settings = {
  json: "application/json",
  jsonl: "application/x-ndjson",
  yaml: "application/yaml",
  yml: "application/yaml",
  toml: "application/toml",
  ini: "text/plain",
};

const codeLines: Record<string, [number, number] | undefined> = {
  py: [6, 7],
  js: [6, 8],
  ts: [6, 8],
  tsx: [6, 8],
  jsx: [6, 8],
  sql: [4, 4],
  java: [7, 9],
  sh: [6, 8],
  css: [6, 8],
  go: [8, 10],
  rs: [6, 8],
  c: [6, 8],
  cpp: [6, 8],
  h: [6, 8],
  cs: [7, 9],
  php: [8, 10],
  rb: [6, 8],
};
function plain(...extensions: string[]) {
  return Object.fromEntries(extensions.map((ext) => [ext, "text/plain"]));
}

function evidence(fmt: string, t: typeof fr) {
  const program = codeLines[fmt];
  if (program) {
    const [from, to] = program;
    return {
      address:
        fmt.toUpperCase() +
        " · " +
        (fmt === "css" ? ".support_france::after" : "support_france"),
      range:
        from === to ? t.line + " " + from : t.lines + " " + program.join("–"),
      view: t.viewCode,
      value: readFileSync(process.env.FILES_DIR + "/support." + fmt, "utf8")
        .split("\n")
        .slice(from - 1, to)
        .join("\n")
        .trim()
        .replace(/;$/, ""),
    };
  }
  if (fmt === "dita" || fmt === "ditamap")
    return {
      address:
        "Atlas › France · " +
        (fmt === "dita" ? t.ditaTopic + " support" : t.ditaMap) +
        " · #fr",
      range: t.line + (fmt === "dita" ? " 14" : " 11"),
      view: t.viewSection,
      value: "France · Support P1 sous 15 minutes.",
    };
  if (fmt === "eml" || fmt === "msg" || fmt === "mbox")
    return {
      address:
        t.mailMessage +
        (fmt === "mbox" ? " 2 · " : " 1 · ") +
        t.mailFile +
        " 2 · Délais.txt",
      range: t.line + " 1",
      view: t.viewSection,
      value: "France · Support P1 sous 15 minutes.",
    };
  if (fmt === "xml")
    return {
      address:
        "Atlas › France · /support[1]/zone[3]/Q{urn:atlas:delai}delai[1]",
      range: t.lines + " 12–13",
      view: t.viewSection,
      value: "France · Support P1 sous 15 minutes.",
    };
  if (fmt === "log")
    return {
      address: t.logEvent + " 2",
      range: t.lines + " 5–7",
      view: t.viewEvent,
      value:
        "2026-03-16T08:12:07Z INFO INC-0427 France Support P1 sous 15 minutes. Équipe de Lyon",
    };
  const line = fmt === "json" ? 7 : fmt === "jsonl" ? 2 : 6;
  return {
    address: t.dataPath + " /Atlas France/Support P1",
    range: t.line + " " + line,
    view: t.viewSection,
    value: 'Support P1 = "15 minutes"',
  };
}

for (const [account, title, types] of [
  [
    "topics",
    "Keep DITA section and map entries separate from another region",
    { dita: "application/xml", ditamap: "application/xml" },
  ],
  [
    "elements",
    "Read the right occurrence of an XML value with a namespaced key",
    { xml: "application/xml" },
  ],
  [
    "routines",
    "Read named Python, JavaScript and TypeScript declarations and CSS rules",
    plain("py", "js", "ts", "tsx", "jsx", "css"),
  ],
  [
    "methods",
    "Read Java, C#, Go, Rust, C and C++ declarations",
    plain("java", "cs", "go", "rs", "c", "cpp"),
  ],
  [
    "statements",
    "Read a header, SQL statement, shell, PHP and Ruby source",
    plain("h", "sql", "sh", "php", "rb"),
  ],
  [
    "mailparts",
    "Identify the second attachment even when both files have the same name",
    {
      eml: "message/rfc822",
      msg: "application/vnd.ms-outlook",
      mbox: "application/mbox",
    },
  ],
  [
    "valuesources",
    "Open a single value at its data path and keep sibling records out",
    settings,
  ],
  [
    "logevents",
    "Follow a single log event and its physical lines",
    { log: "text/plain" },
  ],
] as const)
  test(title, async ({ page }, info) => {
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
      "camille@" + project + "." + account + ".atlas.example.com",
    );
    await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
    await button(t.connect).click();
    await documents();
    for (const [index, [fmt, mimeType]] of Object.entries(types).entries()) {
      const name = "Support · " + fmt.toUpperCase();
      await button(t.import).press("Enter");
      await label(t.audience).selectOption({ label: t.team + " · Réseau" });
      await label(t.files).setInputFiles({
        name: name + "." + fmt,
        mimeType,
        buffer: readFileSync(process.env.FILES_DIR + "/support." + fmt),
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
      const { address, range, view, value } = evidence(fmt, t);
      await expect(dialog).toContainText(address);
      if (fmt === "jsonl")
        await expect(dialog).toContainText(t.dataRecord + " 2");
      await expect(dialog.locator(".sourceRange")).toHaveText(range);
      await expect(dialog.getByRole("link")).toHaveCount(0);
      await button(view).press("Enter");
      const focus = dialog.locator(".sectionEvidence mark");
      await expect(focus).toBeFocused();
      await expect(focus).toBeInViewport({ ratio: 1 });
      await expect(focus).toHaveText(value);
      await expect(
        dialog.locator(".sectionEvidence [aria-current]"),
      ).toContainText(range);
      await expect(dialog).toContainText("INC-0427");
      await expect(dialog).not.toContainText(
        /VDD_IO|45 minutes|MASKED|Belgique/,
      );
      if (fmt === "dita" || fmt === "ditamap") {
        await expect(dialog.locator(".sectionEvidence > div")).toHaveCount(
          fmt === "dita" ? 3 : 2,
        );
        await expect(dialog).not.toContainText(
          /INC-0472|SYS-0442|support\.dita|example\.invalid/,
        );
        if (fmt === "ditamap") await save("dita-map");
      }
      if (fmt === "xml") {
        await expect(dialog.locator(".sectionEvidence > div")).toHaveCount(3);
        await expect(dialog).not.toContainText(/INC-0472|SYS-0442/);
        await expect(
          dialog.locator(".sectionEvidence small").last(),
        ).toContainText("ticket[1]");
        await save("xml-element");
      }
      if (fmt === "eml" || fmt === "msg" || fmt === "mbox") {
        const message = dialog.getByRole("region", { name: t.mailSource });
        await expect(message).toContainText("Atlas · Permanence");
        await expect(message).toContainText(
          "Léa Martin <lea@atlas.example.com>",
        );
        await expect(message.locator("time")).toHaveAttribute(
          "datetime",
          fmt !== "msg"
            ? "2026-03-17T09:00:00+01:00"
            : "2026-03-17T08:00:00+00:00",
        );
        await expect(dialog.locator(".sectionEvidence > div")).toHaveCount(2);
        await expect(dialog).not.toContainText(
          /MAIL-782|hidden@atlas|INC-0472|INC-0008|30 minutes|transport@/,
        );
        await save(
          fmt === "mbox"
            ? "mailbox-source"
            : fmt === "eml"
              ? "mail-attachment"
              : "outlook-attachment",
        );
      }
      if (codeLines[fmt]) {
        const panel = dialog.getByRole("group", { name: t.codeFormat });
        await expect(panel).toBeVisible();
        await expect(panel.locator("mark")).toHaveCount(1);
        await expect(panel.locator("a,script,style,iframe,img")).toHaveCount(0);
        await expect(dialog).not.toContainText(/INC-0472|SYS-0442/);
        if (fmt === "py") await save("source-code");
      }
      if (fmt === "log") {
        await expect(
          dialog.getByRole("group", { name: t.logEvent }),
        ).toBeVisible();
        await expect(dialog.locator(".sectionEvidence > div")).toHaveCount(1);
        await expect(dialog).not.toContainText(/INC-0472|SYS-0442/);
        await save("log-event");
      }
      if (fmt === "jsonl") await save("data-record");
      if (fmt === "yaml") await save("data-path");
      await page.keyboard.press("Tab");
      await expect(button(t.closeSection)).toBeFocused();
      await button(t.closeSection).press("Enter");
      await expect(button(view)).toBeFocused();
      await expect(dialog.locator("blockquote")).toHaveText(value);
      await page.keyboard.press("Escape");
      await expect(source).toBeFocused();
      await documents();
    }
    if (account === "mailparts") {
      const title = "Atlas · MAIL-982";
      const raw = [
        "Subject: Atlas",
        "Content-Type: multipart/mixed; boundary=atlas",
        "",
        "--atlas",
        "Content-Type: text/plain",
        "",
        "Atlas P1. REF-982.",
        "--atlas",
        "Content-Type: application/pdf",
        'Content-Disposition: attachment; filename="Prices.pdf"',
        "",
        "%PDF-unreadable",
        "--atlas--",
        "",
      ].join("\r\n");
      await button(t.import).press("Enter");
      await label(t.audience).selectOption({ label: t.team + " · Réseau" });
      await label(t.files).setInputFiles({
        name: title + ".eml",
        mimeType: "message/rfc822",
        buffer: Buffer.from(raw),
      });
      await dialog
        .getByRole("checkbox", { name: t.previewOnly })
        .press("Space");
      const confirm = dialog.getByRole("button", {
        name: t.import,
        exact: true,
      });
      await expect(confirm).toBeEnabled();
      await confirm.press("Enter");
      const open = button(t.reviewOpen + " · " + title);
      await expect(open).toBeVisible({ timeout: 16000 });
      await open.press("Enter");
      const warning = dialog.getByRole("region", { name: t.mailSource });
      await warning.locator("summary").press("Enter");
      await expect(warning).toContainText(t.invalid_file);
      await expect(dialog).not.toContainText(/Prices\.pdf|unreadable/);
      await save("mail-review");
      await dialog
        .getByRole("button", { name: t.next, exact: true })
        .press("Enter");
      await expect(dialog.locator(".reviewExcerpt")).toHaveText(
        "Atlas P1. REF-982.",
      );
      await button(t.reviewApprove).press("Enter");
      await expect(dialog).toContainText(t.reviewQuestion);
      await button(t.reviewApprove).press("Enter");
      await expect(page.locator(".docRow .green")).toHaveCount(
        Object.keys(types).length + 1,
        { timeout: 16000 },
      );
    }
  });
