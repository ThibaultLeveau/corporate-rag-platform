"""Generate a small static handbook with repeated headings and table addresses."""

from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

STYLE = r".internal, #old { display: none !important } .atlas .obsolete { visibility:hidden }"
PAGE = """<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" lang="fr" xml:lang="fr">
<head><title>Support Atlas</title>
<style>STYLESHEET</style>
</head><body class="atlas">
<h1>Atlas Belgique</h1>
<h2>Escalade</h2>
<p>Support P1 sous <strong>45 minutes</strong>.</p>
<h1>Atlas France</h1>
<h2>Escalade</h2>
<p>Support P1 sous <strong>15 minutes</strong>.</p>
<div hidden="hidden" aria-hidden="true">MASKED 999</div>
<p>Référence <a href="https://example.invalid/MASKED">INC-0427</a></p>
<ul>
<li>Contacter la permanence.</li>
<li class="internal">MASKED 888</li>
<li>Archiver le dossier.</li>
</ul>
<blockquote>Conservation 90 jours</blockquote>
<table>
<tr><th>Offre</th><th>Retard</th></tr>
<tr><td>Opale</td><td>12 heures</td></tr>
</table>
<div id="old">MASKED 777</div>
<p style="opacity:0">MASKED 666</p>
<p class="obsolete">MASKED 555</p>
<details><summary>Annexe</summary><p>MASKED 444</p></details>
<h1>Systèmes</h1>
<pre><code>PDK_3.4 – VDD_IO (3,3 V).</code></pre>
</body></html>
"""
CONTAINER = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="Book/main.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""
PACKAGE = """<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="id">urn:uuid:305e2dd6-a77a-4da6-ad5d-10d7553dd0f6</dc:identifier>
<dc:title>Support Atlas</dc:title><dc:language>fr</dc:language>
<meta property="dcterms:modified">2026-01-01T00:00:00Z</meta></metadata>
<manifest>
<item id="nav" href="contents.xhtml" media-type="application/xhtml+xml" properties="nav"/>
<item id="current" href="current.xhtml" media-type="application/xhtml+xml"/>
<item id="previous" href="previous.xhtml" media-type="application/xhtml+xml"/>
<item id="appendix" href="appendix.xhtml" media-type="application/xhtml+xml"/>
<item id="css" href="style.css" media-type="text/css"/>
</manifest>
<spine><itemref idref="previous"/><itemref idref="appendix" linear="no"/><itemref idref="current"/></spine>
</package>"""
CONTENTS = """<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="fr" xml:lang="fr">
<head><title>Sommaire</title></head><body>
<nav epub:type="toc"><ol>
<li><a href="previous.xhtml">Préambule</a></li>
<li><a href="current.xhtml">Support</a></li>
</ol></nav>
<a href="appendix.xhtml">Annexe</a>
</body></html>"""


def book() -> bytes:
    current = PAGE.replace(
        "<style>STYLESHEET</style>", '<link rel="stylesheet" href="style.css"/>'
    )
    previous = (
        current.replace(
            "Support P1 sous <strong>15 minutes</strong>.",
            "Introduction au référentiel.",
        )
        .replace("INC-0427", "OPS-001")
        .replace("12 heures", "48 heures")
    )
    appendix = previous.replace("OPS-001", "MASKED 333")
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for name, value in {
            "mimetype": "application/epub+zip",
            "META-INF/container.xml": CONTAINER,
            "Book/main.opf": PACKAGE,
            "Book/contents.xhtml": CONTENTS,
            "Book/current.xhtml": current,
            "Book/previous.xhtml": previous,
            "Book/appendix.xhtml": appendix,
            "Book/style.css": STYLE,
        }.items():
            info = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            if name != "mimetype":
                info.compress_type = ZIP_DEFLATED
            archive.writestr(info, value.encode())
    return out.getvalue()


if __name__ == "__main__":
    target = Path("tests/data")
    page = PAGE.replace("STYLESHEET", STYLE).encode()
    for extension in ("html", "htm", "xhtml"):
        (target / ("support." + extension)).write_bytes(page)
    (target / "support.epub").write_bytes(book())
