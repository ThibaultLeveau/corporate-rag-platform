"""Build the same two-page drawing in both native Draw.io encodings."""

from base64 import b64encode
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree as ET
from zlib import compressobj

SOURCE = """<mxGraphModel page="1" pageWidth="900" pageHeight="296" background="#ffffff">
  <root>
    <mxCell id="0" />
    <mxCell id="1" parent="0" />
    <mxCell id="heading" parent="1" vertex="1" value="Atlas / Support · {code}" style="text;html=1;strokeColor=none;fillColor=none;fontSize=23;fontStyle=1;fontColor=#17344d;align=left;">
      <mxGeometry x="38" y="24" width="510" height="46" as="geometry" />
    </mxCell>
    <mxCell id="transfer" parent="1" edge="1" source="triage" target="response" value="P1" style="edgeStyle=orthogonalEdgeStyle;html=1;rounded=0;endArrow=block;strokeColor=#405967;fontSize=18;">
      <mxGeometry relative="1" as="geometry" />
    </mxCell>
    <mxCell id="triage" parent="1" vertex="1" value="Incident" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#f1f5f8;strokeColor=#9ab2c3;fontColor=#17344d;fontSize=21;">
      <mxGeometry x="38" y="110" width="210" height="110" as="geometry" />
    </mxCell>
    <mxCell id="obscured" parent="1" vertex="1" value="SECRET 999" style="text;html=1;fontSize=20;">
      <mxGeometry x="510" y="140" width="200" height="50" as="geometry" />
    </mxCell>
    <UserObject id="response" label="{region} · Support P1 sous &lt;b&gt;{minutes} minutes&lt;/b&gt;." tooltip="SECRET 888">
      <mxCell parent="1" vertex="1" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#e8f7f2;strokeColor=#4b9d88;fontColor=#135e51;fontSize=20;">
        <mxGeometry x="398" y="110" width="464" height="110" as="geometry" />
      </mxCell>
    </UserObject>
    <mxCell id="hidden" parent="1" vertex="1" visible="0" value="SECRET 777">
      <mxGeometry x="30" y="220" width="110" height="50" as="geometry" />
    </mxCell>
    <mxCell id="staff" parent="0" value="SECRET 666" visible="0" />
    <mxCell id="note" parent="staff" vertex="1" value="SECRET 555">
      <mxGeometry x="510" y="140" width="200" height="50" as="geometry" />
    </mxCell>
  </root>
</mxGraphModel>"""


def compress(model: str) -> str:
    raw = quote(model, safe="!'()*~").encode("ascii")
    encoder = compressobj(level=9, wbits=-15)
    return b64encode(encoder.compress(raw) + encoder.flush()).decode("ascii")


def build(compressed: bool) -> bytes:
    root = ET.Element("mxfile", compressed=str(compressed).lower())
    for code, region, minutes in [("BE", "Belgique", 45), ("FR", "France", 15)]:
        page = ET.SubElement(root, "diagram", id=code.lower(), name=region)
        model = SOURCE.format(code=code, region=region, minutes=minutes)
        if compressed:
            page.text = compress(model)
        else:
            page.append(ET.fromstring(model))
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8") + b"\n"


if __name__ == "__main__":
    for compressed, name in [(False, "support"), (True, "compact")]:
        Path(f"tests/data/{name}.drawio").write_bytes(build(compressed))
