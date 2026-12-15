import { test, expect } from "vitest";
import { changedLines } from "./article-changes";

test("Show only affected lines with Unicode positions and adjacent marks", () => {
  expect(
    changedLines("🔔\n15 min\nStable\nA\nB", [
      { start: 2, end: 4 },
      { start: 5, end: 8 },
      { start: 16, end: 19 },
    ]),
  ).toEqual([
    {
      number: 2,
      last: 2,
      text: "15 min\n",
      changes: [
        { start: 0, end: 2 },
        { start: 3, end: 6 },
      ],
    },
    { number: 4, last: 5, text: "A\nB", changes: [{ start: 0, end: 3 }] },
  ]);
});
test("The last newline and a single long change stay bounded", () => {
  expect(changedLines("a\n", [{ start: 1, end: 2 }])).toEqual([
    { number: 1, last: 1, text: "a\n", changes: [{ start: 1, end: 2 }] },
  ]);
  const text = "X\n".repeat(56000);
  expect(changedLines(text, [{ start: 0, end: text.length }])).toHaveLength(1);
  expect(changedLines(text, [])).toEqual([]);
});
