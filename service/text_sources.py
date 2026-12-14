"""Strict local decoding. A byte-order mark is the only encoding override."""

import codecs
import re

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
