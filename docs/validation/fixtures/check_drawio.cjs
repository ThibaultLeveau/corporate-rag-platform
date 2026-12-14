// Offline reference render, strictly limited to known synthetic fixtures.
const { readFileSync } = require("node:fs");
const { createHash } = require("node:crypto");
const { inflateRawSync } = require("node:zlib");
const { chromium } = require("../../../web/node_modules/playwright");
function checked(path, sha) {
  const file = readFileSync(path);
  if (createHash("sha256").update(file).digest("hex") !== sha)
    throw Error("Input mismatch");
  return file.toString("utf8");
}
const draw = checked(
  "tests/data/support.drawio",
  "6bdce58f8031181efa1097c2a16e8ceda8f7ca8599d5b51ff3b58cff5d5b6271",
);
const compressed = checked(
  "tests/data/compact.drawio",
  "7e0e4f3c685395eb0ef1105831ee70cb831db2a1e22d228b3ea4a6db9d178b77",
);
const library = checked(
  ".local/checks/package/javascript/mxClient.min.js",
  "776997760826fa8352f3935ebe5a7be90337bc33972861530f160f47948ea43f",
);
const rawPages = [
  ...compressed.matchAll(/<diagram [^>]+>([^<>]+)<\/diagram>/g),
].map(([, s]) =>
  decodeURIComponent(
    inflateRawSync(Buffer.from(s, "base64"), {
      maxOutputLength: 16384,
    }).toString(),
  ),
);
if (rawPages.length !== 2) throw Error("Missing pages");
(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({
      offline: true,
      viewport: { width: 900, height: 296 },
    });
    await page.route("**/*", (route) => route.abort());
    await page.setContent(
      '<style>body{margin:0}#draw{width:900px;height:296px;overflow:hidden}</style><div id="draw"></div>',
    );
    await page.evaluate(() => {
      window.mxLoadResources = false;
      window.mxLoadStylesheets = false;
      window.mxBasePath = ".";
    });
    await page.addScriptTag({ content: library });
    for (const [i, raw] of rawPages.entries()) {
      const info = await page.evaluate(
        ({ draw, raw, i }) => {
          const model = mxUtils
            .parseXml(draw)
            .getElementsByTagName("mxGraphModel")[i];
          const compact = mxUtils.parseXml(raw).documentElement;
          const show = (m) =>
            [...m.querySelectorAll("*")].map((el) => [
              el.tagName,
              ...el.getAttributeNames().map((k) => [k, el.getAttribute(k)]),
            ]);
          if (JSON.stringify(show(model)) !== JSON.stringify(show(compact)))
            throw Error("Mismatch");
          const holder = document.getElementById("draw");
          holder.replaceChildren();
          const graph = new mxGraph(holder);
          graph.convertValueToString = (cell) =>
            cell.value?.nodeType
              ? cell.value.getAttribute("label")
              : cell.value;
          graph.isHtmlLabel = (cell) => graph.getCellStyle(cell).html == 1;
          graph.setEnabled(false);
          new mxCodec(compact.ownerDocument).decode(compact, graph.getModel());
          graph.getView().validate();
          const visible = (id) =>
            graph.getView().getState(graph.getModel().getCell(id));
          const s = visible("response");
          return [
            s.x,
            s.y,
            s.width,
            s.height,
            !!visible("hidden"),
            !!visible("note"),
            graph.getLabel(s.cell),
          ];
        },
        { draw, raw, i },
      );
      if (
        JSON.stringify(info.slice(0, 6)) !== "[398,110,464,110,false,false]" ||
        !info[6].includes(i === 0 ? "45 minutes" : "15 minutes")
      )
        throw Error("Unexpected reference label");
      console.log(i + 1, info);
      await page.screenshot({
        path: ".local/checks/reference" + (i + 1) + ".png",
      });
    }
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err.message.slice(0, 320));
  process.exitCode = 1;
});
