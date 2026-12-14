"""Create small multilingual decks from a single Flat OpenDocument source."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo


def frame(text: str, y: int) -> str:
    return f"""<draw:frame svg:x="2cm" svg:y="{y}cm" svg:width="22cm" svg:height="1.8cm">
    <draw:text-box><text:p>{text}</text:p></draw:text-box></draw:frame>"""


def table(region: str, amount: int, duration: int, y: int) -> str:
    def row(*values: str) -> str:
        items = "".join(
            f'<table:table-cell office:value-type="string"><text:p>{v}</text:p></table:table-cell>'
            for v in values
        )
        return f"<table:table-row>{items}</table:table-row>"

    return f"""<draw:frame svg:x="2cm" svg:y="{y}cm" svg:width="24cm" svg:height="3cm">
    <table:table table:name="{region}"><table:table-column table:number-columns-repeated="3"/>
    {row("Offre / Plan", "Tarif 2026 / Price 2026", "Durée / Term")}
    {row("Pro " + region, str(amount) + " € HT", str(duration) + " mois")}
    </table:table></draw:frame>"""


def source() -> str:
    spaces = {"draw": "drawing", "svg": "svg-compatible"}
    namespaces = " ".join(
        f'xmlns:{key}="urn:oasis:names:tc:opendocument:xmlns:{spaces.get(key, key)}:1.0"'
        for key in [
            "office",
            "style",
            "text",
            "draw",
            "table",
            "presentation",
            "svg",
            "fo",
        ]
    ).replace("xmlns:fo:1.0", "xmlns:xsl-fo-compatible:1.0")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
    <office:document {namespaces} office:version="1.3"
        office:mimetype="application/vnd.oasis.opendocument.presentation">
    <office:automatic-styles>
    <style:style style:name="Hidden" style:family="drawing-page">
    <style:drawing-page-properties presentation:visibility="hidden"/>
    </style:style>
    <style:page-layout style:name="Wide">
    <style:page-layout-properties fo:page-width="28cm" fo:page-height="18cm" style:print-orientation="landscape"/>
    </style:page-layout>
    </office:automatic-styles>
    <office:master-styles><style:master-page style:name="Base" style:page-layout-name="Wide"/></office:master-styles>
    <office:body><office:presentation>
    <draw:page draw:name="Atlas" draw:master-page-name="Base">{frame("Atlas", 2)}</draw:page>
    <draw:page draw:name="Secret" draw:master-page-name="Base" draw:style-name="Hidden">
    {frame("MASKED-SLIDE Pro France Tarif 2026 900 € HT", 2)}</draw:page>
    <draw:page draw:name="Tarifs" draw:master-page-name="Base">
    {frame("Offres Atlas", 1)}
    {table("Belgique", 179, 18, 4)}
    {table("France", 149, 12, 9)}
    {frame("ATLAS-CATALOGUE", 14)}
    <presentation:notes>{frame("MASKED-NOTE 809 € HT", 2)}</presentation:notes>
    </draw:page>
    </office:presentation></office:body></office:document>"""


def generate(directory: Path, extension: str) -> None:
    profile = (directory / "profile").as_uri()
    subprocess.run(
        [
            "soffice",
            "-env:UserInstallation=" + profile,
            "--headless",
            "--convert-to",
            extension,
            "--outdir",
            str(directory),
            str(directory / "atlas.fodp"),
        ],
        check=True,
        timeout=60,
    )
    with (
        ZipFile(directory / ("atlas." + extension)) as original,
        ZipFile(Path("tests/data") / ("atlas." + extension), "w") as target,
    ):
        for name in original.namelist():
            data = original.read(name)
            if name in {"meta.xml", "docProps/core.xml"}:
                if extension == "odp":
                    data = b'<office:document-meta xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" office:version="1.3"><office:meta/></office:document-meta>'
                else:
                    data = b'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"/>'
            target.writestr(
                ZipInfo(name),
                data,
                compress_type=ZIP_STORED if name == "mimetype" else ZIP_DEFLATED,
            )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "atlas.fodp").write_text(source(), encoding="utf-8")
        for fmt in ("odp", "pptx"):
            generate(base, fmt)
