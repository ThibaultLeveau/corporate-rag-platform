import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";

// Compare the tests discovered by Playwright, including every generated case.
function inventory(group) {
  const output = execFileSync("npm", ["run", "e2e", "--", "--list"], {
    cwd: import.meta.dirname,
    env: { ...process.env, RAG_BROWSER_GROUP: group, FORCE_COLOR: "0" },
    encoding: "utf8",
    timeout: 60000,
  });
  const tests = output.split(/\r?\n/).filter((line) => line.startsWith("  ["));
  assert(tests.length > 0, `Empty browser group ${group}`);
  return tests.sort();
}

const all = inventory("all");
for (const project of ["fr-mobile", "fr-desktop", "en-mobile", "en-desktop"]) {
  assert(
    all.some((test) => test.startsWith(`  [${project}]`)),
    project,
  );
}
assert.equal(new Set(all).size, all.length);
const jobs = ["core", "formats", "examples", "browsers"];
assert.deepEqual(jobs.flatMap(inventory).sort(), all);
console.log(`Verified ${all.length} browser tests across all four jobs`);
