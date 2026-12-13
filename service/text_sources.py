"""Strict local decoding. A byte-order mark is the only encoding override."""

import codecs
import re
from xml.etree.ElementTree import Element

from defusedxml.ElementTree import fromstring

from service.segments import clean

BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)


def decode(data: bytes, *, preserve: bool = False) -> str:
    charset = next(
        (codec for marker, codec in BOMS if data.startswith(marker)), "utf-8-sig"
    )
    value = data.decode(charset)
    checked = clean(value)
    return value if preserve else checked


# Remove only an inert public declaration at the beginning of a document.
# Internal subsets and entities stay forbidden by the XML parser.
PUBLIC = re.compile(
    r"""^(\s*(?:<\?xml\s+[^?]{1,512}\?>\s*)?)<!DOCTYPE\s+([a-zA-Z][\w.-]{0,80})"""
    r"""(?:\s+PUBLIC\s+["'](-//(?:OASIS//DTD DITA|W3C//DTD XHTML)[^"'<>\[\]]{0,180})["']"""
    r"""\s+["'][^"'<>[\]]{1,512}["'])?\s*>"""
)


def structured(text: str, *, xhtml: bool = False) -> Element:
    declaration = PUBLIC.match(text)
    if declaration:
        name, public = declaration[2], declaration[3] or ""
        if xhtml:
            if name != "html" or (public and "W3C//DTD XHTML" not in public):
                raise ValueError("invalid_file")
        elif "OASIS//DTD DITA" not in public:
            raise ValueError("invalid_file")
        text = declaration[1] + text[declaration.end() :]
    root = fromstring(text, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    if declaration and root.tag.split("}")[-1] != declaration[2]:
        raise ValueError("invalid_file")
    return root
