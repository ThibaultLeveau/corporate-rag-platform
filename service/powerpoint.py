"""Follow the active presentation down to each visible drawing, never its notes."""

from collections.abc import Iterator

from service import ppt_shapes as drawing
from service.ppt_pictures import Pictures, one
from service.ppt_records import Record, active, record, streams
from service.slide_images import Layout, Shape


def slide_list(document: Record) -> Iterator[tuple[int, list[str]]]:
    lists = [c for c in document.children() if c.kind == 4080 and c.instance == 0]
    if len(lists) != 1:
        raise ValueError("invalid_file")
    persist = 0
    outlines: list[str] = []
    waiting = False
    for item in lists[0].children():
        if item.kind == 1011:
            if persist:
                yield persist, outlines
            persist = item.uint(0)
            if not persist:
                raise ValueError("invalid_file")
            outlines = []
            waiting = False
        elif item.kind == drawing.TEXT_HEADER:
            outlines.append("")
            waiting = True
        elif item.kind in (drawing.TEXT_BYTES, drawing.CHARS):
            if not waiting:
                raise ValueError("invalid_file")
            outlines[-1] = drawing.decode(item)
            waiting = False
    if persist:
        yield persist, outlines


def blocks(
    slide: Record, outlines: list[str], pictures: Pictures, space: drawing.Box
) -> Iterator[Shape]:
    scene: Record | None = None
    for item in slide.children():
        if item.kind == 1017:
            if len(item.data) != 16:
                raise ValueError("invalid_file")
            if item.data[10] & 4:
                return
        if item.kind == 1036:
            if scene is not None:
                raise ValueError("invalid_file")
            scene = item
    if scene is not None:
        for page in scene.children():
            if page.kind == 0xF002:
                for group in page.children():
                    if group.kind == drawing.GROUP:
                        yield from drawing.group(group, outlines, pictures, space)


class Presentation:
    def __init__(self, data: bytes) -> None:
        current, stream = streams(data)
        document, offsets = active(current, stream)
        self.pictures = Pictures(data, document)
        dims = one(document, 1001)
        w, h = dims.uint(0), dims.uint(4)
        if not 0 < min(w, h) <= max(w, h) <= 2**31 - 1:
            raise ValueError("invalid_file")
        self.space = (0, 0, w, h)
        scale = 2600 / max(w, h)
        self.size = (max(1, round(w * scale)), max(1, round(h * scale)))
        self.pages: list[tuple[Record, list[str]]] = []
        seen: set[int] = set()
        budget = len(stream)
        for key, outlines in slide_list(document):
            at = offsets.get(key, -1)
            if at in seen:
                raise ValueError("invalid_file")
            seen.add(at)
            slide = record(stream, at, 1006)
            budget -= 8 + len(slide.data)
            if len(self.pages) >= 300 or budget < 0:
                raise ValueError("parser_limit")
            self.pages.append((slide, outlines))

    def layout(self, number: int) -> Layout:
        total = len(self.pages)
        if not 1 <= number <= total:
            raise ValueError("invalid_file")
        slide, outlines = self.pages[number - 1]
        shapes: list[Shape] = []
        for shape in blocks(slide, outlines, self.pictures, self.space):
            if len(shapes) >= 1200:
                raise ValueError("parser_limit")
            shapes.append(shape)
        return Layout(number, total, self.size, shapes)
