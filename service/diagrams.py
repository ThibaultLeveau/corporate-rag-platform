"""Rasterize a bounded, passive scene and prove the location of each label."""

from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

import resvg_py
from PIL import Image, ImageChops, ImageDraw

from service.blocks import Chunk, Region
from service.scans import pixels
from service.segments import Block, split

FONT = Path(__file__).with_name("fonts") / "Inter.ttf"
# Count both a comparison render and an isolated mask for every label.
MAX_WORK = 128_000_000
MAX_EDGE = 2600
MAX_AREA = 3_000_000
MAX_LABELS = 256
MARGIN = 16


@dataclass(frozen=True)
class Label:
    source: ET.Element
    parents: tuple[ET.Element, ...]
    text: str
    shape: str | None
    continuation: bool = False


def raster(root: ET.Element, *, transparent: bool = False) -> Image.Image:
    # Only the internally constructed SVG subset reaches the renderer.
    # No disk-relative assets, user fonts or per-host font discovery.
    data = resvg_py.svg_to_bytes(
        svg_string=ET.tostring(root, encoding="unicode"),
        skip_system_fonts=True,
        font_files=[str(FONT)],
        font_family="Inter",
        sans_serif_family="Inter",
        background=None if transparent else "#ffffff",
    )
    with Image.open(BytesIO(data), formats=["PNG"]) as image:
        if image.size != (int(root.attrib["width"]), int(root.attrib["height"])):
            raise ValueError("invalid_file")
        return image.convert("RGBA" if transparent else "RGB")


@dataclass(frozen=True)
class Scene:
    root: ET.Element
    labels: list[Label]

    def mask(self, item: Label) -> Image.Image | None:
        # Keep a margin outside the page to detect clipped ends. A
        # partially printed number must never be completed from XML.
        w, h = int(self.root.attrib["width"]), int(self.root.attrib["height"])
        outer = ET.Element(
            "svg",
            {
                "xmlns": "http://www.w3.org/2000/svg",
                "width": str(w + 2 * MARGIN),
                "height": str(h + 2 * MARGIN),
            },
        )
        parent = ET.SubElement(outer, "g", transform=f"translate({MARGIN} {MARGIN})")
        for group in item.parents:
            parent = ET.SubElement(parent, "g", group.attrib)
        # A long space, a large font or a transform can push a suffix
        # past even the margin. Colour the boundary glyphs of this isolated
        # run so both have to be present in the *same* raster as the ink.
        probe = ET.SubElement(parent, "text", item.source.attrib)
        probe.set("stroke", "none")
        text = item.text
        if len(text) == 1:
            probe.text = text
            probe.set("fill", "#ff00ff")
        else:
            ET.SubElement(probe, "tspan", fill="#ff0000").text = text[0]
            if len(text) > 2:
                ET.SubElement(probe, "tspan", fill="#000000").text = text[1:-1]
            ET.SubElement(probe, "tspan", fill="#0000ff").text = text[-1]
        r, _, b, alpha = raster(outer, transparent=True).split()
        if any(
            not any(ImageChops.multiply(ch, alpha).histogram()[96:]) for ch in (r, b)
        ):
            return None
        return alpha

    def locate(self, full: Image.Image, item: Label) -> Region | None:
        ink = self.mask(item)
        if ink is None:
            return None
        box = ink.getbbox()
        if not box:
            return None
        x, y, right, bottom = (v - MARGIN for v in box)
        w, h = full.size
        if x < 0 or y < 0 or right > w or bottom > h:
            return None
        # Compare with and without this *specific* label. Require every
        # strong ink pixel to contribute to the final display. Checking the
        # union box alone would accept a price covered by a later rectangle.
        item.source.set("display", "none")
        try:
            without = raster(self.root)
        finally:
            del item.source.attrib["display"]
        area = x, y, right, bottom
        r, g, b = ImageChops.difference(full.crop(area), without.crop(area)).split()
        contrast = ImageChops.lighter(ImageChops.lighter(r, g), b)
        strong = ink.crop(box).point(lambda value: 255 if value >= 96 else 0)
        visible = contrast.point(lambda value: 255 if value >= 8 else 0)
        if not strong.getbbox() or ImageChops.subtract(strong, visible).getbbox():
            return None
        return Region(
            left=x / w,
            top=y / h,
            right=right / w,
            bottom=bottom / h,
            diagram=True,
            shape=item.shape,
        )

    def cost(self) -> int:
        w, h = int(self.root.attrib["width"]), int(self.root.attrib["height"])
        return (w + 2 * MARGIN) * (h + 2 * MARGIN) * (1 + 2 * len(self.labels))

    def chunks(self, number: int) -> Iterator[Chunk]:
        if len(self.labels) > MAX_LABELS or self.cost() > MAX_WORK:
            raise ValueError("parser_limit")
        full = raster(self.root)
        pos = 0
        while pos < len(self.labels):
            end = pos + 1
            while end < len(self.labels) and self.labels[end].continuation:
                end += 1
            lines = self.labels[pos:end]
            pos = end
            # One shape can contain several lines. Never turn an obscured
            # qualifier into a different assertion by keeping just its price.
            regions: list[Region] = []
            for line in lines:
                area = self.locate(full, line)
                if area is None:
                    break
                regions.append(area)
            else:
                union = Region(
                    left=min(r.left for r in regions),
                    top=min(r.top for r in regions),
                    right=max(r.right for r in regions),
                    bottom=max(r.bottom for r in regions),
                    diagram=True,
                    shape=lines[0].shape,
                )
                body = "\n".join(line.text for line in lines)
                for chunk in split(Block(body, page=number)):
                    yield chunk.model_copy(update={"location": union})

    def preview(self, region: Region) -> bytes:
        image = raster(self.root)
        x, y, right, bottom = pixels(
            (region.left, region.top, region.right, region.bottom), *image.size
        )
        outline = ImageDraw.Draw(image)
        outline.rectangle(
            (
                max(0, x - 6),
                max(0, y - 6),
                min(image.width - 1, right + 6),
                min(image.height - 1, bottom + 6),
            ),
            outline="white",
            width=4,
        )
        outline.rectangle(
            (
                max(0, x - 5),
                max(0, y - 5),
                min(image.width - 1, right + 5),
                min(image.height - 1, bottom + 5),
            ),
            outline="#00786d",
            width=2,
        )
        out = BytesIO()
        image.save(out, format="PNG")
        return out.getvalue()
