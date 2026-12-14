// The independent reader is installed only in a local benchmarking directory.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const Reader = require("@kenjiuno/msgreader").default;
const raw = fs.readFileSync("tests/data/support.msg");
function check() {
  const reader = new Reader(raw);
  const fields = reader.getFileData();
  assert.equal(fields.subject, "Atlas · Permanence");
  assert.equal(fields.senderName, "Léa Martin");
  assert.equal(fields.clientSubmitTime, "Tue, 17 Mar 2026 08:00:00 GMT");
  assert.equal(fields.attachments.length, 2);
  assert.deepEqual(
    fields.attachments.map((x) => x.fileName),
    ["Délais.txt", "Délais.txt"],
  );
  const lines = fields.attachments.map(
    (x) =>
      Buffer.from(reader.getAttachment(x).content).toString().split("\n")[0],
  );
  assert.deepEqual(lines, [
    "Belgique · Support P1 sous 45 minutes.",
    "France · Support P1 sous 15 minutes.",
  ]);
}
check();
const cpu = process.cpuUsage();
const times = [];
for (let i = 0; i < 250; i++) {
  const before = process.hrtime.bigint();
  check();
  times.push(Number(process.hrtime.bigint() - before) / 1000);
}
const used = process.cpuUsage(cpu);
times.sort((a, b) => a - b);
console.log(
  "msgreader",
  raw.length,
  1,
  0,
  ((times[124] + times[125]) / 2).toFixed(2),
  times[237].toFixed(2),
  ((used.user + used.system) / 1000).toFixed(2),
  process.resourceUsage().maxRSS * 1024,
);
