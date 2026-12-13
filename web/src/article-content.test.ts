import { test, expect } from "vitest";
import { coordinates } from "./article-target";
import { mediaURL, safeHref, safeMarkdown } from "./article-content";
test("content can reference only an image inside its own draft or edition", () => {
  const base = "/current",
    digest = "a".repeat(64);
  expect(mediaURL(base, "media/" + digest)).toBe("/current/images/" + digest);
  for (const src of [
    null,
    7,
    "../media/" + digest,
    "MEDIA/" + digest,
    "//example.com",
    "data:image/png;base64,abc",
    "media/" + digest + "?path=other",
    "media/" + digest + "/more",
  ]) {
    expect(mediaURL(base, src)).toBeUndefined();
  }
});
test("raw HTML never reaches the editor DOM parser and links require HTTPS without credentials", () => {
  expect(
    safeMarkdown('<img src="https://example.com"><svg onload=alert(1)>'),
  ).not.toContain("<");
  expect(safeMarkdown("one<br>two")).toBe("one<br>two");
  for (const href of [
    "javascript:alert(1)",
    "https://user:token@example.com",
    "http://example.com",
    "//example.com",
    "https://",
    "https://example.com/n\network",
    "https://example.com\\host",
    "file:///tmp/other",
  ]) {
    expect(safeHref(href)).toBe(false);
  }
  expect(safeHref("https://example.com/atlas/équipe?test=1#about")).toBe(true);
});

test("translate article table addresses to zero-based row and column", () => {
  expect(coordinates("D12")).toEqual({ row: 11, column: 3 });
  expect(coordinates("AB8")).toEqual({ row: 7, column: 27 });
  expect(coordinates("A0")).toBeUndefined();
  expect(coordinates("1!D12")).toBeUndefined();
});
