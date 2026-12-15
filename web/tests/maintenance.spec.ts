import { test, expect, type Locator, type Request } from "@playwright/test";
import { en, fr } from "../src/i18n";

test("Steward assignment, version review, expiry in an open session and explicit renewal", async ({
  page,
  request,
}, info) => {
  test.setTimeout(75000);
  page.setDefaultTimeout(7500);
  const mobile = info.project.name.endsWith("mobile");
  const french = info.project.name.startsWith("fr");
  const t = french ? fr : en;
  const domain = info.project.name + ".maintenance.atlas.example.com";
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const label = (name: string) => page.getByLabel(name, { exact: true });
  const modal = page.getByRole("dialog").last();
  const confirm = (name: string) =>
    modal.getByRole("button", { name, exact: true });
  async function capture(name: string) {
    await page.evaluate(() => document.fonts.ready);
    const layout = page.locator(
      "html,dialog[open],.reviewQueue,.reviewDates,.reviewLine",
    );
    // Refreshing a policy can remove its row from the underlying filtered list.
    // Measure the whole layout in a single frame.
    expect(
      await layout.evaluateAll((nodes) =>
        nodes
          .filter((n) => n.scrollWidth > n.clientWidth + 1)
          .map((n) => n.className),
      ),
    ).toEqual([]);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: "public/guide/" + name + "-" + info.project.name + ".png",
        animations: "disabled",
      });
  }
  const password = process.env.TEST_PASSWORD ?? "";
  const peer = await request.post("/api/v1/session", {
    data: { email: "lea@" + domain, password },
  });
  expect(peer.ok()).toBe(true);
  await page.goto("/");
  await label(t.email).fill("camille@" + domain);
  await label(t.password).fill(password);
  await button(t.connect).click();
  await expect(
    page.getByRole("heading", { name: t.assistant, exact: true }),
  ).toBeVisible();
  const owner = await (await page.request.get("/api/v1/session")).json();
  const org = "/api/v1/organizations/" + owner.selected;
  const headers = { "X-CSRF-Token": owner.csrf };
  const titles = french
    ? [
        "Procédure d’astreinte",
        "Accueil des collaborateurs",
        "Politique de confidentialité",
        "Annuaire technique",
      ]
    : [
        "On-call procedure",
        "Employee onboarding",
        "Privacy policy",
        "Technical directory",
      ];
  const paths: string[] = [];
  for (const title of titles) {
    const created = await page.request.post(org + "/documents", {
      headers,
      data: {
        format: "txt",
        title,
        content: Buffer.from("Incident P1. 15 minutes.").toString("base64"),
      },
    });
    expect(created.status()).toBe(202);
    paths.push(org + "/documents/" + (await created.json()).id);
  }
  const path = paths[0];
  if (!path) throw Error("Missing publication");
  const policy = path + "/maintenance";
  for (const target of paths)
    await expect
      .poll(
        async () => (await (await page.request.get(target)).json()).published,
        { timeout: 16000 },
      )
      .toBe(1);
  const source = path + "/versions/1/file";
  expect((await request.get(source)).status()).toBe(200);
  expect((await request.get(policy)).status()).toBe(404);
  if (mobile) await button(t.menu).click();
  await button(t.documents).click();
  await button(t.more + " · " + titles[0]).click();
  await button(t.policy).press("Enter");
  await button(t.policySteward).press("Enter");
  await label(t.policySearch).fill("Camille");
  await expect(button(t.policyAnyone)).toHaveCount(0);
  await button("Camille Durand").press("Enter");
  await label(t.policyReview).fill("2026-03-01T10:00");
  await label(t.policyEnd).fill("2025-03-01T10:00");
  await button(t.save).click();
  await expect(page.getByRole("alert")).toContainText(t.invalid_deadline);
  await label(t.policyEnd).fill("2035-09-01T14:00");
  await expect(label(t.policyReview)).toHaveValue(/^2026-03-01T10:00/);
  const decisionKeys = new Set<string>();
  const recover = async (
    target: string,
    method: "PUT" | "POST",
    submit: Locator,
    success: string,
    checkPending?: () => Promise<void>,
  ) => {
    const routePath = "**" + target;
    let attempts = 0;
    let accepted = false;
    let key = "";
    let payload: string | null = null;
    const matches = (r: Request) =>
      r.method() === method && r.url().endsWith(target);
    const before = await page.request.get(policy);
    expect(before.status()).toBe(200);
    const revision: unknown = (await before.json()).revision;
    if (typeof revision !== "number") throw Error("Missing policy revision");
    await page.route(routePath, async (route) => {
      const request = route.request();
      if (!matches(request)) return route.continue();
      attempts++;
      const token = request.headers()["idempotency-key"] ?? "";
      if (attempts > 1) {
        expect(attempts).toBe(2);
        expect(token === key && request.postData() === payload).toBe(true);
        return route.continue();
      }
      key = token;
      expect(/^[a-f0-9-]{36}$/.test(key)).toBe(true);
      payload = request.postData();
      expect(request.postDataJSON().revision).toBe(revision);
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      accepted = true;
      await route.abort("failed");
    });

    await submit.focus();
    await expect(submit).toBeFocused();
    const [lost] = await Promise.all([
      page.waitForEvent("requestfailed", matches),
      submit.press("Enter"),
    ]);
    expect(lost.failure()).toBeTruthy();
    expect(accepted).toBe(true);
    await expect(page.getByText(t.deliveryUnknown)).toBeVisible();
    const update = page.waitForResponse(
      (r) => r.url().endsWith(policy) && r.request().method() === "GET",
    );
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    const refreshed = await update;
    expect(refreshed.status()).toBe(200);
    expect((await refreshed.json()).revision).toBe(revision + 1);
    await expect(page.getByText(t.deliveryUnknown)).toBeVisible();
    await checkPending?.();
    expect(attempts).toBe(1);

    const [replay] = await Promise.all([
      page.waitForResponse((response) => matches(response.request())),
      submit.press("Enter"),
    ]);
    expect(replay.status()).toBe(200);
    await expect(page.getByText(success)).toBeVisible();
    expect(attempts).toBe(2);
    const after = await page.request.get(policy);
    expect(after.status()).toBe(200);
    expect((await after.json()).revision).toBe(revision + 1);
    decisionKeys.add(key);
    await page.unroute(routePath);
  };

  await recover(policy, "PUT", button(t.save), t.policySaved, async () => {
    await expect(label(t.policyEnd)).toHaveValue(/^2035-09-01T14:00/);
    await expect(label(t.policyEnd)).toBeDisabled();
  });
  await button(t.more + " · " + titles[0]).click();
  await button(t.policy).click();
  await expect(button(t.policySteward)).toContainText("Camille Durand");
  await button(t.policyConfirm).focus();
  await capture("review-plan");
  await page.keyboard.press("Escape");
  if (mobile) await button(t.browseFolders).click();
  await button(t.maintenance).press("Enter");
  const row = page.locator("button.reviewLine").filter({ hasText: titles[0] });
  await expect(row).toContainText(t.policyDue);
  await expect(page.locator("button.reviewLine")).toHaveCount(4);
  await label(t.policyFilter).focus();
  await capture("review-queue");
  await label(t.policyFilter).selectOption("due");
  await expect(page.locator("button.reviewLine")).toHaveCount(1);
  await label(t.policyFilter).selectOption("mine");
  await expect(row).toBeVisible();
  await row.press("Enter");
  await button(t.policyConfirm).click();
  await modal
    .getByLabel(t.policyReview, { exact: true })
    .fill("2032-03-01T09:00");
  await confirm(t.policyConfirm).focus();
  await capture("review-confirm");
  await recover(
    policy + "/confirm",
    "POST",
    confirm(t.policyConfirm),
    t.policyReviewed,
    async () => {
      const next = modal.getByLabel(t.policyReview, { exact: true });
      await expect(next).toHaveValue(/^2032-03-01T09:00/);
      await expect(next).toBeDisabled();
    },
  );
  await expect(row).toContainText(t.policyCurrent);
  await row.click();
  await button(t.policyNow).click();
  await confirm(t.policyNow).focus();
  await capture("review-expire");
  await recover(
    policy + "/expire",
    "POST",
    confirm(t.policyNow),
    t.policyRetired,
  );
  await expect(row).toContainText(t.policyOver);
  expect((await request.get(source)).status()).toBe(404);
  expect((await request.get(path)).status()).toBe(404);
  expect((await request.get(org + "/maintenance?view=expired")).status()).toBe(
    200,
  );
  const other = await (
    await request.get(org + "/maintenance?view=expired")
  ).json();
  expect(other.total).toBe(0);
  await label(t.policyFilter).selectOption("expired");
  await row.click();
  await expect(modal.locator(".fileLink")).toHaveCount(0);
  await label(t.policyEnd).fill("2036-12-01T09:00");
  await button(t.policyRestore).click();
  await confirm(t.policyRestore).focus();
  await capture("review-renew");
  await recover(
    policy,
    "PUT",
    confirm(t.policyRestore),
    t.policyRestored,
    async () => {
      await expect(row).toHaveCount(0);
      await expect(label(t.policyEnd)).toHaveValue(/^2036-12-01T09:00/);
      await expect(label(t.policyEnd)).toBeDisabled();
      await confirm(t.policyRestore).focus();
      await capture("renew-recovery");
    },
  );
  expect(decisionKeys.size).toBe(4);
  await expect(page.getByText(t.policyEmpty)).toBeVisible();
  expect((await request.get(source)).status()).toBe(200);
  await label(t.policyFilter).selectOption("all");
  await row.click();
  await expect(button(t.policySteward)).toBeVisible();
  const current = await (await page.request.get(policy)).json();
  const changed = await page.request.put(policy, {
    headers,
    data: {
      revision: current.revision,
      review_at: "2033-01-01T10:00:00Z",
      steward_id: owner.id,
      expires_at: null,
    },
  });
  expect(changed.ok()).toBe(true);
  await expect(page.getByText(t.policy_conflict)).toBeVisible({
    timeout: 13500,
  });
  await button(t.policyReload).click();
  await expect(label(t.policyReview)).toHaveValue(/^2033-01-01T10:00/);
  await page.keyboard.press("Escape");
  await expect(row).toBeVisible();
});
