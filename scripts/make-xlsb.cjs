// Regenerate the synthetic workbook with the standalone SheetJS CE distribution.
const { readFileSync, writeFileSync } = require("node:fs");
const { createHash } = require("node:crypto");
const { resolve } = require("node:path");
const path = resolve(process.argv[2]);
const sha = createHash("sha256").update(readFileSync(path)).digest("hex");
if (sha !== "cc015130aa8521e7f088f88898eba949ccdcbfb38df0bd129b44b7273c3a6f41")
  throw Error("Expected SheetJS CE 0.20.3 xlsx.full.min.js");
const xlsx = require(path);
const { utils } = xlsx;
const book = utils.book_new();
for (const year of [2025, 2026, 2027]) {
  const name = "Tarifs " + year;
  const amount = year === 2025 ? 119 : year === 2026 ? 149 : 999;
  const serial = (Date.UTC(year, 0, 1) - Date.UTC(1899, 11, 30)) / 86400000;
  const sheet = utils.aoa_to_sheet([]);
  utils.sheet_add_aoa(sheet, [["Atlas"]], { origin: "A2" });
  utils.sheet_add_aoa(
    sheet,
    [
      ["Offre", "Début", "MASKED", "Tarif / Price", "Durée"],
      ["Essential", null, null, 99],
      [
        "Pro",
        serial,
        "MASKED",
        amount,
        "12 mois",
        { t: "e", v: 23 },
        "MASKED-STYLE",
      ],
      ["MASKED-ROW", null, null, 955],
    ],
    { origin: "A10" },
  );
  sheet.B12.z = "yyyy-mm-dd";
  sheet.G12.z = ";;;";
  for (const cell of ["D11", "D12", "D13"]) sheet[cell].z = '0" € HT"';
  sheet["!cols"] = [
    { wch: 16 },
    { wch: 15 },
    { wch: 11, hidden: true },
    { wch: 18 },
    { wch: 12 },
  ];
  sheet["!rows"] = [];
  sheet["!rows"][12] = { hidden: true };
  utils.book_append_sheet(book, sheet, name);
  if (year === 2027) utils.book_set_sheet_visibility(book, name, 2);
}
writeFileSync(
  "tests/data/atlas.xlsb",
  xlsx.write(book, {
    type: "buffer",
    bookType: "xlsb",
    bookSST: true,
    compression: true,
  }),
);
