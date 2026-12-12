import { test, expect } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { readFileSync, existsSync } from "node:fs";
import { fr, en, Language } from "./i18n";
import { fr as tasks, en as english } from "./tasks";
import operations from "./reference.json";
import { MemberEditor } from "./editors";
import { Avatar } from "./shared";

test("bilingual catalogues, guide anchors, images and API operations", () => {
  expect(Object.keys(fr).sort()).toEqual(Object.keys(en).sort());
  expect(english.map((item) => item.id)).toEqual(tasks.map((item) => item.id));
  expect(new Set(tasks.map((item) => item.id)).size).toBe(tasks.length);
  for (const task of [...tasks, ...english]) {
    expect(Object.values(task).every(Boolean)).toBe(true);
    for (const locale of ["fr", "en"])
      for (const size of ["mobile", "desktop"]) {
        expect(
          existsSync(
            "public/guide/" + task.id + "-" + locale + "-" + size + ".png",
          ),
        ).toBe(true);
      }
  }
  expect(new Set(operations.map((op) => op.id)).size).toBe(operations.length);
  for (const op of operations)
    expect(op.fr && op.en && op.curl).toContain("curl ");
  const sections = (lang: string) =>
    readFileSync("../manual/" + lang + ".md", "utf8").match(
      /<!-- [a-z-]+ -->/g,
    );
  expect(sections("en")?.length).toBeGreaterThan(5);
  expect(sections("fr")).toEqual(sections("en"));
  const commands = (lang: string) =>
    readFileSync("../manual/" + lang + ".md", "utf8").match(
      /```sh\n[\s\S]*?\n```/g,
    );
  expect(commands("fr")?.length).toBeGreaterThanOrEqual(4);
  expect(commands("fr")).toEqual(commands("en"));
});
test("owner state cannot be changed and member text is escaped", () => {
  const org = {
    id: "a",
    language: "fr",
    name: "Atlas",
    preference: null,
    role: "owner",
    ready: false,
  } satisfies import("./client").Org;
  const person = {
    id: "x",
    name: "<script>",
    email: "user@example.com",
    role: "owner",
    active: true,
    teams: [],
    grants: { common: false },
  } satisfies import("./client").Model["Member"];
  const view = renderToStaticMarkup(
    <Language.Provider value="en">
      <MemberEditor
        org={org}
        me="x"
        directory={{
          members: [person],
          teams: [],
          branches: [],
          invitations: [],
        }}
        person={person}
        close={() => {}}
        finish={() => {}}
      />
    </Language.Provider>,
  );
  expect(view).not.toContain("<script>");
  expect(view).not.toContain('name="role"');
  expect(view).toContain("Manage access");
  expect(renderToStaticMarkup(<Avatar name="Léa Bernard" />)).toContain("LB");
});
