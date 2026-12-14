import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { en, fr } from "../src/i18n";

for (const drawing of [
  {
    format: "svg",
    title: "Atlas · SVG",
    account: "flow",
    mime: "image/svg+xml",
    page: 1,
    shape: "fr-escalation",
    position: 5,
    x: 0.72,
    y: 0.79,
  },
  {
    format: "drawio",
    title: "Atlas · Draw.io",
    account: "drawio",
    mime: "application/vnd.jgraph.mxfile",
    page: 2,
    shape: "response",
    position: 8,
    x: 0.7,
    y: 0.56,
  },
  {
    format: "vsdx",
    title: "Atlas · VSDX",
    account: "visio",
    mime: "application/vnd.ms-visio.drawing",
    page: 2,
    shape: "5",
    position: 6,
    x: 0.7,
    y: 0.56,
  },
]) {
  test(
    "Verify a diagram label on the static page and zoom to the correct decision · " +
      drawing.format,
    async ({ page }, info) => {
      test.setTimeout(80000);
      const project = info.project.name;
      const t = project.startsWith("fr") ? fr : en;
      const label = (name: string) => page.getByLabel(name, { exact: true });
      const button = (name: string) =>
        page.getByRole("button", { name, exact: true });
      const dialog = page.getByRole("dialog").last();
      const file = readFileSync(
        process.env.FILES_DIR + "/support." + drawing.format,
      );
      const title = drawing.title;
      await page.goto("/");
      await label(t.email).fill(
        "camille@" + project + "." + drawing.account + ".atlas.example.com",
      );
      await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
      await button(t.connect).click();
      if (project.endsWith("mobile")) await button(t.menu).click();
      await button(t.documents).click();
      await button(t.import).press("Enter");
      await label(t.audience).selectOption({ label: t.team + " · Réseau" });
      await label(t.files).setInputFiles({
        name: title + "." + drawing.format,
        mimeType: drawing.mime,
        buffer: file,
      });
      const send = dialog.getByRole("button", { name: t.import, exact: true });
      await expect(send).toBeEnabled();
      await send.focus();
      await expect(send).toBeFocused();
      await page.keyboard.press("Enter");
      await expect(page.locator(".docRow .green")).toHaveCount(1, {
        timeout: 20000,
      });
      await label(t.pickFile + " · " + title).check();
      await button(t.askFrom).press("Enter");
      await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
      await label(t.question).fill(
        t === fr
          ? "Quel délai pour le support P1 France ?"
          : "France P1 support delay?",
      );
      await expect(button(t.send)).toBeEnabled();
      await label(t.question).press("Enter");
      await expect(page.locator(".answer")).toContainText("15 minutes", {
        timeout: 16000,
      });
      await expect(page.locator(".answer")).not.toContainText("45 minutes");
      const cite = button(t.seeSource + " 1");
      await cite.press("Enter");
      await expect(dialog.locator(".passage strong")).toHaveText(
        t.page +
          " " +
          drawing.page +
          " · " +
          t.diagramShape +
          " " +
          drawing.shape,
      );
      await expect(dialog.locator("blockquote")).toHaveText(
        "France · Support P1 sous 15 minutes.",
      );
      await expect(dialog).not.toContainText(/SECRET|777|888|999/);
      const image = dialog.getByRole("img", { name: t.reviewVisual });
      await expect(image).toBeVisible();
      await image.evaluate((img: HTMLImageElement) => img.decode());
      const path = await image.getAttribute("src");
      expect(path?.endsWith("/regions/" + drawing.position)).toBe(true);
      const response = await page.request.get(path ?? "");
      expect(response.headers()["content-type"]).toBe("image/png");
      expect(response.headers()["cache-control"]).toContain("no-store");
      expect((await response.body()).subarray(1, 4).toString()).toBe("PNG");
      await page.evaluate(() => document.fonts.ready);
      const view = dialog.locator(".regionViewport");
      for (const zoom of [false, true]) {
        if (zoom) {
          await button(t.reviewExpand).press("Enter");
          await expect(button(t.reviewReduce)).toHaveAttribute(
            "aria-pressed",
            "true",
          );
          await page.keyboard.press("Shift+Tab");
          await expect(view).toBeFocused();
        }
        await expect
          .poll(() =>
            image.evaluate(
              (img, point) => {
                const rect = img.getBoundingClientRect();
                const box = img.parentElement?.getBoundingClientRect();
                const x = rect.left + rect.width * point.x,
                  y = rect.top + rect.height * point.y;
                return (
                  !!box &&
                  x >= box.left &&
                  x <= box.right &&
                  y >= box.top &&
                  y <= box.bottom
                );
              },
              { x: drawing.x, y: drawing.y },
            ),
          )
          .toBe(true);
        for (const node of [page.locator("html"), dialog]) {
          expect(
            await node.evaluate((el) => el.clientWidth >= el.scrollWidth),
          ).toBe(true);
        }
        if (!zoom && process.env.CAPTURE)
          await page.screenshot({
            path:
              "public/guide/diagram-" + drawing.format + "-" + project + ".png",
            animations: "disabled",
          });
      }
      await button(t.reviewReduce).press("Enter");
      expect(
        (
          await (
            await page.request.get(
              (await dialog.getByRole("link").getAttribute("href")) ?? "",
            )
          ).body()
        ).equals(file),
      ).toBe(true);
      await page.keyboard.press("Escape");
      await expect(cite).toBeFocused();
    },
  );
}
