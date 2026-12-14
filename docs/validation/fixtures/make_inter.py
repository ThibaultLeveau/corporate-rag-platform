# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["fonttools==4.69.1","brotli==1.2.1"]
# ///
"""Expand the locked Inter Latin webfont for offline diagram rendering."""

import hashlib
from pathlib import Path

from fontTools.ttLib import TTFont

base = Path("web/node_modules/@fontsource-variable/inter")
source = base / "files/inter-latin-wght-normal.woff2"
if (
    hashlib.sha256(source.read_bytes()).hexdigest()
    != "7607354f1c7c3affaa83d5efbc70b35528d5f4a9d2976f5537c21a5ffc9caa90"
):
    raise ValueError("Check Inter license and glyph coverage before updating")
target = Path("service/fonts")
target.mkdir(exist_ok=True)
font = TTFont(source, recalcTimestamp=False)
font.flavor = None
font.save(target / "Inter.ttf")
(target / "LICENSE.txt").write_text((base / "LICENSE").read_text().rstrip() + "\n")
