import { writeFile } from "node:fs/promises";
import openapiTS, { astToString, COMMENT_HEADER } from "openapi-typescript";
import ts from "typescript";

// The TS CLI otherwise maps binary payloads to strings. Preserve Blob as
// the request type so the client never serializes a file slice as JSON.
const ast = await openapiTS(new URL("../openapi.json", import.meta.url), {
  transform(schema) {
    if (schema.type === "string" && schema.format === "binary")
      return ts.factory.createTypeReferenceNode("Blob");
  },
});
await writeFile(
  new URL("src/contract.ts", import.meta.url),
  COMMENT_HEADER + astToString(ast),
);
