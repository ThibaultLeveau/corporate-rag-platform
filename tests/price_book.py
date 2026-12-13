"""Sparse OOXML with two different price lists and a single visible product label."""

from datetime import date

from tests.office import OFFICE, REL, S, package

CONTENT = "application/vnd.openxmlformats-officedocument.spreadsheetml."


def workbook(*, price: int = 149, duplicate: bool = False) -> bytes:
    sheets = []
    links = []
    types = []
    parts = {}
    for i, year in enumerate((2025, 2026, 2027), 1):
        name = f"Tarifs {2025 if duplicate else year}"
        state = "veryHidden" if year == 2027 else "visible"
        sheets.append(
            f'<sheet name="{name}" sheetId="{i}" state="{state}" r:id="w{i}"/>'
        )
        path = f"worksheets/sheet{i}.xml"
        links.append(
            f'<Relationship Id="w{i}" Type="{REL}/worksheet" Target="{path}"/>'
        )
        types.append(
            f'<Override PartName="/xl/{path}" ContentType="{CONTENT}worksheet+xml"/>'
        )
        amount = price if year == 2026 else 119 if year == 2025 else 999
        serial = (date(year, 1, 1) - date(1899, 12, 30)).days
        parts["xl/" + path] = f"""<worksheet xmlns="{S}">
        <cols><col min="3" max="3" hidden="1" width="12" customWidth="1"/></cols>
        <sheetData>
         <row r="2"><c r="A2" t="inlineStr"><is><t>Atlas</t></is></c></row>
         <row r="10">
           <c r="A10" t="inlineStr"><is><t>Offre</t></is></c>
           <c r="B10" t="inlineStr"><is><t>Début</t></is></c>
           <c r="C10" t="inlineStr"><is><t>MASKED</t></is></c>
           <c r="D10" t="inlineStr"><is><t>Tarif / Price</t></is></c>
           <c r="E10" t="inlineStr"><is><t>Durée</t></is></c>
         </row>
         <row r="11"><c r="A11" t="inlineStr"><is><t>Essential</t></is></c>
           <c r="D11" s="1"><v>99</v></c></row>
         <row r="12">
           <c r="A12" t="inlineStr"><is><t>Pro</t></is></c>
           <c r="B12" s="2"><v>{serial}</v></c>
           <c r="C12" t="inlineStr"><is><t>MASKED</t></is></c>
           <c r="D12" s="1"><f>{amount - 1}+1</f><v>{amount}</v></c>
           <c r="E12" t="inlineStr"><is><t>12 mois</t></is></c>
           <c r="F12"><f>100+200</f></c>
         </row>
         <row r="13" hidden="1"><c r="A13" t="inlineStr"><is><t>MASKED</t></is></c></row>
        </sheetData></worksheet>"""
    return package(
        {
            "[Content_Types].xml": f"""<Types xmlns="{OFFICE}package/2006/content-types">
           <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
           <Default Extension="xml" ContentType="application/xml"/>
           <Override PartName="/xl/workbook.xml" ContentType="{CONTENT}sheet.main+xml"/>
           <Override PartName="/xl/styles.xml" ContentType="{CONTENT}styles+xml"/>{"".join(types)}</Types>""",
            "_rels/.rels": f'<Relationships xmlns="{OFFICE}package/2006/relationships"><Relationship Id="root" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
            "xl/workbook.xml": f'<workbook xmlns="{S}" xmlns:r="{REL}"><sheets>{"".join(sheets)}</sheets></workbook>',
            "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{OFFICE}package/2006/relationships">{"".join(links)}<Relationship Id="styles" Type="{REL}/styles" Target="styles.xml"/></Relationships>',
            "xl/styles.xml": f"""<styleSheet xmlns="{S}">
          <numFmts count="1"><numFmt numFmtId="165" formatCode='0" € HT"'/></numFmts>
          <fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>
          <fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
          <borders count="1"><border/></borders>
          <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
          <cellXfs count="3"><xf numFmtId="0" xfId="0"/><xf numFmtId="165" xfId="0" applyNumberFormat="1"/><xf numFmtId="14" xfId="0" applyNumberFormat="1"/></cellXfs>
          <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
        </styleSheet>""",
            **parts,
        }
    )
