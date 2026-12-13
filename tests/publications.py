"""Fictional publications with deliberately conflicting hidden and linked text."""

import struct
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from service.blocks import COMPOUND

DITA = b"""<?xml version="1.0"?>
<!DOCTYPE task PUBLIC "-//OASIS//DTD DITA Task//EN" "task.dtd">
<task id="atlas"><title>Atlas<draft-comment>MASKED</draft-comment></title>
<taskbody><steps>
<step><cmd>Call <b>Support</b>.</cmd><info>Incident P1 : 15 minutes.</info></step>
<step><cmd>Log the result.</cmd><info><codeblock>if valid:
    record()</codeblock></info></step>
</steps></taskbody></task>"""

MAP = b"""<!DOCTYPE map PUBLIC "-//OASIS//DTD DITA Map//EN" "map.dtd">
<map><title>Atlas</title><topicref href="https://example.invalid/MASKED" navtitle="Support"/>
<topicref processing-role="resource-only" navtitle="MASKED"/></map>"""

XHTML = b"""<!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml">
<head><title>Support</title></head>
<body><h1>Atlas</h1><p>Incident P1 : 15 minutes.</p>
<script>MASKED</script><img src="https://example.invalid/MASKED"/>
<div hidden="hidden">MASKED</div></body></html>"""

RTF = rb"{\rtf1\ansi\ansicpg1252{\fonttbl{\f0 Times;}}{\*\generator MASKED;}{\b Atlas}\par Incident P1 : 15 minutes.\par D\'e9lai \uc1\u8212? \u233?tape 1.{\v MASKED}{\object MASKED}{\field{\*\fldinst MASKED}{\fldrslt MASKED}}{\deleted MASKED}}"


def book(*, href: str = "Start.xhtml", encrypted: bool = False) -> bytes:
    target = BytesIO()
    with ZipFile(target, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip")
        archive.writestr(
            "META-INF/container.xml",
            '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="Book/main.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
        )
        archive.writestr(
            "Book/main.opf",
            f"""<package xmlns="http://www.idpf.org/2007/opf" version="3.0">
        <manifest><item id="end" href="End.xhtml" media-type="application/xhtml+xml"/>
        <item id="start" href="{href}" media-type="application/xhtml+xml"/>
        <item id="extra" href="Extra.xhtml" media-type="application/xhtml+xml"/></manifest>
        <spine><itemref idref="start"/><itemref idref="extra" linear="no"/><itemref idref="end"/></spine></package>""",
        )
        archive.writestr(
            "Book/End.xhtml",
            XHTML.replace(b"Atlas", b"Contacts").replace(
                b"Incident P1 : 15 minutes.", b"On call"
            ),
            compress_type=ZIP_DEFLATED,
        )
        archive.writestr("Book/Start.xhtml", XHTML)
        archive.writestr("Book/Extra.xhtml", XHTML.replace(b"Atlas", b"MASKED"))
        if encrypted:
            archive.writestr("META-INF/encryption.xml", "<encryption/>")
    return target.getvalue()


def msg(*, markup: bool = False, kind: str = "IPM.Note") -> bytes:
    # Compact CFB v3 fixture with short MAPI streams and an embedded body
    # sharing the same property id. No message from an actual mailbox.
    body = (
        b"<p>Incident P1 : 15 minutes.</p><script>MASKED</script>"
        if markup
        else "Incident P1 : 15 minutes.".encode("utf-16le")
    )
    values = {
        0x001A001F: kind.encode("utf-16le"),
        0x0037001F: "Atlas · Équipe".encode("utf-16le"),
        0x10130102 if markup else 0x1000001F: body,
    }
    props = bytes(32) + struct.pack("<IIQ", 0x340D0003, 6, 0x40000)
    for code, value in values.items():
        props += struct.pack(
            "<IIII", code, 6, len(value) + (2 if code & 0xFFFF == 0x1F else 0), 0
        )
    streams = [("__properties_version1.0", props)] + [
        (f"__substg1.0_{tag:08X}", value) for tag, value in values.items()
    ]
    streams += [("__substg1.0_1000001F", "MASKED".encode("utf-16le"))]
    sizes = []
    content = b""
    links: list[int] = []
    for _, data in streams:
        blocks = (len(data) + 63) // 64
        start = len(links)
        sizes.append((start, len(data)))
        links.extend([*range(start + 1, start + blocks), -2])
        content += data.ljust(blocks * 64, b"\0")
    assert len(content) <= 512

    def entry(
        name: str,
        typ: int,
        start: int,
        size: int,
        *,
        left: int = -1,
        right: int = -1,
        child: int = -1,
    ) -> bytes:
        label = (name + "\0").encode("utf-16le")
        return struct.pack(
            "<64sHBBiii36xiQ",
            label,
            len(label),
            typ,
            1,
            left,
            right,
            child,
            start,
            size,
        )

    directory = entry("Root Entry", 5, 4, len(content), child=3)
    for i, (name, _) in enumerate(streams[:4]):
        left, right = [(-1, -1), (1, -1), (2, 4), (-1, 5)][i]
        directory += entry(name, 2, *sizes[i], left=left, right=right)
    directory += entry("__attach_version1.0_#00000000", 1, 0, 0, child=6)
    directory += entry(streams[4][0], 2, *sizes[4])
    header = (
        COMPOUND
        + bytes(16)
        + struct.pack(
            "<HHHHH6xIIIIIIiII",
            62,
            3,
            0xFFFE,
            9,
            6,
            0,
            1,
            1,
            0,
            4096,
            3,
            1,
            0xFFFFFFFE,
            0,
        )
    )
    header += struct.pack("<I", 0) + b"\xff" * 432
    fat = struct.pack("<5i", -3, 2, -2, -2, -2).ljust(512, b"\xff")
    mini = struct.pack(f"<{len(links)}i", *links).ljust(512, b"\xff")
    return (
        header + fat + directory.ljust(1024, b"\0") + mini + content.ljust(512, b"\0")
    )
