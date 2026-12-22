import { expect, test } from "vitest";
import { categoryOptions } from "./servicenow-categories";
test("show only categories with a complete acyclic path to this base", () => {
  expect(
    categoryOptions(
      [
        { id: "vpn", parent: "it", label: "VPN" },
        { id: "it", parent: "base", label: "IT" },
        { id: "same", parent: "other", label: "VPN" },
        { id: "x", parent: "y", label: "X" },
        { id: "y", parent: "x", label: "Y" },
        { id: "unknown", label: "Unknown" },
      ],
      "base",
    ),
  ).toEqual([
    { id: "vpn", label: "IT / VPN" },
    { id: "it", label: "IT" },
  ]);
});
