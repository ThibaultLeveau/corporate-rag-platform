import { expect, type Page } from "@playwright/test";

export async function showContents(page: Page) {
  const toggle = page.locator(".bookToggle");
  await toggle.waitFor({ state: "attached" });
  if (
    (await toggle.isVisible()) &&
    (await toggle.getAttribute("aria-expanded")) === "false"
  )
    await toggle.press("Enter");
}

export async function chooseSection(page: Page, id: string) {
  await showContents(page);
  const link = page.locator('aside nav a[href="#' + id + '"]');
  const section = page
    .locator("aside details")
    .filter({ has: page.locator('a[href="#' + id + '"]') });
  if (!(await link.isVisible()))
    await section.locator("summary").press("Enter");
  await expect(link).toBeVisible();
  await link.click();
  await expect(page.locator("article")).toHaveAttribute("id", id);
  await expect(page.locator("article h1")).toBeFocused();
}
