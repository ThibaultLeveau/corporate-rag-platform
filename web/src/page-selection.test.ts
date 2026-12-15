import { test, expect } from "vitest";
import { maximumSelection, pageSelection } from "./page-selection";

const page = Array.from({ length: 20 }, (_, i) => String(i));

test("checking and unchecking a page preserves previous pages in order", () => {
  const mixed = pageSelection(["other", "7", "2"], page);
  expect(mixed.partial).toBe(true);
  expect(mixed.next.slice(0, 4)).toEqual(["other", "7", "2", "0"]);
  expect(mixed.next).toHaveLength(21);
  const same = pageSelection(mixed.next, page);
  expect(same.checked).toBe(true);
  expect(same.partial).toBe(false);
  expect(same.next).toEqual(["other"]);
});

test("a full page must fit without dropping existing choices or taking a subset", () => {
  const first = Array.from(
    { length: maximumSelection - page.length },
    (_, i) => "doc" + i,
  );
  expect(pageSelection(first, page).exceeds).toBe(false);
  expect(pageSelection([...first, "one more"], page).exceeds).toBe(true);
  const full = pageSelection(first, page).next;
  expect(pageSelection(full, page).next).toEqual(first);
  expect(pageSelection(full, ["1", "other"]).exceeds).toBe(true);
});
