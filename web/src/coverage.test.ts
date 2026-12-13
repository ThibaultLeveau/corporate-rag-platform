import { expect, test } from "vitest";
import { pageRanges } from "./coverage";

test("group adjacent physical page numbers without including blank gaps", () => {
  expect(pageRanges([1, 2, 3, 7, 9, 10, 300], String)).toBe(
    "1–3, 7, 9–10, 300",
  );
  expect(pageRanges([], String)).toBe("");
});
