import { test, expect } from "@playwright/test";
import { fr, en } from "../src/i18n";

test("Keep the last publication through a failed release and open the correct repeated section", async ({
  page,
  request,
}, info) => {
  test.setTimeout(75000);
  const project = info.project.name;
  const french = project.startsWith("fr");
  const t = french ? fr : en;
  const domain = project + ".anchors.atlas.example.com";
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
  const heading = french ? "Astreinte" : "On-call";
  const intro = french
    ? "Le relais de nuit commence à 19 h."
    : "The night shift starts at 7 pm.";
  const reference = french ? "Fiche de suivi" : "Tracking record";
  const code = (french ? 0 : 2) + (project.endsWith("mobile") ? 1 : 0);
  const first =
    "## " +
    heading +
    "\n\n" +
    intro +
    "\n\n## " +
    heading +
    "\n\nIncident P1 · 15 minutes.";
  const next =
    first.replace("15 minutes", "5 minutes") +
    "\n\n## " +
    reference +
    "\n\nOPS-72" +
    code;
  const created = await request.post(org + "/article-drafts", {
    headers,
    data: { title, markdown: first },
  });
  expect(created.status()).toBe(201);
  const release = await request.post(
    drafts + (await created.json()).id + "/publish",
    { headers, data: { revision: 1 } },
  );
  expect(release.status()).toBe(202);
  const id = (await release.json()).id;
  const doc = org + "/documents/" + id;
  const status = async () => (await request.get(doc)).json();
  await expect.poll(status, { timeout: 15000 }).toMatchObject({ published: 1 });
  await page.goto("/");
  await label(t.email).fill("lea@" + domain);
  await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
  await button(t.connect).click();
  await expect(label(t.question)).toBeVisible();
  const reader = await (await page.request.get("/api/v1/session")).json();
  expect(reader.selected).toBe(owner.selected);
  const question = french
    ? "Quel délai pour un incident P1 ?"
    : "What is the P1 response time?";
  async function checkActive() {
    const reply = await page.request.post(org + "/answers", {
      headers: { "X-CSRF-Token": reader.csrf },
      data: { question, document_ids: [id] },
    });
    const turn = (await reply.json()).turns[0];
    expect(turn.answer).toContain("15 minutes");
    const citation = org + "/citations/" + turn.citations[0];
    expect(await (await page.request.get(citation)).json()).toMatchObject({
      document_id: id,
      version: 1,
    });
    return citation;
  }
  const editing = await request.post(doc + "/draft", {
    headers,
    data: { expected_latest: 1 },
  });
  const revision = drafts + (await editing.json()).id;
  const data = { title, markdown: next, revision: 1 };
  expect((await request.put(revision, { headers, data })).status()).toBe(200);
  expect(
    (
      await request.put(revision, {
        headers,
        data: { ...data, markdown: first },
      })
    ).status(),
  ).toBe(409);
  expect((await page.request.get(revision)).status()).toBe(404);
  const previous = await checkActive();
  expect(
    (
      await request.post(revision + "/publish", {
        headers,
        data: { revision: 2 },
      })
    ).status(),
  ).toBe(202);
  await expect.poll(status, { timeout: 15000 }).toMatchObject({
    published: 1,
    latest: { state: "failed", error: "embedding_missing" },
  });
  const article = doc + "/versions/2/article";
  expect((await page.request.get(article)).status()).toBe(404);
  expect(await checkActive()).toBe(previous);
  expect(
    (
      await request.post(doc + "/retry?expected_latest=2", { headers })
    ).status(),
  ).toBe(202);
  await expect.poll(status, { timeout: 15000 }).toMatchObject({ published: 2 });
  expect((await page.request.get(previous)).status()).toBe(404);
  await label(t.question).fill(question);
  await label(t.question).press("Enter");
  await expect(page.locator(".answer")).toContainText(" 5 minutes");
  await expect(page.locator(".answer")).not.toContainText("15 minutes");
  await button(t.seeSource + " 1").press("Enter");
  await button(t.articleOpen).press("Enter");
  const published = await (await page.request.get(article)).json();
  const readerView = page.locator(".articleReader");
  const section = readerView.locator("h2").nth(1);
  await expect(section).toHaveAttribute(
    "data-citation",
    published.structure.blocks[2].id,
  );
  await expect(section).toHaveText(heading);
  await expect(section).toBeFocused();
  await expect(section).toBeInViewport({ ratio: 1 });
  await expect(
    readerView.getByText("Incident P1 · 5 minutes.", { exact: true }),
  ).toBeInViewport({ ratio: 1 });
  await page.evaluate(() => document.fonts.ready);
  expect(
    await page
      .getByRole("dialog")
      .last()
      .evaluate(
        (el) =>
          el.scrollWidth <= el.clientWidth &&
          el.getBoundingClientRect().right <= innerWidth,
      ),
  ).toBe(true);
  if (process.env.CAPTURE)
    await page.screenshot({
      path: "public/guide/article-anchor-" + project + ".png",
      animations: "disabled",
    });
  await page.keyboard.press("Escape");
  await expect(button(t.articleOpen)).toBeFocused();
  // Never substitute the other section with the same title if the render tree differs.
  await page.route(article, (route) =>
    route.fulfill({
      json: {
        ...published,
        markdown: next.replace("## " + heading, "..." + heading),
      },
    }),
  );
  await button(t.articleOpen).press("Enter");
  await expect(page.getByText(t.articleAnchorMissing)).toBeVisible();
  await expect(page.locator(".articleFallback")).toBeFocused();
  await expect(readerView.locator("[data-citation]")).toHaveCount(0);
  await expect(page.locator(".articleFallback pre")).toContainText(
    "## " + heading,
  );
  await page.unroute(article);
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");

  const third = await request.post(doc + "/draft", {
    headers,
    data: { expected_latest: 2 },
  });
  const path = drafts + (await third.json()).id;
  const column = french ? "Délai" : "Response time";
  const table =
    "| Incident | " + column + " |\n| --- | --- |\n| P1 | 12 minutes |";
  const change = await request.put(path, {
    headers,
    data: { title, markdown: table, revision: 1 },
  });
  expect(change.status()).toBe(200);
  expect(
    (
      await request.post(path + "/publish", { headers, data: { revision: 2 } })
    ).status(),
  ).toBe(202);
  await expect.poll(status, { timeout: 15000 }).toMatchObject({ published: 3 });
  await page.reload();
  await label(t.question).fill(question);
  await label(t.question).press("Enter");
  await expect(page.locator(".answer")).toContainText("12 minutes");
  await button(t.seeSource + " 1").press("Enter");
  await button(t.articleOpen).press("Enter");
  const cell = readerView.locator("td[data-citation]");
  await expect(cell).toHaveText("12 minutes");
  await expect(cell).toBeFocused();
  await expect(cell).toBeInViewport({ ratio: 1 });
});
