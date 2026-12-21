import { test, expect } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { readFileSync, existsSync } from "node:fs";
import { fr, en, Language } from "./i18n";
import { fr as tasks, en as english } from "./tasks";
import operations from "./reference.json";
import { topics } from "./guides";
import { paths, helpChapters } from "./help";
import { referenceText } from "./guide-reference";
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

test("each acceptance workflow refers to matching live guides and test files", () => {
  function links(lang: "fr" | "en") {
    const file = readFileSync(
      "../docs/validation/acceptance-" + lang + ".md",
      "utf8",
    );
    const rows = file.split(/^## \d+\. /m).slice(1);
    expect(rows).toHaveLength(12);
    return rows.map((row) => {
      const help = [...row.matchAll(/\/aide\?lang=(fr|en)#([a-z-]+)/g)];
      const api = [...row.matchAll(/\/docs\/api\?lang=(fr|en)#([a-z_]+)/g)];
      expect(help.length).toBeGreaterThan(0);
      expect(api.length).toBeGreaterThan(0);
      for (const match of help) {
        expect(match[1]).toBe(lang);
        expect(tasks.some((task) => task.id === match[2])).toBe(true);
      }
      for (const match of api) {
        expect(match[1]).toBe(lang);
        expect(operations.some((op) => op.id === match[2])).toBe(true);
      }
      const paths = [
        ...row.matchAll(/\(\.\.\/\.\.\/((?:web\/)?tests\/[a-z_.]+)\)/g),
      ].map((match) => match[1]);
      expect(paths.some((path) => path?.startsWith("tests/"))).toBe(true);
      expect(paths.some((path) => path?.startsWith("web/tests/"))).toBe(true);
      if (api.some((match) => match[2] === "compare_publication")) {
        expect(paths).toContain("tests/test_article_publication_diff.py");
        expect(paths).toContain("tests/test_articles.py");
        expect(paths).toContain("web/tests/articles.spec.ts");
      }
      for (const path of paths) expect(existsSync("../" + path)).toBe(true);
      return [
        help.map((match) => match[2]),
        api.map((match) => match[2]),
        ...paths,
      ];
    });
  }
  expect(links("en")).toEqual(links("fr"));
});

test("V2 release criteria link to live evidence in both languages", () => {
  const criteria = [
    "visibility",
    "folder",
    "transfer",
    "mixed-pdf",
    "spreadsheet",
    "article",
    "tail",
    "resume",
    "revocation",
    "limits",
    "checks",
    "restore",
  ];
  function evidence(lang: "fr" | "en") {
    const suffix = "-" + lang + ".md";
    const dir = "../docs/validation/";
    const read = (name: string) => readFileSync(dir + name + suffix, "utf8");
    const matrix = read("v2");
    const previous = read("acceptance");
    const readme = readFileSync("../README.md", "utf8");
    expect(previous).toContain("(v2" + suffix + ")");
    expect(readme).toContain("(docs/validation/v2" + suffix + ")");
    for (const id of [
      "mail-attachment",
      "outlook-attachment",
      "mailbox-source",
    ]) {
      expect(previous).toContain("/aide?lang=" + lang + "#" + id);
    }
    expect(previous).toContain("(../../tests/test_mail_parts.py)");
    const anchors = [...matrix.matchAll(/^<a id="([a-z-]+)"><\/a>$/gm)].map(
      (m) => m[1],
    );
    expect(anchors).toEqual(criteria);
    const cases = matrix.split(/^<a id="[a-z-]+"><\/a>$/m).slice(1);
    expect(cases).toHaveLength(criteria.length);
    const local = (section: string) =>
      [...section.matchAll(/\]\(([^)]+)\)/g)].map(([, target]) => {
        expect(target).toBeTruthy();
        if (!target) throw new Error("Missing file");
        const [file, fragment] = target.split("#");
        if (!file || file.includes(":"))
          throw new Error("Expected a repository link");
        expect(existsSync(dir + file), target).toBe(true);
        if (file.endsWith(".md") && !file.endsWith("README.md"))
          expect(file.endsWith(suffix)).toBe(true);
        if (fragment) {
          expect(readFileSync(dir + file, "utf8")).toContain(
            'id="' + fragment + '"',
          );
        }
        return file.replace(suffix, ".md");
      });
    const files = local(matrix);
    for (const file of [
      "format-evidence",
      "reference-search",
      "binary-imports",
      "scan-adjustments",
    ]) {
      expect(files).toContain(file + ".md");
    }
    const rows = cases.map((row, i) => {
      expect(row.trimStart().startsWith("## " + (i + 1) + ". ")).toBe(true);
      const urls = [
        ...row.matchAll(/`\/(aide|docs\/api)\?lang=(fr|en)#([a-z0-9_-]+)`/g),
      ];
      for (const route of ["aide", "docs/api"]) {
        const ids =
          route === "aide"
            ? tasks.map((t) => t.id)
            : operations.map((op) => op.id);
        const matching = urls.filter((m) => m[1] === route);
        expect(matching.length).toBeGreaterThan(0);
        for (const [, , locale, id] of matching) {
          expect(locale).toBe(lang);
          expect(ids).toContain(id);
        }
      }
      const paths = local(row);
      expect(paths.some((path) => path.startsWith("../../tests/"))).toBe(true);
      return urls.map((match) => match[3]);
    });
    return { files, rows, commands: matrix.match(/`make [a-z-]+`/g) };
  }
  expect(evidence("fr")).toEqual(evidence("en"));
});

test("the evaluation guides cover all owner and operator actions", () => {
  const endpoints = operations.filter((op) =>
    op.route.includes("/evaluations"),
  );
  expect(endpoints).toHaveLength(10);
  for (const op of endpoints) expect(op.role).toBe("owner_or_operator");
  for (const lang of ["fr", "en"] as const) {
    const topic = topics(lang).find((item) => item.id === "guide-evaluations");
    expect(topic?.links).toEqual(endpoints.map((op) => op.id));
    const help = (lang === "fr" ? tasks : english).filter((task) =>
      task.id.startsWith("evaluation-"),
    );
    expect(help.map((task) => task.id)).toEqual([
      "evaluation-access",
      "evaluation-create",
      "evaluation-score",
      "evaluation-metrics",
    ]);
    for (const task of help) expect(task.role).toBe("owner_or_operator");
  }
});

test("API topics use stable anchors and link to documented operations in both languages", () => {
  const keys = (lang: "fr" | "en") =>
    topics(lang).map(({ id, sections, links }) => [id, sections.length, links]);
  expect(keys("fr")).toEqual(keys("en"));
  expect(Object.keys(referenceText.fr)).toEqual(Object.keys(referenceText.en));
  const groups = Object.keys(referenceText.fr.operationGroups);
  expect(groups).toEqual(Object.keys(referenceText.en.operationGroups));
  const ids = new Set(operations.map((item) => item.id));
  for (const id of groups) expect(ids.has(id)).toBe(true);
  const languages: ("fr" | "en")[] = ["fr", "en"];
  for (const lang of languages) {
    const anchors = new Set(ids);
    expect(new Set(topics(lang).flatMap((topic) => topic.links))).toEqual(ids);
    for (const topic of topics(lang)) {
      expect(anchors.has(topic.id)).toBe(false);
      anchors.add(topic.id);
      expect(topic.title).toBeTruthy();
      for (const to of topic.links) expect(ids.has(to)).toBe(true);
      for (const section of topic.sections)
        expect(section.text.every(Boolean)).toBe(true);
    }
  }
});

test("The transfer example can be found and run from both API guides", () => {
  for (const lang of ["fr", "en"] as const) {
    const topic = topics(lang).find(
      (item) => item.id === "guide-transfer-python",
    );
    expect(topic?.sections[0]?.code).toBe("make example-transfer");
    expect(topic?.links).toEqual(
      expect.arrayContaining([
        "read_upload",
        "import_report_json",
        "show_region",
        "get_citation",
        "cited_row",
      ]),
    );
    for (const size of ["mobile", "desktop"])
      expect(
        existsSync(
          "../docs/validation/transfer-python-" + lang + "-" + size + ".png",
        ),
      ).toBe(true);
  }
  expect(readFileSync("../scripts/test.sh", "utf8")).toContain(
    "python -m examples.transfer",
  );
});

test("Both article walkthroughs cover conflict recovery, citation and revocation", () => {
  for (const lang of ["fr", "en"] as const) {
    const topic = topics(lang).find(
      (item) => item.id === "guide-article-python",
    );
    expect(topic?.sections[0]?.code).toBe("make example-article");
    expect(topic?.links).toEqual(
      expect.arrayContaining([
        "compare_draft",
        "compare_publication",
        "compare_versions",
        "publish_article",
        "get_citation",
        "update_member",
      ]),
    );
    for (const size of ["mobile", "desktop"])
      expect(
        existsSync(
          "../docs/validation/article-python-" + lang + "-" + size + ".png",
        ),
      ).toBe(true);
  }
  expect(readFileSync("../scripts/test.sh", "utf8")).toContain(
    "python -m examples.article",
  );
});
test("Library and ingestion preserves every existing task, role and screenshot in both languages", () => {
  const keys = (lang: "fr" | "en") =>
    helpChapters(lang).map(({ id, role, ordinal, navigation, group }) => [
      Boolean(group),
      id,
      role,
      ordinal,
      navigation,
    ]);
  expect(keys("fr")).toEqual(keys("en"));
  expect(paths).toHaveLength(9);
  const proof = [
    "folders",
    "transfer",
    "import-preview",
    "import-monitor",
    "scan-review",
    "article-publication",
    "sheet-row",
    "review-queue",
    "capture-policy",
  ];
  for (const lang of ["fr", "en"] as const) {
    const procedures = lang === "fr" ? tasks : english;
    const entries = helpChapters(lang);
    expect(entries.slice(0, procedures.length).map((x) => x.id)).toEqual(
      procedures.map((t) => t.id),
    );
    expect(new Set(entries.map((x) => x.id)).size).toBe(entries.length);
    for (const [index, path] of paths.entries()) {
      const chapter = entries.find((x) => x.id === path.id);
      expect(chapter?.ordinal).toBe(index + 1);
      expect(chapter?.title).toBe(path[lang].title);
      expect(chapter?.terms).toBeTruthy();
      expect(path.steps).toContain(proof[index]);
      for (const id of path.steps) {
        const task = procedures.find((t) => t.id === id);
        const target = entries.find((x) => x.id === path.id + "/" + id);
        expect(target?.title).toBe(task?.title);
        expect(target?.role).toBe(task?.role);
        expect(target?.navigation).toBe("step");
      }
    }
  }
});
