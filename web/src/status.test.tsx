import { expect, test } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { Status, browserLocale, en, fr } from "./status";
test("catalogues and fallback", () => {
  expect(Object.keys(fr).sort()).toEqual(Object.keys(en).sort());
  expect(browserLocale("en-GB")).toBe("en");
  expect(browserLocale("it")).toBe("fr");
  expect(renderToStaticMarkup(<Status lang="fr" page="/status" />)).toContain(
    fr.pending,
  );
});
