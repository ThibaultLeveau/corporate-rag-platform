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
