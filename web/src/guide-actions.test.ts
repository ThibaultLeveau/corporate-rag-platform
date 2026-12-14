import { resolve } from "node:path";
import ts from "typescript";
import { expect, test } from "vitest";
import { fr, en } from "./i18n";
import { interactions, interfaceLabel, replay } from "./guide-actions";
import operations from "./reference.json";

test("Every OpenAPI operation maps to current labels or an explicit API-only action", () => {
  expect(Object.keys(interactions).sort()).toEqual(
    operations.map((op) => op.id).sort(),
  );
  expect(new Set(operations.map((op) => op.operationId)).size).toBe(
    operations.length,
  );
  for (const op of operations) {
    expect(op.operationId.startsWith(op.id + "_api_v1_")).toBe(true);
    for (const t of [fr, en]) {
      const row = interfaceLabel(op, t);
      if (row.mode !== "api") {
        expect(row.area).toBeTruthy();
        expect(row.labels.length).toBeGreaterThan(0);
        expect(row.labels.every(Boolean)).toBe(true);
      }
    }
    const header = op.inputs.find((field) => field.name === "Idempotency-Key");
    if (op.id === "create_import" || op.id === "import_zip")
      expect(replay(op)).toBe("either");
    else if (header)
      expect(replay(op)).toBe(header.required ? "required" : "optional");
    if (op.route.startsWith("GET ")) expect(replay(op)).toBe("read");
  }
});

test("UI entries refer to routes actually called from application code", () => {
  const base = resolve("src");
  const config = ts.readConfigFile(resolve("tsconfig.json"), ts.sys.readFile);
  const { options, fileNames } = ts.parseJsonConfigFileContent(
    config.config,
    ts.sys,
    process.cwd(),
  );
  const production = (path: string) =>
    path.startsWith(base + "/") && !path.includes(".test.");
  const program = ts.createProgram(fileNames.filter(production), options);
  const checker = program.getTypeChecker();
  const routes = new Set<string>();
  // Resolve path constants and unions as well as direct string literals.
  function visit(node: ts.Node) {
    if (
      ts.isCallExpression(node) &&
      ts.isPropertyAccessExpression(node.expression) &&
      node.expression.expression.getText() === "api" &&
      node.expression.name.text !== "use"
    ) {
      const arg = node.arguments[0];
      if (!arg) throw Error("Missing API path");
      const type = checker.getTypeAtLocation(arg);
      for (const path of type.isUnion() ? type.types : [type]) {
        if (!path.isStringLiteral())
          throw Error("Non-literal API route: " + arg.getText());
        routes.add(node.expression.name.text + " " + path.value);
      }
    }
    if (
      ts.isCallExpression(node) &&
      ts.isIdentifier(node.expression) &&
      node.expression.text === "fetch"
    ) {
      const path = node.arguments[0];
      if (path && ts.isStringLiteral(path)) routes.add("GET " + path.text);
    }
    ts.forEachChild(node, visit);
  }
  for (const file of program.getSourceFiles())
    if (production(file.fileName) && !file.fileName.endsWith("/contract.ts"))
      visit(file);
  // These reads are native image elements, not fetch calls.
  const images = [
    "recognition_original",
    "correction_region",
    "show_region",
    "draft_illustration",
    "review_illustration",
    "article_illustration",
  ];
  for (const id of images) expect(interactions[id]?.mode).toBe("automatic");
  const documented = operations.filter(
    (op) => interactions[op.id]?.mode !== "api" && !images.includes(op.id),
  );
  expect([...routes].sort()).toEqual(documented.map((op) => op.route).sort());
});
