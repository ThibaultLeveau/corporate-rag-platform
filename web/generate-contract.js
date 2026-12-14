import { readFile, writeFile } from "node:fs/promises";
import openapiTS, { astToString, COMMENT_HEADER } from "openapi-typescript";
import ts from "typescript";

// The TS CLI otherwise maps binary payloads to strings. Preserve Blob as
// the request type so the client never serializes a file slice as JSON.
const spec = JSON.parse(
  await readFile(new URL("../openapi.json", import.meta.url), "utf8"),
);
const formats =
  spec.paths["/api/v1/organizations/{org_id}/ingestion/capabilities"].get[
    "x-document-formats"
  ];
if (!Array.isArray(formats) || !formats.length)
  throw Error("Missing file registry");
const archives =
  spec.paths["/api/v1/organizations/{org_id}/ingestion/capabilities"].get[
    "x-archive-formats"
  ];
if (!Array.isArray(archives) || !archives.length)
  throw Error("Missing archive registry");
const refused =
  spec.paths["/api/v1/organizations/{org_id}/ingestion/capabilities"].get[
    "x-refused-extensions"
  ];
if (!Array.isArray(refused)) throw Error("Missing file refusals");
const ast = await openapiTS(spec, {
  transform(schema) {
    if (schema.type === "string" && schema.format === "binary")
      return ts.factory.createTypeReferenceNode("Blob");
  },
});
await writeFile(
  new URL("src/contract.ts", import.meta.url),
  COMMENT_HEADER +
    astToString(ast) +
    "\nexport const documentFormats = " +
    JSON.stringify(formats) +
    ' as const satisfies readonly components["schemas"]["FormatRule"][];\n' +
    "export const archiveExtensions: readonly string[]=" +
    JSON.stringify(archives.flatMap((rule) => rule.extensions)) +
    ";\n" +
    "export const refusedExtensions: readonly string[]=" +
    JSON.stringify(refused) +
    ";\n",
);
