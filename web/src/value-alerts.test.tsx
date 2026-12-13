import { test, expect } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { en, fr, Language } from "./i18n";
import { ValueAlerts, ValueLinks } from "./value-alerts";

test("word offsets use code points and extracted text is escaped", () => {
  const value = "📄 15 <x>15";
  for (const lang of ["fr", "en"] as const) {
    const t = lang === "fr" ? fr : en;
    const html = renderToStaticMarkup(
      <Language.Provider value={lang}>
        <ValueLinks
          values={[{ start: 5, end: 10, confidence: 17, kind: "reference" }]}
          body={value}
          select={() => {}}
        />
        <ValueAlerts
          alerts={[
            { page: 3, position: 2, confidence: 17 },
            { page: 1, position: 1, confidence: 71 },
          ]}
          position={1}
          locked
          choose={() => {}}
        />
      </Language.Provider>,
    );
    expect(html).toContain("&lt;x&gt;15");
    expect(html).not.toContain("<x>");
    expect(html).toContain(t.valueReference);
    expect(html).toContain(t.valueJump);
    expect(html).toContain("disabled");
    expect(html.indexOf(t.page + " 3")).toBeLessThan(
      html.indexOf(t.page + " 1"),
    );
  }
});
