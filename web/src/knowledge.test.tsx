import { readFileSync } from "node:fs";
import { acceptFiles, extension } from "./formats";
import { test, expect } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { CheckResult } from "./probes";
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
          article: false,
          document_id: "x",
        }}
      />
      <Answer
        turn={{
          id: "b",
          mode: "fast",
          requested_mode: "auto",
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
  expect(extension("Tarifs.XLS")).toBe("xls");
  expect(extension("Tarifs.xlsm")).toBeUndefined();
  expect(extension("report.docm")).toBeUndefined();
  const common = {
    id: "p",
    article: false,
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
      <Passage
        value={{
          ...common,
          location: {
            kind: "section",
            role: "paragraph",
            heading: 1,
            path: ["Atlas"],
            block: 2,
            lines: { kind: "lines", start: 42, end: 48 },
          },
        }}
      />
      <Passage value={{ ...common, location: { kind: "slide", number: 3 } }} />
    </Language.Provider>,
  );
  expect(markup).toContain("Cell C7");
  expect(markup).toContain("Lines 42–48");
  expect(markup).toContain('<span class="sourceRange">Lines 42–48</span>');
  expect(markup).toContain("Slide 3");
  expect(markup).not.toMatch(/<(script|img|svg)>/);
});

test("a region uses a private versioned image and escapes the recognized text", () => {
  const value = {
    id: "p",
    article: false,
    document_id: "x",
    version: 2,
    position: 7,
    section: null,
    page: 3,
    body: "<script>blocked</script>",
    title: "Scan",
    location: {
      kind: "region",
      left: 0.1,
      top: 0.2,
      right: 0.8,
      bottom: 0.6,
      confidence: 65,
      rotation: 90,
      corrected: true,
    },
  } satisfies import("./client").Model["Passage"];
  const display = (illustrated: boolean) =>
    renderToStaticMarkup(
      <Language.Provider value="en">
        <Passage orgId="org" value={value} illustrated={illustrated} />
      </Language.Provider>,
    );
  expect(display(true)).toContain(
    "/api/v1/organizations/org/documents/x/versions/2/regions/7",
  );
  expect(display(true)).toContain("Page 3 · Corrected text");
  expect(display(true)).not.toContain("<script>");
  expect(display(false)).not.toContain("<img");
  expect(display(false)).toContain("Show region");
});

test("each completed check shows only its current result in the active language", () => {
  const check = {
    id: "test",
    include_subfolders: false,
    question: "private",
    document_id: "doc",
    title: "Manual",
    version: 2,
    passage_id: "p",
    reference: null,
    position: 1,
    checked: null,
  };
  for (const lang of ["fr", "en"] as const) {
    const result = renderToStaticMarkup(
      <Language.Provider value={lang}>
        <CheckResult item={{ ...check, rank: 3, state: "hit" }} />
        <CheckResult
          item={{ ...check, rank: null, state: "changed", passage_id: null }}
        />
        <CheckResult item={{ ...check, rank: null, state: "miss" }} />
        <CheckResult item={{ ...check, rank: null, state: "failed" }} />
      </Language.Provider>,
    );
    expect(result).toContain(lang === "fr" ? "Rang 3 / 5" : "Rank 3 / 5");
    expect(result).toContain(
      lang === "fr" ? "Référence à vérifier" : "Review needed",
    );
    expect(result).toContain(
      lang === "fr" ? "Hors des 5 premiers" : "Outside the top 5",
    );
    expect(result).toContain(
      lang === "fr" ? "Échec du contrôle" : "Check failed",
    );
    expect(result).not.toContain("private");
  }
});
