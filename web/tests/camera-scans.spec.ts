import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fr, en } from "../src/i18n";

for (const scenario of [
  {
    title:
      "Check a HEIC scan, review each GIF view and reopen its exact source",
    group: "camera",
    files: ["heic", "gif"],
  },
  {
    title: "Open the P1 screenshot in the first slide after approval",
    group: "visual",
    files: ["pptx"],
  },
  {
    title: "Check the visible part of the P1 picture in an OpenDocument slide",
    group: "visualodp",
    files: ["odp"],
  },
  {
    title:
      "Verify the cited region from the current edit of a binary PowerPoint slide",
    group: "visualppt",
    files: ["ppt"],
  },
  {
    title:
      "Recover the visible pixels from a Keynote picture and hide a foreground mask",
    group: "visualkey",
    files: ["key"],
  },
  {
    title: "Verify an inline Word picture and preserve its logical part",
    group: "visualdocx",
    files: ["docx"],
  },
  {
    title: "Verify an inline Writer picture and preserve its logical part",
    group: "visualodt",
    files: ["odt"],
  },
  {
    title: "Verify an inline RTF picture with a cropped margin",
    group: "visualrtf",
    files: ["rtf"],
  },
  {
    title: "Verify an inline DOC picture with a cropped margin",
    group: "visualdoc",
    files: ["doc"],
  },
  {
    title: "Verify an inline Pages screenshot and its original region",
    group: "visualpages",
    files: ["pages"],
  },
] as const)
  test(scenario.title, async ({ page, request }, info) => {
    test.setTimeout(100000);
    page.setDefaultTimeout(7500);
    const mobile = info.project.name.endsWith("mobile");
    const t = info.project.name.startsWith("fr") ? fr : en;
    const domain =
      info.project.name + "." + scenario.group + ".atlas.example.com";
    const label = (name: string) => page.getByLabel(name, { exact: true });
    const button = (name: string) =>
      page.getByRole("button", { name, exact: true });
    const dialog = page.getByRole("dialog");
    const image = page.getByAltText(t.reviewVisual);
    async function nav(name: string) {
      if (mobile) await button(t.menu).click();
      await button(name).click();
    }
    async function login(name: string) {
      await label(t.email).fill(name + "@" + domain);
      await label(t.password).fill(process.env.TEST_PASSWORD ?? "");
      await button(t.connect).click();
      await expect(
        page.getByRole("heading", { name: t.assistant, exact: true }),
      ).toBeVisible();
    }
    async function visual() {
      await expect(image).toBeVisible();
      await expect
        .poll(() =>
          image.evaluate(
            (el) => el instanceof HTMLImageElement && el.naturalWidth > 0,
          ),
        )
        .toBe(true);
      return image.getAttribute("src");
    }
    async function screen(name: string) {
      await page.evaluate(() => document.fonts.ready);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
      if (await dialog.count())
        expect(
          await dialog
            .last()
            .evaluate((el) => el.scrollWidth <= el.clientWidth),
        ).toBe(true);
      if (process.env.CAPTURE)
        await page.screenshot({
          path: "public/guide/" + name + "-" + info.project.name + ".png",
          animations: "disabled",
        });
    }
    await page.goto("/");
    const owner = await (
      await request.post("/api/v1/session", {
        data: {
          email: "camille@" + domain,
          password: process.env.TEST_PASSWORD,
        },
      })
    ).json();
    const org = "/api/v1/organizations/" + owner.selected;
    const headers = { "X-CSRF-Token": owner.csrf };
    expect(
      (
        await request.put(org + "/capture", {
          headers,
          data: { validation: "scans", languages: "fr+en" },
        })
      ).ok(),
    ).toBe(true);
    await login("lea");
    const user = await (await page.request.get("/api/v1/session")).json();
    let privateRegion = "";
    for (const [index, kind] of scenario.files.entries()) {
      const word =
        kind === "docx" ||
        kind === "odt" ||
        kind === "rtf" ||
        kind === "doc" ||
        kind === "pages";
      const source = word
        ? "Support Atlas · " + t.illustration + " 1 · " + t.logicalPart + " 2"
        : t.slide + " 1 · " + t.slideBlock + " 2";
      const shared = kind !== "heic";
      const office = kind !== "heic" && kind !== "gif";
      const capture = (kind === "pptx" ? "slide" : kind) + "-capture";
      const title = "Atlas · " + kind.toUpperCase();
      await nav(t.documents);
      await button(t.import).press("Enter");
      await label(t.audience).selectOption({ label: t.team + " · API" });
      await label(t.files).setInputFiles({
        name: title + "." + kind,
        mimeType: {
          rtf: "application/rtf",
          doc: "application/msword",
          pages: "application/vnd.apple.pages",
          docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
          odt: "application/vnd.oasis.opendocument.text",
          ppt: "application/vnd.ms-powerpoint",
          odp: "application/vnd.oasis.opendocument.presentation",
          pptx: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
          key: "application/vnd.apple.keynote",
          gif: "image/gif",
          heic: "image/heic",
        }[kind],
        buffer: readFileSync(
          process.env.FILES_DIR +
            (office
              ? "/capture." + kind
              : kind === "gif"
                ? "/shift.gif"
                : "/notice.heic"),
        ),
      });
      if (!shared)
        await dialog
          .getByRole("checkbox", { name: t.previewOnly })
          .press("Space");
      const send = dialog.getByRole("button", { name: t.import, exact: true });
      await expect(send).toBeEnabled();
      await send.press("Enter");
      await expect(dialog).toHaveCount(0);
      await button(t.reviewOpen + " · " + title).press("Enter", {
        timeout: 24000,
      });
      if (shared) await label(t.reviewJump).selectOption(word ? "3" : "2");
      await expect(label(t.reviewText)).toHaveValue("P1 sous 15 minutes");
      if (mobile) await button(t.reviewOriginal).press("Enter");
      const original = await visual();
      if (!original) throw new Error("Missing scan region");
      expect(original).toMatch(
        word ? /regions\/3$/ : shared ? /regions\/2$/ : /regions\/1$/,
      );
      expect((await request.get(original)).status()).toBe(404);
      if (!shared) await screen("heif-review");
      if (office) {
        await expect(dialog).toContainText(source);
        await screen(capture + "-review");
        await button(word ? t.readPictures : t.readAgain).press("Enter");
        const choices = page.locator(".rereadPages");
        await expect(choices.getByRole("checkbox")).toHaveCount(1);
        await expect(
          choices.getByRole("checkbox", {
            name: word ? t.logicalPart + " 2" : t.slide + " 1",
            exact: true,
          }),
        ).toBeFocused();
        await page.keyboard.press("Escape");
        await expect(button(word ? t.readPictures : t.readAgain)).toBeFocused();
      }
      await button(t.reviewApprove).press("Enter");
      await expect(dialog).toContainText(t.reviewQuestion);
      await button(t.reviewApprove).press("Enter");
      await expect(page.locator(".docRow .green")).toHaveCount(index + 1, {
        timeout: 16000,
      });
      expect((await page.request.get(original)).status()).toBe(
        shared ? 200 : 404,
      );
      await label(t.pickFile + " · " + title).check();
      await button(t.askFrom).press("Enter");
      await expect(button(t.chooseDocuments + " (1)")).toBeVisible();
      await label(t.question).fill(
        t === fr ? "Quel délai pour P1 ?" : "P1 response time?",
      );
      await label(t.question).press("Enter");
      await expect(page.locator(".answer").last()).toContainText("15 minutes", {
        timeout: 15000,
      });
      await button(t.seeSource + " 1")
        .last()
        .press("Enter");
      await expect(dialog).toContainText(title);
      await expect(dialog).toContainText(
        office ? source : t.page + (shared ? " 3" : " 1"),
      );
      await expect(dialog.locator("blockquote")).toHaveText(
        "P1 sous 15 minutes",
      );
      await expect(dialog).not.toContainText(/MASKED|SECRET|777|888|999/);
      if (shared) {
        expect(await visual()).toBe(original);
        await screen(office ? capture + "-source" : "gif-source");
        privateRegion = original;
      } else {
        await expect(image).toHaveCount(0);
        await expect(dialog.getByRole("link")).toHaveCount(0);
        await page.keyboard.press("Escape");
      }
    }
    expect(
      (
        await request.put(org + "/members/" + user.id, {
          data: { role: "member", teams: [], grants: {}, active: true },
          headers,
        })
      ).ok(),
    ).toBe(true);
    expect((await page.request.get(privateRegion)).status()).toBe(404);
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    await expect(image).toHaveCount(0);
    await expect(page.locator("blockquote")).toHaveCount(0);
  });
