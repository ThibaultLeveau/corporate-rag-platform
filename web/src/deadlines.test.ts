import { test, expect } from "vitest";
import { asInput, instant } from "./deadlines";

test("Review dates remain unambiguous through both daylight saving transitions", () => {
  expect(instant("2030-03-31T02:30", null)).toBe("2030-03-31T02:30:00.000Z");
  expect(instant("2030-10-27T02:30", null)).toBe("2030-10-27T02:30:00.000Z");
  expect(asInput("2030-03-31T04:30:00+02:00")).toBe("2030-03-31T02:30:00");
});
test("Changing the owner preserves the exact original deadline, clearing is explicit", () => {
  const value = "2032-05-01T04:01:29.183529+02:00";
  expect(instant(asInput(value), value)).toBe(value);
  expect(instant("", value)).toBeNull();
  expect(instant("12345-04-04T00:00", value)).toBe("12345-04-04T00:00");
});
