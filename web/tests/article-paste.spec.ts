import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Review a Word paste privately, choose formatting and publish a callout and code block", async ({
  request,
  page,
}, info) => {
  test.setTimeout(80000);
  const project = info.project.name;
  const mobile = project.endsWith("mobile");
  const french = project.startsWith("fr");
  const t = french ? fr : en;
  const domain = project + ".paste.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const dialog = page.getByRole("dialog").last();
  const body = page.getByRole("textbox", { name: t.draftBody });
  const title = french ? "Relève Atlas" : "Atlas handover";
  const heading = french ? "Escalade" : "Escalation";
  const caution = french
    ? "Prévenir la personne d’astreinte."
    : "Notify the on-call engineer.";
  const technical = "service = atlas";
  const html =
    '<p class="MsoHeading2">' +
    heading +
    "</p><p><strong>Incident P1</strong> · 15 minutes</p><p>" +
    caution +
    "</p><p>" +
    technical +
    '</p><p hidden>PRIVATE</p><img src="https://invalid.example/copy.png"><script>PRIVATE</script>';
  const backup = french ? "Texte avant le collage" : "Text before paste";
  const plain =
    heading + "\nIncident P1 · 15 minutes\n" + caution + "\n" + technical;
  const owner = await (
    await request.post("/api/v1/session", {
      data: { email: "camille@" + domain, password: process.env.TEST_PASSWORD },
    })
  ).json();
  const org = "/api/v1/organizations/" + owner.selected;
  let external = 0;
  await page.route("https://invalid.example/**", (route) => {
    external++;
    return route.abort();
  });
  async function capture(name: string) {
    await page.evaluate(() => document.fonts.ready);
    for (const node of await page
      .locator(
        "html,dialog[open],.articleModes,.articleTools,.draftEditor,.pasteReview",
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
  async function paste() {
    await body.focus();
    await page.keyboard.press("ControlOrMeta+a");
    await body.evaluate(
      (element, data) => {
        const transfer = new DataTransfer();
        transfer.setData("text/html", data.html);
        transfer.setData("text/plain", data.plain);
        element.dispatchEvent(
          new ClipboardEvent("paste", {
            clipboardData: transfer,
            bubbles: true,
            cancelable: true,
          }),
        );
      },
      { html, plain },
    );
  }
  async function docs() {
    if (mobile) await button(t.menu).click();
    await button(t.documents).click();
    if (mobile) await button(t.browseFolders).click();
  }
  await page.goto("/");
  await label(t.email).fill("lea@" + domain);
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await docs();
  await button(t.catalogueNew).click();
  await label(t.audience).selectOption({ label: t.team + " · API" });
  await label(t.draftTitle).fill(title);
  await body.click();
  await page.keyboard.insertText(backup);
  await expect(page.getByText(t.draftSaved)).toBeVisible();
  const drafts = org + "/article-drafts";
  const url =
    drafts + "/" + (await (await page.request.get(drafts)).json()).items[0].id;
  expect((await request.get(url)).status()).toBe(404);
  await page.route(
    org + "/article-paste",
    (route) => route.fulfill({ status: 503, json: { code: "unavailable" } }),
    { times: 1 },
  );
  await paste();
  await expect(dialog.getByRole("alert")).toHaveText(t.unavailable);
  await button(t.retry).press("Enter");
  await expect(dialog.getByRole("status")).toHaveText(t.articlePasteRemoved);
  await button(t.articlePastePlain).press("Enter");
  await expect(dialog.locator("pre")).toHaveText(plain);
  await page.keyboard.press("Escape");
  await expect(body).toHaveText(backup);
  await paste();
  await expect(dialog.locator(".articleProse h2")).toHaveText(heading);
  await expect(dialog.locator(".articleProse strong")).toHaveText(
    "Incident P1",
  );
  await expect(dialog.locator("img,script")).toHaveCount(0);
  await expect(dialog).not.toContainText("PRIVATE");
  expect((await (await page.request.get(url)).json()).markdown).toContain(
    backup,
  );
  await expect(button(t.articleInsert)).toBeInViewport({ ratio: 1 });
  await button(t.articleInsert).focus();
  await capture("article-paste");
  await button(t.articleInsert).press("Enter");
  await expect(body.locator("h2")).toHaveText(heading);
  await expect(body).not.toContainText(backup);
  await body.getByText(caution, { exact: true }).click();
  await button(t.articleCallout).click();
  await expect(body.locator("blockquote")).toHaveText(caution);
  await body.getByText(technical, { exact: true }).click();
  await button(t.articleCodeBlock).click();
  await expect(body.locator("pre code")).toHaveText(technical);
  await expect(page.getByText(t.draftSaved)).toBeVisible();
  await button(t.articlePreview).click();
  await expect(dialog.locator("blockquote")).toHaveText(caution);
  await expect(dialog.locator("pre code")).toHaveText(technical);
  await expect(dialog.locator("pre code")).toBeInViewport({ ratio: 1 });
  await capture("article-callout");
  await page.reload();
  await docs();
  await button(t.drafts).press("Enter");
  await page.locator(".draftResume").click();
  await expect(body.locator("pre code")).toHaveText(technical);
  const saved = await (await page.request.get(url)).json();
  expect(saved.markdown).not.toContain("invalid.example");
  expect(saved.markdown).not.toContain("PRIVATE");
  await button(t.articlePublish).press("Enter");
  await dialog
    .getByRole("button", { name: t.articlePublish, exact: true })
    .press("Enter");
  await expect(
    page.locator(".docRow").filter({ hasText: title }),
  ).toContainText(t.ready, { timeout: 16000 });
  await button(title).click();
  await button(t.articleOpen).click();
  await expect(dialog.locator("pre code")).toHaveText(technical);
  await expect(dialog.locator("blockquote")).toHaveText(caution);
  await expect(dialog.locator("h2").last()).toHaveText(heading);
  expect(external).toBe(0);
});
