// Remove the thumbnail and metadata from our synthetic binary Word fixture.
const { readFileSync, writeFileSync } = require("node:fs");
const { createHash } = require("node:crypto");
const { resolve } = require("node:path");
const path = resolve(process.argv[2]);
const sha = createHash("sha256").update(readFileSync(path)).digest("hex");
if (sha !== "cc015130aa8521e7f088f88898eba949ccdcbfb38df0bd129b44b7273c3a6f41")
  throw Error("Expected SheetJS CE 0.20.3 xlsx.full.min.js");
const { CFB } = require(path);
const bytes = readFileSync(process.argv[3]);
const file = CFB.read(bytes, { type: "buffer" });
for (const name of [
  "\x05SummaryInformation",
  "\x05DocumentSummaryInformation",
]) {
  if (!CFB.utils.cfb_del(file, "Root Entry/" + name))
    throw Error("Missing metadata");
}
CFB.utils.cfb_gc(file);
const result = CFB.write(file, { type: "buffer" });
const compact = CFB.read(result, { type: "buffer" });
const stem = process.argv[4];
if (!["support", "capture", "inline"].includes(stem))
  throw Error("Unknown example");
const streams = ["WordDocument", "1Table"];
if (stem !== "support") streams.push("Data");
for (const name of streams) {
  const stream = (archive) => Buffer.from(CFB.find(archive, name).content);
  if (!stream(compact).equals(stream(CFB.read(bytes, { type: "buffer" }))))
    throw Error("The document changed");
}
writeFileSync("tests/data/" + stem + ".doc", result);
