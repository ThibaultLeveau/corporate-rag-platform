"""Small, synthetic office packages with sparse coordinates and reordered slides."""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile


def package(entries: dict[str, str]) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        for path, body in entries.items():
            archive.writestr(path, body)
    return buffer.getvalue()


OFFICE = "http://schemas.openxmlformats.org/"
REL = OFFICE + "officeDocument/2006/relationships"
W = OFFICE + "wordprocessingml/2006/main"
S = OFFICE + "spreadsheetml/2006/main"
P = OFFICE + "presentationml/2006/main"
A = OFFICE + "drawingml/2006/main"


def package_types(name: str, media: str) -> str:
    return f'<Types xmlns="{OFFICE}package/2006/content-types"><Override PartName="/{name}" ContentType="application/vnd.openxmlformats-officedocument.{media}.main+xml"/></Types>'


def word() -> bytes:
    return package(
        {
            "[Content_Types].xml": package_types(
                "word/document.xml", "wordprocessingml.document"
            ),
            "word/document.xml": f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Atlas</w:t></w:r><w:r><w:rPr><w:vanish/></w:rPr><w:t>MASKED</w:t></w:r></w:p></w:body></w:document>',
        }
    )


def spreadsheet(address: str = "C7", *, extra: dict[str, str] | None = None) -> bytes:
    return package(
        {
            "[Content_Types].xml": package_types(
                "xl/workbook.xml", "spreadsheetml.sheet"
            ),
            "xl/workbook.xml": f"""<workbook xmlns="{S}" xmlns:r="{REL}"><sheets>
            <sheet name="Atlas" sheetId="1" r:id="rId3"/>
            <sheet name="Private" sheetId="2" state="veryHidden" r:id="rId4"/>
          </sheets></workbook>""",
            "xl/_rels/workbook.xml.rels": f"""<Relationships xmlns="{OFFICE}package/2006/relationships">
          <Relationship Id="rId3" Type="{REL}/worksheet" Target="/xl/worksheets/duties.xml"/>
          <Relationship Id="rId4" Type="{REL}/worksheet" Target="worksheets/other.xml"/>
        </Relationships>""",
            "xl/sharedStrings.xml": f'<sst xmlns="{S}"><si><r><t>Incident </t></r><r><t>P1</t></r></si></sst>',
            "xl/worksheets/other.xml": f'<worksheet xmlns="{S}"><sheetData><row><c t="str"><v>MASKED</v></c></row></sheetData></worksheet>',
            "xl/worksheets/duties.xml": f"""<worksheet xmlns="{S}"><cols><col min="2" max="2" hidden="1"/></cols>
        <sheetData>
          <row r="2"><c r="A2" t="inlineStr"><is><t>Service</t></is></c>
             <c r="C2" t="inlineStr"><is><t>Délai</t></is></c>
             <c r="D2" t="inlineStr"><is><t>Délai</t></is></c></row>
          <row r="6" hidden="1"><c r="C6" t="str"><v>MASKED</v></c></row>
          <row r="7"><c r="A7" t="s"><v>0</v></c><c r="B7" t="str"><v>MASKED</v></c>
             <c r="{address}" t="str"><f>CONCAT(15," minutes")</f><v>15 minutes</v></c>
             <c r="E7"><f>MASKED</f></c></row>
        </sheetData></worksheet>""",
            **(extra or {}),
        }
    )


def deck() -> bytes:
    def slide(line: str, show: int = 1) -> str:
        return f'<p:sld xmlns:p="{P}" xmlns:a="{A}" show="{show}"><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{line}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>'

    return package(
        {
            "[Content_Types].xml": package_types(
                "ppt/presentation.xml", "presentationml.presentation"
            ),
            "ppt/presentation.xml": f"""<p:presentation xmlns:p="{P}" xmlns:r="{REL}"><p:sldIdLst>
        <p:sldId id="257" r:id="s2"/><p:sldId id="256" r:id="s1"/><p:sldId id="258" r:id="s3"/>
        </p:sldIdLst></p:presentation>""",
            "ppt/_rels/presentation.xml.rels": f'<Relationships xmlns="{OFFICE}package/2006/relationships">'
            + "".join(
                f'<Relationship Id="s{i}" Type="{REL}/slide" Target="slides/slide{i}.xml"/>'
                for i in [1, 2, 3]
            )
            + "</Relationships>",
            "ppt/slides/slide1.xml": slide("Incident P1 • 21 minutes"),
            "ppt/slides/slide2.xml": slide("Atlas"),
            "ppt/slides/slide3.xml": slide("MASKED", 0),
            "ppt/notesSlides/notesSlide1.xml": slide("MASKED"),
        }
    )


def odf(kind: str) -> bytes:
    media, content = {
        "odt": ("text", "<text:h>Atlas</text:h><text:p>Incident<text:s/>P1</text:p>"),
        "odp": (
            "presentation",
            '<draw:page draw:name="Atlas"><text:p>Atlas</text:p><presentation:notes><text:p>MASKED</text:p></presentation:notes></draw:page>',
        ),
        "ods": (
            "spreadsheet",
            """<table:table table:name="Atlas"><table:table-row table:number-rows-repeated="4"/>
          <table:table-row><table:table-cell table:number-columns-repeated="26"/>
          <table:table-cell><text:p>Atlas</text:p></table:table-cell></table:table-row>
          <table:table-row table:visibility="collapse"><table:table-cell><text:p>MASKED</text:p></table:table-cell></table:table-row>
          <table:table-row table:number-rows-repeated="1048570"/></table:table>""",
        ),
    }[kind]
    ns = " ".join(
        f'xmlns:{name}="urn:oasis:names:tc:opendocument:xmlns:{kind}:1.0"'
        for name, kind in [
            ("office", "office"),
            ("draw", "drawing"),
            ("presentation", "presentation"),
            ("text", "text"),
            ("table", "table"),
        ]
    )
    return package(
        {
            "mimetype": "application/vnd.oasis.opendocument." + media,
            "content.xml": f"<office:document-content {ns}><office:body><office:{media}>{content}</office:{media}></office:body></office:document-content>",
        }
    )
