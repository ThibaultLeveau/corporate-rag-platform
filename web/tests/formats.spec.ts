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
  const dialog = page.getByRole("dialog");
  const book = readFileSync(process.env.FILES_DIR + "/schedule.xlsx");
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
  await expect(dialog).toContainText("XLSX");
  await expect(dialog).toContainText("DITAMAP");
  await screen("file-formats");
  await summary.press("Enter");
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
  ]);
  await dialog.getByRole("button", { name: t.import, exact: true }).click();
  await expect(page.locator(".docRow .green")).toHaveCount(2, {
    timeout: 15000,
  });
  for (const [title, delay, artifact] of [
    ["Astreinte", "15", book],
    ["Consignes", "21", deck],
  ] as const) {
    await label(t.pickFile + " · " + title).check();
    await button(t.askFrom).press("Enter");
    await label(t.question).fill(
      t === fr
        ? "Quel est le délai pour un incident P1 ?"
        : "What is the response time for a P1 incident?",
    );
    await expect(button(t.send)).toBeEnabled();
    await label(t.question).press("Enter");
    await expect(page.locator(".answer")).toContainText(delay + " minutes");
    await expect(page.locator(".cite")).toHaveCount(1);
    await button(t.seeSource + " 1").press("Enter");
    await expect(dialog).toContainText(title);
    await expect(dialog).not.toContainText("MASKED");
    const url = await dialog.getByRole("link").getAttribute("href");
    expect(url).toBeTruthy();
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
    } else {
      await expect(dialog).toContainText(t.slide + " 2");
      await expect(dialog.locator("blockquote")).toHaveText(
        "Incident P1 • 21 minutes",
      );
      await screen("slide-source");
    }
    await page.keyboard.press("Escape");
    await expect(button(t.seeSource + " 1")).toBeFocused();
    await documents();
  }
});
