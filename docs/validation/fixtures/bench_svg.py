# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["resvg-py==0.5.0","cairosvg==2.9.1","Pillow==13.0.0"]
# ///
"""Compare raw rasterization on the synthetic support SVG only."""

import resource
import sys
import time
from io import BytesIO
from pathlib import Path
from statistics import median

from PIL import Image, ImageChops

RAW = Path("tests/data/support.svg").read_text()
START = RAW.index('<text id="fr-escalation"')
END = RAW.index("</text>", START) + len("</text>")
WITHOUT = RAW[:START] + RAW[END:]


def rasterize(source: str) -> Image.Image:
    if sys.argv[1] == "cairo":
        from cairosvg import svg2png

        raw = svg2png(bytestring=source.encode())
    elif sys.argv[1] == "resvg":
        from resvg_py import svg_to_bytes

        raw = svg_to_bytes(
            svg_string=source,
            skip_system_fonts=True,
            font_files=["service/fonts/Inter.ttf"],
            font_family="Inter",
            sans_serif_family="Inter",
        )
    else:
        raise ValueError("Choose cairo or resvg")
    with Image.open(BytesIO(raw)) as image:
        return image.convert("RGB")


reference = rasterize(WITHOUT)
cost = []
start = time.process_time()
for _ in range(50):
    before = time.perf_counter()
    diagram = rasterize(RAW)
    cost.append((time.perf_counter() - before) * 1000)
    assert diagram.size == (960, 420)
    bounds = ImageChops.difference(diagram, reference).getbbox()
    assert (
        bounds
        and 520 < bounds[0] < 540
        and 302 < bounds[1] < 335
        and 820 < bounds[2] < 912
        and 333 < bounds[3] < 360
    )
print(
    sys.argv[1],
    bounds,
    round(median(cost), 2),
    round(sorted(cost)[47], 2),
    round((time.process_time() - start) * 1000, 2),
    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
)
