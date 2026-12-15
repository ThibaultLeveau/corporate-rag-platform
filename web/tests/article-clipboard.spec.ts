import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Paste an image first, retry a lost response and publish only a described image", async ({
  request,
  page,
}, info) => {
  test.setTimeout(80000);
  const project = info.project.name;
  const mobile = project.endsWith("mobile");
  const french = project.startsWith("fr");
  const t = french ? fr : en;
  const domain = project + ".clipboard.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const dialog = page.getByRole("dialog").last();
  const body = page.getByRole("textbox", { name: t.draftBody });
  const title = french ? "Astreinte Atlas" : "Atlas on-call";
  const alt = french
    ? "Incident P1 · Prise en charge sous 15 minutes"
    : "Incident P1 · Respond within 15 minutes";
  const file = readFileSync(process.env.FILES_DIR + "/notice.png").toString(
    "base64",
  );
  const owner = await (
    await request.post("/api/v1/session", {
      data: { email: "camille@" + domain, password: process.env.TEST_PASSWORD },
    })
  ).json();
  const org = "/api/v1/organizations/" + owner.selected;
  const drafts = org + "/article-drafts";
  async function paste(count = 1) {
    await body.focus();
    await body.evaluate(
      (element, { file, count }) => {
        const transfer = new DataTransfer();
        const bytes = Uint8Array.from(atob(file), (c) => c.charCodeAt(0));
        transfer.setData(
          "text/html",
          '<img src="https://invalid.example/private">',
        );
        for (let i = 0; i < count; i++)
          transfer.items.add(
            new File([bytes], "image" + i, { type: "image/png" }),
          );
        element.dispatchEvent(
          new ClipboardEvent("paste", {
            clipboardData: transfer,
            bubbles: true,
            cancelable: true,
          }),
        );
      },
      { file, count },
    );
  }
  let external = 0;
  await page.route("https://invalid.example/**", (route) => {
    external++;
    return route.abort();
  });
  async function capture(name: string) {
    await page.evaluate(() => document.fonts.ready);
    for (const node of await page
      .locator(
        "html,dialog[open],.articleModes,.articleTools,.draftEditor,.articlePick",
      )
      .all()) {
      expect(
        await node.evaluate((el) => el.clientWidth >= el.scrollWidth),
      ).toBe(true);
    }
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + project + ".png",
        animations: "disabled",
      });
  }
  async function docs() {
    if (mobile) await button(t.menu).click();
    await button(t.documents).click();
    if (mobile) await button(t.browseFolders).click();
  }
  expect(
    (
      await request.put(org + "/import-limits", {
        data: { file_mib: 1 },
        headers: { "X-CSRF-Token": owner.csrf },
      })
    ).ok(),
  ).toBe(true);
  await page.goto("/");
  await label(t.email).fill("lea@" + domain);
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await docs();
  await button(t.catalogueNew).click();
  await label(t.audience).selectOption({ label: t.team + " · API" });
  await paste(2);
  await expect(page.getByRole("alert")).toHaveText(t.paste_image);
  const description = label(t.articleAlt);
  const insert = button(t.articleInsert);
  await paste();
  await expect(description).toBeFocused();
  await expect(page.locator("#article-image-limit")).toContainText(
    "1 " + t.mib,
  );
  await expect(insert).toBeDisabled();
  await description.fill("   ");
  await expect(insert).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(body).toBeFocused();
  await expect(body).toHaveText("");
  expect((await (await page.request.get(drafts)).json()).total).toBe(0);
  let release!: () => void;
  const waiting = new Promise<void>((done) => {
    release = done;
  });
  await page.route(
    org + "/ingestion/capabilities",
    async (route) => {
      await waiting;
      await route.continue();
    },
    { times: 1 },
  );
  try {
    await paste();
    await description.fill("]");
    await expect(page.locator("#article-image-limit")).toHaveText(t.loading);
    await expect(insert).toBeDisabled();
    await description.press("Enter");
    await expect(description).toHaveValue("]");
    expect((await (await page.request.get(drafts)).json()).total).toBe(0);
  } finally {
    release();
  }
  await expect(insert).toBeEnabled();
  await insert.press("Enter");
  await expect(dialog.getByRole("alert")).toHaveText(t.articleImageInvalid);
  expect((await (await page.request.get(drafts)).json()).total).toBe(0);
  await page.keyboard.press("Escape");
  await paste();
  await description.fill(alt);
  await expect(insert).toBeEnabled();
  await insert.focus();
  await expect(insert).toBeInViewport({ ratio: 1 });
  expect(
    await description.evaluate(
      (node) =>
        node.scrollHeight <= node.clientHeight + 1 &&
        node.scrollWidth <= node.clientWidth,
    ),
  ).toBe(true);
  await capture("article-clipboard");
  let imageKey = "";
  await page.route(
    "**/article-drafts/*/images",
    async (route) => {
      const request = route.request();
      expect(request.headers()["content-type"]).toMatch(
        /^multipart\/form-data; boundary=/,
      );
      expect(request.url()).not.toContain("?");
      const binary = request.postDataBuffer();
      expect(binary?.includes('name="content"; filename="blob"')).toBe(true);
      expect(
        binary?.includes(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10])),
      ).toBe(true);
      expect(binary?.includes(alt)).toBe(true);
      imageKey = request.headers()["idempotency-key"] ?? "";
      const response = await route.fetch();
      expect(response.status()).toBe(201);
      await route.abort();
    },
    { times: 1 },
  );
  await insert.press("Enter");
  await expect(dialog.getByRole("alert")).toHaveText(t.deliveryUnknown);
  expect(imageKey).toBeTruthy();
  await insert.focus();
  await capture("article-image-recovery");
  await expect(description).toHaveValue(alt);
  const privateList = await (await page.request.get(drafts)).json();
  expect(privateList.total).toBe(1);
  const path = drafts + "/" + privateList.items[0].id;
  expect((await request.get(path)).status()).toBe(404);
  expect((await (await page.request.get(path)).json()).markdown).toBe("");
  const repeated = page.waitForRequest("**/article-drafts/*/images");
  await insert.press("Enter");
  expect((await repeated).headers()["idempotency-key"]).toBe(imageKey);
  const image = page.getByAltText(alt);
  await expect(image).toBeVisible();
  await expect
    .poll(() =>
      image.evaluate(
        (el) => el instanceof HTMLImageElement && el.naturalWidth > 0,
      ),
    )
    .toBe(true);
  const source = await image.getAttribute("src");
  expect(source).toContain(path + "/images/");
  expect((await request.get(source ?? "")).status()).toBe(404);
  await label(t.draftTitle).fill(title);
  await expect(page.getByText(t.draftSaved)).toBeVisible();
  const saved = await (await page.request.get(path)).json();
  expect(saved.markdown.trim()).toBe(
    "![" + alt + "](media/" + source?.split("/").pop() + ")",
  );
  await button(t.articlePreview).click();
  await expect(image).toBeVisible();
  await button(t.articleRich).click();
  await body.focus();
  await page.keyboard.press("ControlOrMeta+End");
  await paste();
  await expect(description).toHaveValue("");
  await page.keyboard.press("Escape");
  await expect(description).toHaveCount(0);
  await expect(body).toBeFocused();
  await expect(image).toHaveCount(1);
  const submit = button(t.articlePublish);
  await expect(submit).toBeEnabled();
  await submit.focus();
  // Returning to the editor must not override a subsequent focus change.
  await page.evaluate(
    () =>
      new Promise<void>((done) =>
        requestAnimationFrame(() => requestAnimationFrame(() => done())),
      ),
  );
  await expect(submit).toBeFocused();
  await page.keyboard.press("Enter");
  const confirmation = page.getByRole("dialog", {
    name: t.articleConfirm,
    exact: true,
  });
  await expect(confirmation).toBeVisible();
  const publish = confirmation.getByRole("button", {
    name: t.articlePublish,
    exact: true,
  });
  await publish.focus();
  await expect(publish).toBeFocused();
  const accepted = page.waitForResponse(
    (r) =>
      r.url().endsWith(path + "/publish") && r.request().method() === "POST",
  );
  await publish.press("Enter");
  expect((await accepted).status()).toBe(202);
  await expect(
    page.locator(".docRow").filter({ hasText: title }),
  ).toContainText(t.ready, { timeout: 16000 });
  await button(title).click();
  await button(t.articleOpen).click();
  await expect(image).toBeVisible();
  await expect(image).toHaveAttribute(
    "src",
    /\/versions\/1\/article\/images\//,
  );
  expect((await page.request.get(source ?? "")).status()).toBe(404);
  expect(external).toBe(0);
});
