import { readFileSync } from "node:fs";
import { acceptFiles, extension } from "./formats";
import { test, expect } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { Answer } from "./assistant";
import { scopeOf, scopeKey, Passage } from "./knowledge";
import { Language } from "./i18n";
test("scope round trips without widening and passages remain plain text", () => {
  for (const id of ["", "b1", "t2"]) expect(scopeKey(scopeOf(id))).toEqual(id);
  const markup = renderToStaticMarkup(
    <Language.Provider value="en">
      <Passage
        value={{
          page: 2,
          id: "a",
          section: null,
          title: "PDF",
          version: 1,
          body: "<script>unsafe</script>",
          document_id: "x",
        }}
      />
      <Answer
        turn={{
          id: "b",
          question: "P1",
          answer: "<img> [1] [9]",
          citations: ["a"],
          abstained: false,
        }}
        open={() => {}}
      />
    </Language.Provider>,
  );
  expect(markup).toContain("Page 2");
  expect(markup).not.toContain("<img>");
  expect(markup).not.toContain("<script>");
  expect(markup.match(/<button/g)).toHaveLength(1);
  expect(markup).toContain("Open source 1");
});

test("accepted files follow OpenAPI and structured evidence stays inert", () => {
  const contract = JSON.parse(readFileSync("../openapi.json", "utf8"));
  expect(
    acceptFiles
      .split(",")
      .map((ext) => ext.slice(1))
      .sort(),
  ).toEqual(contract.components.schemas.Upload.properties.format.enum.sort());
  expect(extension("report.V2.XLSX")).toBe("xlsx");
  expect(extension("xlsx")).toBeUndefined();
  expect(extension("report.docm")).toBeUndefined();
  const common = {
    id: "p",
    document_id: "x",
    version: 1,
    body: "test",
    title: "A",
    page: null,
    section: null,
  };
  const markup = renderToStaticMarkup(
    <Language.Provider value="en">
      <Passage
        value={{
          ...common,
          location: {
            kind: "cell",
            sheet: "<img>",
            address: "C7",
            heading: "<svg>",
            label: "Atlas",
            value: "<script>alert(1)</script>",
          },
        }}
      />
      <Passage
        value={{ ...common, location: { kind: "lines", start: 42, end: 48 } }}
      />
      <Passage value={{ ...common, location: { kind: "slide", number: 3 } }} />
    </Language.Provider>,
  );
  expect(markup).toContain("Cell C7");
  expect(markup).toContain("Lines 42–48");
  expect(markup).toContain("Slide 3");
  expect(markup).not.toMatch(/<(script|img|svg)>/);
});
