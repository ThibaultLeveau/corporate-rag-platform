// Generate only from the released JSON. Never execute old application code.
import { execFileSync } from "node:child_process";
import { copyFile, mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import openapiTS, { astToString } from "openapi-typescript";

const revision = "dd68192247b986197e18221edb157b23ea82455b";
const schema = JSON.parse(
  execFileSync("git", ["show", revision + ":openapi.json"], {
    encoding: "utf8",
    timeout: 10000,
  }),
);
await mkdir(".local", { recursive: true });
const dir = await mkdtemp(".local/client-");
try {
  await writeFile(dir + "/schema.ts", astToString(await openapiTS(schema)));
  await copyFile("compat/consumer.ts", dir + "/consumer.ts");
  execFileSync(
    "node_modules/.bin/tsc",
    [
      "--strict",
      "--noUncheckedIndexedAccess",
      "--skipLibCheck",
      "--module",
      "nodenext",
      "--target",
      "es2022",
      "--types",
      "node",
      dir + "/consumer.ts",
    ],
    { stdio: "inherit", timeout: 45000 },
  );
  if (!process.argv.includes("--compile-only"))
    execFileSync(process.execPath, [dir + "/consumer.js"], {
      stdio: "inherit",
      timeout: 75000,
    });
} finally {
  await rm(dir, { recursive: true, force: true });
}
