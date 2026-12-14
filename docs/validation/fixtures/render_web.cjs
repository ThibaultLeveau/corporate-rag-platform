// Compare the synthetic fixture with Chromium's actual layout in isolation.
const { chromium } = require("../../../web/node_modules/playwright");
const fs = require("node:fs");
const assert = require("node:assert/strict");
async function check() {
  const browser = await chromium.launch();
  try {
    for (const extension of ["html", "htm", "xhtml"]) {
      const page = await browser.newPage({
        viewport: { width: 980, height: 850 },
      });
      const address = "https://example.invalid/support." + extension;
      const body = fs.readFileSync("tests/data/support." + extension);
      await page.route("**/*", (route) =>
        route.request().url() === address
          ? route.fulfill({
              contentType:
                (extension === "xhtml"
                  ? "application/xhtml+xml"
                  : "text/html") + "; charset=utf-8",
              body,
            })
          : route.abort(),
      );
      await page.goto(address, { timeout: 5000 });
      const view = await page
        .locator("body")
        .evaluate((root) => root.innerText);
      assert.ok(view.includes("15 minutes") && view.includes("INC-0427"));
      const checked = await page.evaluate(() => {
        const data = [];
        const walk = document.createTreeWalker(
          document.body,
          NodeFilter.SHOW_TEXT,
        );
        let item;
        while ((item = walk.nextNode())) {
          if (item.textContent?.includes("MASKED")) {
            const el = item.parentElement;
            data.push([
              item.textContent,
              el.checkVisibility({
                opacityProperty: true,
                visibilityProperty: true,
              }),
              el.getClientRects().length,
            ]);
          }
        }
        return data;
      });
      assert.equal(checked.length, 6);
      assert.ok(checked.every(([, visible]) => visible === false));
      console.log(extension, checked);
      await page.screenshot({ path: ".local/ref-" + extension + ".png" });
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
check().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
