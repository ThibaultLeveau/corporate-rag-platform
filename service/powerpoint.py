"""Follow the active presentation down to each visible drawing, never its notes."""

from collections.abc import Iterator

from service import ppt_shapes as drawing
from service import slides
from service.blocks import Chunk
from service.ppt_records import Record, active, record, streams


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


def blocks(slide: Record, outlines: list[str]) -> Iterator[str | slides.Table]:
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
                        yield from drawing.group(group, outlines)


def read(data: bytes) -> Iterator[Chunk]:
    current, stream = streams(data)
    document, offsets = active(current, stream)
    seen: set[int] = set()
    budget = len(stream)
    for number, (key, outlines) in enumerate(slide_list(document), 1):
        at = offsets.get(key, -1)
        if at in seen:
            raise ValueError("invalid_file")
        seen.add(at)
        slide = record(stream, at, 1006)
        budget -= 8 + len(slide.data)
        if number > 300 or budget < 0:
            raise ValueError("parser_limit")
        yield from slides.ordered(number, blocks(slide, outlines))
