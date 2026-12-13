"""Equivalent synthetic workbooks with two date systems and hidden content."""

from datetime import datetime
from io import BytesIO

import xlwt  # type: ignore[import-untyped]

from tests.office import REL, S, spreadsheet


def binary(mac: bool = False) -> bytes:
    book = xlwt.Workbook()
    book.set_dates_1904(mac)
    sheet = book.add_sheet("Atlas")
    for col, name in enumerate(
        ("Service", "Taux", "Fin", "Début", "Budget", "Code", "Délai")
    ):
        sheet.write(0, col, name)
    sheet.write(1, 0, "Incident P1")
    fields = [
        (0.15, "0%"),
        (datetime(2028, 2, 29), "DD/MM/YYYY"),
        (datetime(2027, 5, 7, 9, 15), "yyyy-mm-dd hh:mm"),
        (1250.25, "#,##0.00 [$€-40C]"),
        (423, "000000"),
    ]
    for col, (value, code) in enumerate(fields, 1):
        sheet.write(1, col, value, xlwt.easyxf(num_format_str=code))
    sheet.write(1, 6, "15 minutes")
    sheet.write(1, 7, "MASKED")
    sheet.col(7).hidden = True
    sheet.write(1, 8, 12345, xlwt.easyxf(num_format_str=";;;"))
    sheet.write(2, 0, "MASKED")
    sheet.row(2).hidden = True
    hidden = book.add_sheet("Private")
    hidden.visibility = 1
    hidden.write(0, 0, "MASKED")
    buf = BytesIO()
    book.save(buf)
    return buf.getvalue()


def modern(mac: bool = False) -> bytes:
    epoch = int(mac)
    return spreadsheet(
        extra={
            "xl/workbook.xml": f'<workbook xmlns="{S}" xmlns:r="{REL}"><workbookPr date1904="{epoch}"/><sheets><sheet name="Atlas" sheetId="1" r:id="rId3"/></sheets></workbook>',
            "xl/styles.xml": f"""<styleSheet xmlns="{S}"><numFmts>
         <numFmt numFmtId="165" formatCode="yyyy-mm-dd hh:mm"/>
         <numFmt numFmtId="166" formatCode="#,##0.00 [$€-40C]"/>
         <numFmt numFmtId="167" formatCode="000000"/>
         <numFmt numFmtId="168" formatCode=";;;"/>
         </numFmts><cellXfs>
         <xf numFmtId="0"/><xf numFmtId="9"/><xf numFmtId="14"/>
         <xf numFmtId="165"/><xf numFmtId="166"/><xf numFmtId="167"/>
         <xf numFmtId="168"/></cellXfs></styleSheet>""",
            "xl/worksheets/duties.xml": f"""<worksheet xmlns="{S}">
        <cols><col min="2" max="2" style="1"/><col min="11" max="11" style="6"/></cols>
        <sheetData>
         <row r="1"><c t="str"><v>Service</v></c><c t="str"><v>Taux</v></c></row>
         <row r="2">
          <c t="s"><v>0</v></c><c><f>0.15</f><v>0.15</v></c>
          <c s="2"><v>{45350 if mac else 46812}</v></c>
          <c s="3"><v>{45052 if mac else 46514}.38541666666</v></c>
          <c s="4"><v>1250.25</v></c><c s="5"><v>423</v></c>
          <c t="str"><v>15 minutes</v></c>
          <c s="6"><v>12345</v></c><c s="6" t="str"><v>MASKED</v></c>
          <c><f>MASKED</f></c><c t="str"><v>MASKED</v></c></row>
         <row r="3" s="6" customFormat="1"><c t="str"><v>MASKED</v></c></row>
         </sheetData></worksheet>""",
        }
    )
