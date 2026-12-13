import { createHash, randomUUID } from "node:crypto";
import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Open the cited attachment on the right page and lose access when archived", async ({
  page,
  request,
}, info) => {
  test.setTimeout(75000);
  const project = info.project.name;
  const french = project.startsWith("fr");
  const t = french ? fr : en;
  const domain = project + ".annexes.atlas.example.com";
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const owner = await (
    await request.post("/api/v1/session", {
      data: { email: "camille@" + domain, password: process.env.TEST_PASSWORD },
    })
  ).json();
  const org = "/api/v1/organizations/" + owner.selected;
  const headers = { "X-CSRF-Token": owner.csrf };
  const drafts = org + "/article-drafts/";
  const title = french ? "Incidents Atlas" : "Atlas incidents";
  const filename = french ? "Engagements.md" : "Commitments.md";
  const terms = french
    ? ([
        "Accès",
        "Comptes",
        "Équipe",
        "Matériel",
        "Réseau",
        "Téléphonie",
        "Formation",
        "Astreinte",
        "Contacts",
      ] as const)
    : ([
        "Access",
        "Accounts",
        "Team",
        "Equipment",
        "Network",
        "Phones",
        "Training",
        "On-call",
        "Contacts",
      ] as const);
  const proof = french
    ? "Incident P1 · Prise en charge sous 15 minutes."
    : "Incident P1 · Respond within 15 minutes.";
  const bytes = Buffer.from(
    terms
      .map(
        (term, index) =>
          "## " +
          term +
          "\n\n" +
          (index === 7 ? proof : "Atlas " + (index + 1)),
      )
      .join("\n\n"),
  );
  const created = await request.post(org + "/article-drafts", {
    headers,
    data: { title, markdown: "## Atlas\n\nSupport" },
  });
  const draft = drafts + (await created.json()).id;
  const receipt = await request.post(draft + "/attachments", {
    headers: { ...headers, "Idempotency-Key": randomUUID() },
    data: {
      filename,
      size: bytes.length,
      sha256: createHash("sha256").update(bytes).digest("hex"),
      revision: 1,
    },
  });
  expect(receipt.status()).toBe(201);
  const slot = await receipt.json();
  const file = draft + "/attachments/" + slot.id;
  expect(
    (
      await request.put(file + "/file?revision=2", {
        headers: { ...headers, "Content-Type": "application/octet-stream" },
        data: bytes,
      })
    ).status(),
  ).toBe(202);
  await expect
    .poll(async () => (await request.get(file)).json(), { timeout: 15000 })
    .toMatchObject({ state: "ready" });
  const result = await request.post(draft + "/publish", {
    headers,
    data: { revision: 2 },
  });
  expect(result.status()).toBe(202);
  const doc = (await result.json()).id;
  await expect
    .poll(async () => (await request.get(org + "/documents/" + doc)).json(), {
      timeout: 18000,
    })
    .toMatchObject({ published: 1 });
  await page.goto("/");
  await label(t.email).fill("lea@" + domain);
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  const question = french
    ? "Quel délai pour un incident P1 ?"
    : "What is the P1 response time?";
  await label(t.question).fill(question);
  await label(t.question).press("Enter");
  await expect(page.locator(".answer")).toContainText("15 minutes");
  await button(t.seeSource + " 1").press("Enter");
  const link = button(t.attachmentOpen + " · " + filename);
  await expect(link).toBeVisible();
  await expect(button(t.download)).toHaveCount(0);
  await link.focus();
  async function capture(name: string) {
    await page.evaluate(() => document.fonts.ready);
    for (const node of await page
      .locator("html,dialog[open],.annexPages,.attachmentSource")
      .all())
      expect(
        await node.evaluate((el) => el.clientWidth >= el.scrollWidth),
      ).toBe(true);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + project + ".png",
        animations: "disabled",
      });
  }
  await capture("article-attachment-source");
  await link.press("Enter");
  const pages = page.locator(".annexPages");
  const target = pages.locator("[data-citation]");
  await expect(target).toBeFocused();
  await expect(target).toBeInViewport({ ratio: 1 });
  await expect(pages).toContainText(terms[6]);
  await expect(target).toContainText(proof);
  await expect(target).toContainText(terms[7]);
  await expect(button(t.download)).toHaveCount(0);
  await capture("article-attachment-proof");
  await button(t.previous).press("Enter");
  await expect(pages).toContainText(terms[0]);
  await expect(pages).not.toContainText(proof);
  await button(t.next).press("Enter");
  await expect(target).toContainText(proof);
  await page.keyboard.press("Escape");
  await expect(link).toBeFocused();
  const path = org + "/article-attachments/" + slot.id;
  await page.route(
    path + "?**",
    async (route) => {
      const response = await route.fetch();
      const data = await response.json();
      data.items[1].body = "OTHER";
      await route.fulfill({ response, json: data });
    },
    { times: 1 },
  );
  await link.press("Enter");
  await expect(pages.getByRole("alert")).toBeFocused();
  await expect(pages).toContainText(t.attachmentAnchorMissing);
  await expect(pages).toContainText(proof);
  await expect(pages).not.toContainText("OTHER");
  await page.keyboard.press("Escape");
  await link.press("Enter");
  await expect(target).toBeFocused();
  expect(
    (
      await request.put(org + "/library/archive", {
        headers,
        data: { document_ids: [doc], archived: true },
      })
    ).ok(),
  ).toBeTruthy();
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(pages).toHaveCount(0);
  await expect(page.getByText(filename)).toHaveCount(0);
  await expect(page.locator(".answer")).toHaveCount(0);
  expect(
    (
      await page.request.get(path + "?document_id=" + doc + "&version=1")
    ).status(),
  ).toBe(404);
});
