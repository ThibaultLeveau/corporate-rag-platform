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

for (const [account, title, types] of [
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
      const log = fmt === "log";
      if (log) await expect(dialog).toContainText(t.logEvent + " 2");
      else
        await expect(dialog).toContainText(
          t.dataPath + " /Atlas France/Support P1",
        );
      if (fmt === "jsonl")
        await expect(dialog).toContainText(t.dataRecord + " 2");
      const line = fmt === "json" ? 7 : fmt === "jsonl" ? 2 : 6;
      const range = log ? t.lines + " 5–7" : t.line + " " + line;
      const view = log ? t.viewEvent : t.viewSection;
      const value = log
        ? "2026-03-16T08:12:07Z INFO INC-0427 France Support P1 sous 15 minutes. Équipe de Lyon"
        : 'Support P1 = "15 minutes"';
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
      if (log) {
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
  });
