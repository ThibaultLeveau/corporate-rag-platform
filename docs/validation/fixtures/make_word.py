"""Produce synthetic Writer and Word documents from the same flat ODT source."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo


def row(first: str, second: str) -> str:
    return f"""<table:table-row>
    <table:table-cell office:value-type="string"><text:p>{first}</text:p></table:table-cell>
    <table:table-cell office:value-type="string"><text:p>{second}</text:p></table:table-cell>
    </table:table-row>"""


def source() -> str:
    spaces = {"fo": "xsl-fo-compatible"}
    namespaces = " ".join(
        f'xmlns:{key}="urn:oasis:names:tc:opendocument:xmlns:{spaces.get(key, key)}:1.0"'
        for key in ["office", "style", "text", "table", "fo"]
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
    <office:document {namespaces} office:version="1.3"
        office:mimetype="application/vnd.oasis.opendocument.text">
    <office:styles>
    <style:style style:name="Masked" style:family="text">
    <style:text-properties text:display="none"/></style:style>
    <style:style style:name="Part" style:family="paragraph" style:default-outline-level="1">
    <style:text-properties fo:font-weight="bold" fo:font-size="15pt"/></style:style>
    <style:style style:name="Chapter" style:family="paragraph" style:default-outline-level="2">
    <style:text-properties fo:font-weight="bold"/></style:style>
    <text:list-style style:name="Items">
    <text:list-level-style-bullet text:level="1" text:bullet-char="•"/>
    </text:list-style>
    </office:styles>
    <office:body><office:text>
    <text:h text:style-name="Part" text:outline-level="1">Atlas Belgique</text:h>
    <text:h text:style-name="Chapter" text:outline-level="2">Escalade</text:h>
    <text:p>Support P1 sous 45 minutes.</text:p>
    <text:h text:style-name="Part" text:outline-level="1">Atlas France</text:h>
    <text:h text:style-name="Chapter" text:outline-level="2">Escalade</text:h>
    <text:p>Support P1 sous 15 minutes.<text:note text:id="ftn1" text:note-class="footnote"><text:note-citation>1</text:note-citation>
    <text:note-body><text:p>Référence INC-0427</text:p></text:note-body></text:note>
    <text:span text:style-name="Masked">MASKED 999</text:span></text:p>
    <text:list text:style-name="Items">
    <text:list-item><text:p>Contacter la permanence.</text:p></text:list-item>
    <text:list-item><text:p>Archiver le dossier.<text:note text:id="end1" text:note-class="endnote"><text:note-citation>i</text:note-citation>
    <text:note-body><text:p>Conservation 90 jours</text:p></text:note-body></text:note></text:p></text:list-item>
    </text:list>
    <table:table table:name="Délais"><table:table-column table:number-columns-repeated="2"/>
    {row("Offre / Plan", "Délai / Delay")}{row("Opale", "12 heures")}
    </table:table>
    </office:text></office:body></office:document>"""


def generate(directory: Path, extension: str, stem: str = "support") -> None:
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
            str(directory / (stem + ".fodt")),
        ],
        check=True,
        timeout=60,
    )
    with (
        ZipFile(directory / (stem + "." + extension)) as original,
        ZipFile(Path("tests/data") / (stem + "." + extension), "w") as target,
    ):
        for name in original.namelist():
            data = original.read(name)
            if name in {"meta.xml", "docProps/core.xml"}:
                if extension == "odt":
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
        (base / "support.fodt").write_text(source(), encoding="utf-8")
        for fmt in ("odt", "docx"):
            generate(base, fmt)
