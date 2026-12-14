"""Make contiguous text and each inline picture separate, resumable logical parts."""

from collections.abc import Iterator
from dataclasses import dataclass
from zipfile import ZipFile

from PIL import Image

from service import odf, ooxml
from service.blocks import CaptureSettings, Chunk, ExtractedPage, Region
from service.packages import part
from service.segments import MAX_CHARS, MAX_PASSAGES, bounded
from service.slide_images import FULL, Layout, Shape
from service.word_blocks import Figure, Part, ordered
from service.word_xml import Story
from service.writer import Writer


def parts(archive: ZipFile, fmt: str) -> Iterator[Part]:
    if fmt == "pages":
        from service import pages

        yield from pages.Document(archive).read()
    elif fmt == "docx":
        name = ooxml.checked_main(archive, fmt)
        yield from Story(archive).read(part(archive, name, ooxml.W + "document"))
    elif fmt == "odt":
        root, body = odf.checked_document(archive, fmt)
        yield from Writer(archive, root).read(body)
    else:
        raise ValueError("invalid_file")


@dataclass(frozen=True)
class Unit:
    number: int
    total: int
    content: list[Chunk] | Figure

    def drawing(self) -> Layout:
        if not isinstance(self.content, Figure):
            raise TypeError("invalid_file")
        graphic = self.content.graphic
        return Layout(
            self.number, self.total, graphic.size, [Shape(FULL, graphic.picture)]
        )

    def preview(self) -> Image.Image:
        return self.drawing().preview()

    def read(self, policy: CaptureSettings, used: int) -> ExtractedPage:
        if isinstance(self.content, list):
            return ExtractedPage(
                number=self.number,
                total=self.total,
                chunks=[
                    chunk.model_copy(update={"page": self.number})
                    for chunk in self.content
                ],
                status="native" if self.content else "blank",
            )
        result = self.drawing().recognize(policy, used)
        if isinstance(result, ExtractedPage):
            return result
        chunks = []
        for line in result.get(0, []):
            if not isinstance(line.location, Region):
                raise TypeError("invalid_file")
            loc = line.location.model_copy(
                update={"illustration": self.content.ordinal}
            )
            chunks.append(
                line.model_copy(
                    update={"section": self.content.section, "location": loc}
                )
            )
        return ExtractedPage(
            number=self.number,
            total=self.total,
            chunks=bounded(chunks, allow_empty=True),
            status="ocr" if chunks else "blank",
            scanned=bool(chunks),
        )


class Document:
    def __init__(self, content: Iterator[Part]):
        self.items: list[list[Chunk] | Figure] = []
        native: list[Chunk] = []
        count = chars = 0
        for item in ordered(content):
            if isinstance(item, Figure):
                if native:
                    self.items.append(native)
                    native = []
                self.items.append(item)
            else:
                count += 1
                chars += len(item.body)
                if count > MAX_PASSAGES or chars > MAX_CHARS:
                    raise ValueError("parser_limit")
                native.append(item)
        if native or not self.items:
            self.items.append(native)

    def layout(self, number: int) -> Unit:
        if not 1 <= number <= len(self.items):
            raise ValueError("invalid_file")
        return Unit(number, len(self.items), self.items[number - 1])
