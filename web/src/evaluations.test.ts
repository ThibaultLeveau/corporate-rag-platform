import { expect, test } from "vitest";
import { split } from "./evaluations";
import { parseSet } from "./evaluation-file";
test("Every selectable size has valid defaults including the 200-question sample", () => {
  for (let size = 1; size <= 500; size++) {
    const plan = split(size);
    expect(plan.retrieval + plan.retrieval_reasoning + plan.abstention).toBe(
      size,
    );
    expect(Math.min(...Object.values(plan))).toBeGreaterThanOrEqual(0);
  }
  expect(split(200)).toEqual({
    total: 200,
    retrieval: 80,
    retrieval_reasoning: 80,
    abstention: 40,
    complex: 100,
    multi: 80,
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
