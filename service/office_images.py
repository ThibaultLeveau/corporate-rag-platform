"""Page-based recognition of drawings within an office file, including for attachments."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from typing import TYPE_CHECKING
from zipfile import ZipFile

from PIL import Image

from service.blocks import WORD_IMAGES, CaptureSettings, Chunk, ExtractedPage
from service.packages import office_package
from service.slide_images import Layout

if TYPE_CHECKING:
    from service.word_pictures import Unit


def layout(archive: ZipFile, fmt: str, number: int) -> Layout:
    if fmt == "pptx":
        from service import presentation_xml

        return presentation_xml.layout(archive, number)
    if fmt == "odp":
        from service import odf_images

        return odf_images.layout(archive, number)
    raise ValueError("invalid_file")


@contextmanager
def pages(fmt: str, data: bytes) -> Iterator[Callable[[int], "Layout | Unit"]]:
    if fmt == "doc":
        from service import doc_story
        from service.word_pictures import Document

        yield Document(doc_story.parts(data)).layout
    elif fmt == "rtf":
        from service import rtf
        from service.word_pictures import Document

        yield Document(rtf.parts(data)).layout
    elif fmt == "ppt":
        from service.powerpoint import Presentation

        yield Presentation(data).layout
    else:
        with office_package(data) as archive:
            if fmt in WORD_IMAGES:
                from service.word_pictures import Document, parts

                yield Document(parts(archive, fmt)).layout
            elif fmt == "key":
                from service.keynote import Presentation as Keynote

                yield Keynote(archive).layout
            else:
                yield partial(layout, archive, fmt)


def preview(fmt: str, data: bytes, number: int) -> Image.Image:
    with pages(fmt, data) as page:
        return page(number).preview()


def read(
    fmt: str, data: bytes, number: int, policy: CaptureSettings, used: int
) -> ExtractedPage:
    with pages(fmt, data) as page:
        return page(number).read(policy, used)


def complete(fmt: str, data: bytes, policy: CaptureSettings) -> Iterator[Chunk]:
    # Attachments do not offer partial approval. All their visible graphics
    # must be accounted for before accepting even the native text.
    number = 1
    used = 0
    with pages(fmt, data) as at:
        while True:
            page = at(number).read(policy, used)
            if page.status in {"disabled", "unreadable", "failed"}:
                raise ValueError(
                    page.error
                    or ("ocr_disabled" if page.status == "disabled" else "ocr_failed")
                )
            if fmt in WORD_IMAGES and page.total == 1 and page.status == "native":
                # Preserve native text-only anchors on direct and attachment reads.
                yield from (c.model_copy(update={"page": None}) for c in page.chunks)
            else:
                yield from page.chunks
            if number == page.total:
                return
            used += page.scanned
            number += 1
