import { expect, test } from "vitest";
import { split } from "./evaluations";
import { parseSet } from "./evaluation-file";
test("Every selectable size has valid defaults including the 200-question sample", () => {
  for (let size = 1; size <= 500; size++) {
    const plan = split(size);
    const { total, ...counts } = plan;
    expect(Object.values(counts).reduce((a, b) => a + b, 0)).toBe(total);
    expect(total).toBe(size);
    expect(
      Object.values(counts).every((n) => Number.isInteger(n) && n >= 0),
    ).toBe(true);
  }
  expect(split(200)).toEqual({
    total: 200,
    direct: 50,
    multi: 50,
    reasoning: 50,
    abstention: 50,
  });
});
test("A malformed set never reaches the API client", () => {
  for (const raw of [
    "null",
    "[",
    JSON.stringify({
      title: "Atlas",
      language: "fr",
      documents: {},
      questions: [{ id: "A" }],
    }),
  ])
    expect(() => parseSet(raw)).toThrow("evBadFile");
});
